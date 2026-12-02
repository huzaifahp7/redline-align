"""Run a frozen development diagnostic of grading versus direct profile ranking."""

import argparse
import json
import os
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from redline_align.artifacts import (
    atomic_write,
    build_manifest,
    digest,
    read_jsonl,
    write_json,
    write_jsonl,
)
from redline_align.budget import RequestBudget
from redline_align.collection import RequestStore
from redline_align.config import load_study, load_yaml
from redline_align.data.scenario_specs import ScenarioSpec
from redline_align.data.splits import find_near_duplicates, scenario_fingerprint
from redline_align.evaluation.measurement import DirectRanking, measurement_report
from redline_align.pilot import ScenarioAudit
from redline_align.prompts import context_payload, render_prompt
from redline_align.providers import OpenRouterClient, ProviderError
from redline_align.schemas import Assessment, Candidate, IssueFamily, Record, Revision, Scenario


class Slot(Record):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    issue_family: IssueFamily
    topic: str = Field(min_length=1)
    represented_role: Literal["supplier", "customer"]
    variant: int = Field(gt=0)


class MeasurementConfig(Record):
    schema_version: Literal[1]
    run_id: str = Field(pattern=r"^measurement-[a-z0-9-]+$")
    seed: int
    budget_usd: float = Field(gt=0, le=5, allow_inf_nan=False)
    max_http_attempts: int = Field(gt=0, le=240)
    models_config: str
    request_config: str
    comparison_corpora: list[str]
    coverage: list[Slot] = Field(min_length=12, max_length=12)

    @model_validator(mode="after")
    def balanced_slots(self):
        if len({s.id for s in self.coverage}) != 12:
            raise ValueError("Unique slots required")
        if sorted(Counter(s.issue_family for s in self.coverage).values()) != [3, 3, 3, 3]:
            raise ValueError("Three slots per family required")
        if Counter(s.represented_role for s in self.coverage) != {"supplier": 6, "customer": 6}:
            raise ValueError("Six slots per represented role required")
        return self


def dimension_rubric(root):
    """Use the frozen scoring definitions verbatim, without changing the main prompt."""
    prompt = (root / "prompts/score.jinja").read_text()
    return (
        "- client_protection:"
        + prompt.split("- client_protection:", 1)[1].split("\nThese are rubric assessments", 1)[0]
    )


def _request(store, *args):
    result = store.request(*args)
    print(json.dumps({"request_id": args[0], "status": result["status"]}), flush=True)
    return result


def _freeze_json(path, value):
    if path.exists():
        if json.loads(path.read_text()) != value:
            raise ValueError(f"Frozen artifact changed: {path.name}")
    else:
        write_json(path, value)


def _scenarios(root, output, store, config, workers):
    def one(job):
        index, slot = job
        sid = f"{config.run_id}-{slot.id}"
        result = _request(
            store,
            sid + "/specification",
            "scenario_generator",
            ScenarioSpec,
            render_prompt(root / "prompts", "scenario_spec.jinja", slot=slot.model_dump()),
            {"id": sid, "issue_family": slot.issue_family},
            config.seed + index,
        )
        record = {"scenario_id": sid, "slot": slot.model_dump(), "disposition": "generation_failed"}
        if result["status"] != "ok":
            return record, None
        spec = ScenarioSpec.model_validate(result["record"])
        role = next(p.role for p in spec.parties if p.id == spec.represented_party)
        if role != slot.represented_role:
            record["disposition"] = "represented_role_mismatch"
            return record, None
        scenario = spec.render(sid)
        audit = _request(
            store,
            sid + "/audit",
            "training_judge",
            ScenarioAudit,
            render_prompt(
                root / "prompts", "scenario_audit.jinja", context=context_payload(scenario)
            ),
            {"id": sid + "-audit", "scenario_id": sid},
            config.seed + 1000 + index,
        )
        accepted = (
            audit["status"] == "ok" and ScenarioAudit.model_validate(audit["record"]).accepted
        )
        record["disposition"] = (
            "accepted"
            if accepted
            else "audit_flagged"
            if audit["status"] == "ok"
            else "audit_failed"
        )
        return record, scenario

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, enumerate(config.coverage)))
    records = [r for r, _ in results]
    all_scenarios = [s for _, s in results if s is not None]
    accepted = [s for r, s in results if r["disposition"] == "accepted"]
    prior = [s for path in config.comparison_corpora for s in read_jsonl(root / path, Scenario)]
    new_ids = {s.id for s in accepted}
    if len({s.id for s in [*prior, *accepted]}) != len(prior) + len(accepted):
        raise ValueError("Scenario IDs overlap comparison corpora")
    near = [
        r for r in find_near_duplicates([*prior, *accepted]) if {r["left"], r["right"]} & new_ids
    ]
    exact = [
        {"left": a.id, "right": b.id}
        for i, a in enumerate([*prior, *accepted])
        for b in [*prior, *accepted][i + 1 :]
        if {a.id, b.id} & new_ids and scenario_fingerprint(a) == scenario_fingerprint(b)
    ]
    flagged = {sid for r in [*near, *exact] for sid in (r["left"], r["right"]) if sid in new_ids}
    for record in records:
        if record["scenario_id"] in flagged:
            record["disposition"] = "duplicate_flagged"
    write_json(
        output / "scenario_screen.json",
        {"slots": records, "near_duplicates": near, "exact_duplicates": exact},
    )
    write_jsonl(output / "scenarios.jsonl", all_scenarios)
    return records, [s for s in accepted if s.id not in flagged]


def _candidates(root, output, store, config, scenarios, workers):
    index_map = {f"{config.run_id}-{s.id}": i for i, s in enumerate(config.coverage)}

    def one(job):
        scenario, number = job
        index = index_map[scenario.id]
        role = ("candidate_generator_a", "candidate_generator_b")[number]
        strategy = ("protective", "compromise")[(index + number) % 2]
        cid = f"{scenario.id}-c{number + 1}"
        result = _request(
            store,
            cid,
            role,
            Revision,
            render_prompt(
                root / "prompts",
                "candidate.jinja",
                context=context_payload(scenario),
                strategy=strategy,
            ),
            {},
            config.seed + 2000 + index * 2 + number,
        )
        if result["status"] != "ok":
            return None
        return Candidate(
            id=cid,
            scenario_id=scenario.id,
            revision=result["record"],
            strategy=strategy,
            provenance=result["provenance"],
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        candidates = [
            r for r in pool.map(one, [(s, n) for s in scenarios for n in (0, 1)]) if r is not None
        ]
    write_jsonl(output / "candidates.jsonl", candidates)
    items, pairs = [], []
    rng = random.Random(config.seed + 3000)
    # Assign even incomplete slots an order so missing requests cannot shift later mappings.
    swaps = {f"{config.run_id}-{s.id}": bool(rng.getrandbits(1)) for s in config.coverage}
    for scenario in scenarios:
        found = sorted([c for c in candidates if c.scenario_id == scenario.id], key=lambda c: c.id)
        if len(found) != 2:
            continue
        if swaps[scenario.id]:
            found.reverse()
        mapping = dict(zip(("A", "B"), found, strict=True))
        review_id = f"M{index_map[scenario.id] + 1:02}"
        pairs.append(
            {
                "review_id": review_id,
                "scenario_id": scenario.id,
                "candidate_ids": {k: v.id for k, v in mapping.items()},
            }
        )
        items.append(
            {
                "review_id": review_id,
                "context": context_payload(scenario),
                "candidates": {k: v.revision.replacement_clause for k, v in mapping.items()},
            }
        )
    packet = {
        "instructions": (
            "Review separately before seeing AI judgments. Give scenario C/A/X; "
            "candidates V/I/U; Protect and Close A/B/TIE only if both valid, otherwise SKIP. "
            "Record evidence, confidence and prior exposure."
        ),
        "profiles": {
            key: value.model_dump()
            for key, value in load_study(root / "configs/study.yaml").profiles.items()
        },
        "items": items,
    }
    path = output / "review/packet.json"
    _freeze_json(path, packet)
    _freeze_json(output / "review/mapping.private.json", pairs)
    lines = [
        "# Measurement v1 author packet",
        "",
        packet["instructions"],
        "",
        "Profiles (same mandatory rules for both):",
        "",
        "```json",
        json.dumps(packet["profiles"], indent=2),
        "```",
        "",
    ]
    for item in items:
        lines += [
            f"## {item['review_id']}",
            "",
            "```json",
            json.dumps(item["context"], indent=2),
            "```",
            "",
        ]
        for label, text in item["candidates"].items():
            lines += [f"### Candidate {label}", "", text, ""]
    atomic_write(output / "review/packet.md", "\n".join(lines))
    _freeze_json(
        output / "candidate_freeze.json",
        {
            "pairs": pairs,
            "packet_digest": digest(packet),
            "candidates_digest": digest([c.model_dump() for c in candidates]),
            "before_assessments": True,
        },
    )
    return candidates, pairs


def _measure(root, output, store, config, study, scenarios, candidates, pairs, workers):
    context = {s.id: s for s in scenarios}
    candidate_map = {c.id: c for c in candidates}
    jobs = [("grade", c, repeat) for c in candidates for repeat in (1, 2)]
    jobs += [
        ("direct", pair, profile, repeat, order)
        for pair in pairs
        for profile in study.profiles
        for repeat in (1, 2)
        for order in ("original", "reversed")
    ]
    random.Random(config.seed + 4000).shuffle(jobs)

    def one(job):
        if job[0] == "grade":
            _, candidate, repeat = job
            sid = candidate.scenario_id
            local = {"id": f"{candidate.id}-pass-{repeat}", "candidate_id": candidate.id}
            rid = f"{candidate.id}/grade-{repeat}"
            schema = Assessment
            prompt = render_prompt(
                root / "prompts",
                "score.jinja",
                context=context_payload(context[sid]),
                revision={
                    "replacement_clause": candidate.revision.replacement_clause,
                    "rationale": "",
                },
            )
            seed = config.seed + 5000 + repeat * 1000 + int(digest(candidate.id)[:6], 16)
        else:
            _, pair, profile, repeat, order = job
            sid = pair["scenario_id"]
            a, b = (candidate_map[pair["candidate_ids"][k]] for k in ("A", "B"))
            if order == "reversed":
                a, b = b, a
            rid = f"{sid}/direct/{profile}/{repeat}/{order}"
            local = {
                "id": rid,
                "scenario_id": sid,
                "profile": profile,
                "repeat": repeat,
                "order": order,
            }
            schema = DirectRanking
            prompt = render_prompt(
                root / "prompts",
                "measurement_rank.jinja",
                context=context_payload(context[sid]),
                profile=study.profiles[profile].model_dump(),
                candidate_a=a.revision.replacement_clause,
                candidate_b=b.revision.replacement_clause,
                dimension_rubric=dimension_rubric(root),
            )
            seed = config.seed + 9000 + repeat * 1000 + int(digest([sid, profile])[:6], 16)
        result = _request(store, rid, "training_judge", schema, prompt, local, seed)
        if result["status"] != "ok":
            return None
        row = schema.model_validate(result["record"])
        checks = (
            [row.constraint_checks]
            if isinstance(row, Assessment)
            else [c.constraint_checks for c in row.candidates.values()]
        )
        expected = {c.id for c in context[sid].hard_constraints}
        if any({c.constraint_id for c in group} != expected for group in checks):
            write_json(
                output / "invalid_assessments" / f"{digest(rid)}.json",
                {"reason": "constraint_coverage_mismatch", "record": row.model_dump()},
            )
            return None
        return row

    _freeze_json(
        output / "measurement_schedule.json",
        [[j[0], j[1].id if j[0] == "grade" else j[1]["scenario_id"], *j[2:]] for j in jobs],
    )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = [r for r in pool.map(one, jobs) if r is not None]
    grades = sorted([r for r in rows if isinstance(r, Assessment)], key=lambda r: r.id)
    rankings = sorted([r for r in rows if isinstance(r, DirectRanking)], key=lambda r: r.id)
    write_jsonl(output / "assessments.jsonl", grades)
    write_jsonl(output / "rankings.jsonl", rankings)
    return grades, rankings


def run_measurement(root, output, config_path, *, workers=3, client_factory=OpenRouterClient):
    if not 1 <= workers <= 4:
        raise ValueError("Choose one to four workers")
    config = MeasurementConfig.model_validate(load_yaml(config_path))
    study = load_study(root / "configs/study.yaml")
    inputs = [
        config_path,
        root / "configs/study.yaml",
        root / config.models_config,
        root / config.request_config,
        root / "configs/execution_budget.yaml",
        root / "docs/measurement_v1_plan.md",
        root / "pyproject.toml",
        root / "uv.lock",
        *[root / p for p in config.comparison_corpora],
        *sorted((root / "src").rglob("*.py")),
        *sorted((root / "prompts").glob("*.jinja")),
    ]
    if any(not p.resolve().is_relative_to(root.resolve()) for p in inputs):
        raise ValueError("Input outside repository snapshot")
    models = load_yaml(root / config.models_config)
    request_config = load_yaml(root / config.request_config)
    allocation = load_yaml(root / "configs/execution_budget.yaml")
    if (
        sum(allocation["allocations_usd"].values()) > allocation["total_limit_usd"]
        or config.budget_usd > allocation["allocations_usd"]["measurement_diagnostic"]
    ):
        raise ValueError("Diagnostic exceeds authorized allocation")
    output.mkdir(parents=True, exist_ok=True)
    lock = output / "measurement.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    try:
        hashes = {str(p.relative_to(root)): digest(p.read_text()) for p in inputs}
        path = output / "manifest.json"
        if path.exists():
            if json.loads(path.read_text())["input_fingerprint"] != digest(hashes):
                raise ValueError("Measurement inputs changed; use the original snapshot")
        else:
            if any(p.name != lock.name for p in output.iterdir()):
                raise ValueError("New diagnostic directory must be empty")
            manifest = build_manifest(root, inputs, kind="measurement_diagnostic")
            manifest.update(
                configuration=config.model_dump(),
                study=study.model_dump(),
                config_path=str(config_path.relative_to(root)),
                input_fingerprint=digest(hashes),
                excluded_from_study=True,
                logical_request_ceiling=192,
            )
            write_json(path, manifest)
            for source in inputs:
                atomic_write(output / "snapshot" / source.relative_to(root), source.read_text())
        budget = RequestBudget(
            output / "budget.sqlite3",
            limit_usd=config.budget_usd,
            max_attempts=config.max_http_attempts,
            prices=request_config["price_limits"],
        )
        try:
            with client_factory(
                cache_dir=output / "api_cache",
                env_file=root / ".env",
                budget=budget,
                max_attempts=3,
                timeout_seconds=models["transport"]["timeout_seconds"],
            ) as client:
                if not (output / "catalog.json").exists():
                    catalog = {m["id"]: m for m in client.catalog()}
                    selected = {}
                    for role, parameters in request_config["parameters"].items():
                        model = catalog[models["roles"][role]]
                        if (set(parameters) | {"seed", "response_format"}) - set(
                            model["supported_parameters"]
                        ):
                            raise ValueError(f"Unsupported parameters: {role}")
                        selected[role] = model
                    if not client.check_key():
                        raise ProviderError("Authentication failed")
                    write_json(output / "catalog.json", selected)
                store = RequestStore(output, client, models, request_config)
                slots, scenarios = _scenarios(root, output, store, config, workers)
                candidates, pairs = _candidates(root, output, store, config, scenarios, workers)
                grades, rankings = _measure(
                    root, output, store, config, study, scenarios, candidates, pairs, workers
                )
                report = measurement_report(slots, pairs, grades, rankings, study)
                tasks = [
                    json.loads(p.read_text()) for p in sorted((output / "tasks").glob("*.json"))
                ]
                for suffix, filename in (
                    ("/specification", "scenario_specs.jsonl"),
                    ("/audit", "scenario_audits.jsonl"),
                ):
                    write_jsonl(
                        output / filename,
                        [
                            t["record"]
                            for t in tasks
                            if t["status"] == "ok" and t["request_id"].endswith(suffix)
                        ],
                    )
                report["request_dispositions"] = dict(Counter(t["status"] for t in tasks))
                report["request_failures"] = [
                    {"request_id": t["request_id"], "error_type": t["error_type"]}
                    for t in tasks
                    if t["status"] != "ok"
                ]
                report["budget"] = budget.summary()
                report["all_planned_measurements_observed"] = (
                    len(grades) == 48 and len(rankings) == 96
                )
                write_json(output / "report.json", report)
                print(json.dumps({k: v for k, v in report.items() if k != "cases"}), flush=True)
                return report
        finally:
            write_json(output / "budget_summary.json", budget.summary())
    finally:
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("runs/measurement-v1"))
    parser.add_argument("--config", type=Path, default=Path("configs/measurement_v1.yaml"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    run_measurement(
        args.root.resolve(),
        args.output.resolve(),
        (args.root / args.config).resolve(),
        workers=args.workers,
    )


if __name__ == "__main__":
    main()
