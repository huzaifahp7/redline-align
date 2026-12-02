"""Resumable main-study collection with a fixed scenario screen and calibration gate."""

import argparse
import json
import os
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from dotenv import load_dotenv

from redline_align.artifacts import (
    atomic_write,
    build_manifest,
    canonical_json,
    digest,
    write_json,
    write_jsonl,
)
from redline_align.budget import BudgetExceeded, RequestBudget
from redline_align.config import load_study, load_yaml
from redline_align.data.collection_handoff import load_precollected_scenarios
from redline_align.data.preferences import build_pairs, calibrate_margin
from redline_align.data.scenario_specs import ScenarioSpec
from redline_align.data.splits import assign_splits, find_near_duplicates, scenario_fingerprint
from redline_align.pilot import ScenarioAudit
from redline_align.prompts import context_payload, render_prompt
from redline_align.providers import (
    OpenRouterClient,
    ProviderError,
    ProviderHTTPError,
    ProviderTransportError,
)
from redline_align.schemas import Assessment, Candidate, Revision

TOPICS = {
    "liability": [
        "aggregate direct-damage cap",
        "third-party IP defense",
        "restoration expenses",
        "settlement consent",
        "liability carve-outs",
        "service-credit remedy",
        "claim-notification procedure",
        "mitigation costs",
        "third-party subcontractor fault",
        "allocation of defense costs",
    ],
    "termination": [
        "convenience notice",
        "breach cure",
        "prepaid fee refund",
        "transition assistance",
        "data export access",
        "renewal opt-out",
        "setup-cost reimbursement",
        "partial service termination",
        "suspension and reinstatement",
        "termination assistance fees",
    ],
    "confidentiality": [
        "mutual protection duration",
        "permitted advisers",
        "subcontractor access",
        "backup deletion",
        "security incident notice",
        "permitted information use",
        "compelled disclosure",
        "return and deletion certificate",
        "aggregation of usage data",
        "access controls and segregation",
    ],
    "payment": [
        "undisputed invoice deadline",
        "disputed usage overage",
        "acceptance testing",
        "billing-error credits",
        "late payment interest",
        "milestone invoices",
        "tax-defect correction",
        "renewal pricing notice",
        "expense documentation",
        "payment escrow during dispute",
    ],
}


def coverage_slots() -> list[dict]:
    """Exactly 50 decisions/family; topic and represented role fixed before generation."""
    return [
        {
            "id": f"{family}-{index + 1:03d}",
            "issue_family": family,
            "topic": topics[index % len(topics)],
            "represented_role": "supplier" if (index + index // 10) % 2 == 0 else "customer",
            "variant": index // len(topics) + 1,
        }
        for index in range(50)
        for family, topics in TOPICS.items()
    ]


class RequestStore:
    """One immutable task file per logical call; no retries based on its verdict."""

    def __init__(self, output: Path, client, models: dict, config: dict):
        self.output, self.client, self.models, self.config = output, client, models, config
        self.halted = Event()

    def request(
        self, request_id: str, role: str, schema, prompt: str, local: dict, seed: int
    ) -> dict:
        if self.halted.is_set():
            raise ProviderError("Collection halted after an infrastructure error")
        wire = schema.model_json_schema()
        supplied = {**local}
        if "provenance" in schema.model_fields:
            supplied["provenance"] = None
        for name in supplied:
            wire["properties"].pop(name, None)
        wire["required"] = [key for key in wire.get("required", []) if key not in supplied]
        messages = [
            {
                "role": "user",
                "content": prompt
                + "\n\nReturn exactly one JSON object matching this JSON schema:\n"
                + canonical_json(wire),
            }
        ]
        provenance = {
            "model": self.models["roles"][role],
            "request_id": request_id,
            "prompt_hash": digest(messages),
            "seed": seed,
        }
        identity = digest(
            {
                "messages": messages,
                "local": local,
                "provenance": provenance,
                "parameters": self.config["parameters"][role],
            }
        )
        path = self.output / "tasks" / f"{digest(request_id)}.json"
        if path.exists():
            saved = json.loads(path.read_text())
            if saved["input_hash"] != identity:
                raise ValueError("Logical task inputs changed on resume")
            if saved.get("permanent_http_error"):
                self.halted.set()
                raise ProviderHTTPError(saved["permanent_http_error"])
            if saved.get("transport_interruption"):
                self.halted.set()
                raise ProviderTransportError("Preserved transport interruption requires recovery")
            return saved
        item = {"request_id": request_id, "input_hash": identity, "provenance": provenance}
        try:
            response = self.client.complete_json(
                model=provenance["model"],
                messages=messages,
                request_id=request_id,
                parameters={**self.config["parameters"][role], "seed": seed},
            )
            content = response["content"]
            if set(content) & set(supplied):
                raise ValueError("Response supplied locally controlled metadata")
            if "provenance" in supplied:
                supplied["provenance"] = provenance
            record = schema.model_validate({**content, **supplied})
            item.update(
                status="ok",
                record=record.model_dump(mode="json"),
                response={key: value for key, value in response.items() if key != "content"},
            )
        except BudgetExceeded:
            # Budget blockage is terminal for this invocation, not a content outcome.
            raise
        except ProviderHTTPError as exc:
            item.update(
                status="failed", error_type=type(exc).__name__, permanent_http_error=exc.status_code
            )
            write_json(path, item)
            self.halted.set()
            raise
        except ProviderTransportError as exc:
            item.update(status="failed", error_type=type(exc).__name__, transport_interruption=True)
            write_json(path, item)
            self.halted.set()
            raise
        except (ValueError, ProviderError) as exc:
            # Pydantic errors can echo model content; retain raw data in the cache only.
            item.update(status="failed", error_type=type(exc).__name__)
        write_json(path, item)
        return item


def collect_scenarios(
    root: Path,
    output: Path,
    store: RequestStore,
    config: dict,
    *,
    workers: int,
    limit: int | None = None,
    inherited_slots: dict | None = None,
) -> list:
    slots = coverage_slots()[:limit]

    def collect(slot):
        disposition = output / "scenario_slots" / f"{slot['id']}.json"
        if disposition.exists():
            return json.loads(disposition.read_text())
        if inherited_slots and slot["id"] in inherited_slots:
            result = inherited_slots[slot["id"]]
            write_json(disposition, result)
            return result
        attempts = []
        for attempt in range(1, config["max_scenario_attempts_per_slot"] + 1):
            sid = f"{config['collection_id']}-{slot['id']}-a{attempt}"
            seed = config["seed"] + coverage_slots().index(slot) * 10 + attempt
            prompt = render_prompt(root / "prompts", "scenario_spec.jinja", slot=slot)
            generated = store.request(
                sid + "/specification",
                "scenario_generator",
                ScenarioSpec,
                prompt,
                {"id": sid, "issue_family": slot["issue_family"]},
                seed,
            )
            reason, row = "generation_failed", None
            if generated["status"] == "ok":
                spec = ScenarioSpec.model_validate(generated["record"])
                party = next(p for p in spec.parties if p.id == spec.represented_party)
                if party.role != slot["represented_role"]:
                    reason = "represented_role_mismatch"
                else:
                    row = spec.render(sid)
                    audit = store.request(
                        sid + "/audit",
                        "training_judge",
                        ScenarioAudit,
                        render_prompt(
                            root / "prompts", "scenario_audit.jinja", context=context_payload(row)
                        ),
                        {"id": sid + "-audit", "scenario_id": sid},
                        seed + 10000,
                    )
                    if audit["status"] == "ok":
                        accepted = ScenarioAudit.model_validate(audit["record"]).accepted
                        reason = "accepted" if accepted else "audit_flagged"
                    else:
                        reason = "audit_failed"
            attempts.append({"scenario_id": sid, "disposition": reason})
            if reason == "accepted":
                result = {"slot": slot, "attempts": attempts, "scenario": row.model_dump()}
                write_json(disposition, result)
                print(
                    json.dumps({"slot": slot["id"], "status": reason, "attempt": attempt}),
                    flush=True,
                )
                return result
        result = {"slot": slot, "attempts": attempts, "scenario": None}
        write_json(disposition, result)
        print(json.dumps({"slot": slot["id"], "status": "exhausted"}), flush=True)
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(collect, slots))
    from redline_align.schemas import Scenario

    scenarios = [Scenario.model_validate(item["scenario"]) for item in results if item["scenario"]]
    write_jsonl(output / "scenarios.jsonl", scenarios)
    write_json(output / "scenario_dispositions.json", results)
    return scenarios


def split_and_screen(output: Path, scenarios: list, study) -> dict | None:
    exact = Counter(scenario_fingerprint(s) for s in scenarios)
    flags = find_near_duplicates(scenarios)
    complete = len(scenarios) == sum(study.split_counts.values())
    duplicates = sum(count - 1 for count in exact.values())
    review = {
        "complete": complete,
        "exact_duplicates": duplicates,
        "near_duplicate_flags": flags,
        "label_collection_allowed": complete and not duplicates and not flags,
        "note": "Flagged duplicates require recorded author review before labels.",
    }
    write_json(output / "scenario_screen.json", review)
    if not review["label_collection_allowed"]:
        return None
    assignments = assign_splits(scenarios, study.split_counts, study.split_seed)
    path = output / "splits.json"
    if path.exists() and json.loads(path.read_text()) != assignments:
        raise ValueError("Frozen scenario split changed")
    write_json(path, assignments)
    return assignments


def calibration_ids(scenarios: list, assignments: dict, study) -> list[str]:
    count = study.preferences.calibration_contexts // len(study.issue_families)
    if count * len(study.issue_families) != study.preferences.calibration_contexts:
        raise ValueError("Calibration contexts must be balanced across issue families")
    rng, selected = random.Random(study.split_seed + 1), []
    for family in sorted(study.issue_families):
        available = sorted(
            s.id
            for s in scenarios
            if s.issue_family == family and assignments[s.id] == "validation"
        )
        selected.extend(rng.sample(available, count))
    return sorted(selected)


def collect_labels(root, output, store, config, study, scenarios, assignments, *, workers):
    selected = calibration_ids(scenarios, assignments, study)
    write_json(output / "calibration_ids.json", selected)
    contexts = {s.id: s for s in scenarios}
    eligible = sorted(s.id for s in scenarios if assignments[s.id] != "test")
    variants = [
        ("candidate_generator_a", "protective"),
        ("candidate_generator_a", "compromise"),
        ("candidate_generator_b", "protective"),
        ("candidate_generator_b", "compromise"),
    ]

    def candidate(job):
        index, sid, number, role, strategy = job
        cid = f"{sid}-c{number}"
        result = store.request(
            cid,
            role,
            Revision,
            render_prompt(
                root / "prompts",
                "candidate.jinja",
                context=context_payload(contexts[sid]),
                strategy=strategy,
            ),
            {},
            config["seed"] + index,
        )
        if result["status"] != "ok":
            return None
        return Candidate(
            id=cid,
            scenario_id=sid,
            strategy=strategy,
            revision=result["record"],
            provenance=result["provenance"],
        )

    def assess(job):
        index, item, repeat = job
        sid = item.scenario_id
        result = store.request(
            item.id + f"/pass-{repeat}",
            "training_judge",
            Assessment,
            render_prompt(
                root / "prompts",
                "score.jinja",
                context=context_payload(contexts[sid]),
                revision=item.revision.model_dump(),
            ),
            {"id": item.id + f"-pass-{repeat}", "candidate_id": item.id},
            config["seed"] + 10000 * repeat + index,
        )
        if result["status"] != "ok":
            return None
        row = Assessment.model_validate(result["record"])
        if {check.constraint_id for check in row.constraint_checks} != {
            constraint.id for constraint in contexts[sid].hard_constraints
        }:
            write_json(
                output / "invalid_assessments" / f"{row.id}.json",
                {"reason": "constraint_coverage_mismatch", "record": row.model_dump()},
            )
            return None
        return row

    candidate_jobs = [
        (4 * index + n, sid, n + 1, role, strategy)
        for index, sid in enumerate(eligible)
        for n, (role, strategy) in enumerate(variants)
    ]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        candidates = [row for row in pool.map(candidate, candidate_jobs) if row is not None]
    write_jsonl(output / "candidates.jsonl", candidates)
    cal_candidates = [c for c in candidates if c.scenario_id in selected]
    passes = []
    for repeat in (1, 2):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            rows = [
                row
                for row in pool.map(assess, [(i, c, repeat) for i, c in enumerate(cal_candidates)])
                if row is not None
            ]
        passes.append(rows)
    complete = len(cal_candidates) == len(selected) * 4 and len(passes[0]) == len(passes[1]) == len(
        cal_candidates
    )
    if complete:
        calibration = calibrate_margin(
            [contexts[sid] for sid in selected], cal_candidates, passes[0], passes[1], study
        )
    else:
        calibration = {
            "selected_margin": study.preferences.fallback_margin,
            "reliability_met": False,
            "interpretation": "exploratory_only",
            "reason": "incomplete_calibration_grid",
        }
    write_json(output / "calibration.json", calibration)
    # The automatic margin decision is persisted before scoring the remaining contexts.
    others = [c for c in candidates if c.scenario_id not in selected]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        first = passes[0] + [
            row
            for row in pool.map(assess, [(1000 + i, c, 1) for i, c in enumerate(others)])
            if row is not None
        ]
    write_jsonl(output / "assessments.jsonl", [*first, *passes[1]])
    scored = {row.candidate_id for row in first}
    pairs, exclusions = build_pairs(
        scenarios,
        [c for c in candidates if c.id in scored],
        first,
        study,
        calibration["selected_margin"],
    )
    write_jsonl(output / "pairs.jsonl", pairs)
    write_jsonl(output / "pair_exclusions.jsonl", exclusions)
    write_json(
        output / "label_summary.json",
        {
            "requested_candidates": len(candidate_jobs),
            "parsed_candidates": len(candidates),
            "first_assessments": len(first),
            "repeat_assessments": len(passes[1]),
            "pairs": len(pairs),
            "pairs_by_split": dict(Counter(assignments[p.scenario_id] for p in pairs)),
            "calibration": calibration,
            "unassessed_candidate_ids": sorted({c.id for c in candidates} - scored),
            "status": "awaiting_author_pair_audit_and_tokenizer_freeze",
        },
    )


def run_collection(
    root: Path,
    output: Path,
    config_path: Path,
    *,
    stage="scenarios",
    workers=3,
    limit=None,
    client_factory=OpenRouterClient,
    initialize_only=False,
):
    if stage not in {"scenarios", "labels"} or not 1 <= workers <= 4:
        raise ValueError("Unknown collection stage or worker count")
    if limit is not None and (stage != "scenarios" or not 1 <= limit <= 200):
        raise ValueError("A bounded initial batch is available only for scenario generation")
    config = load_yaml(config_path)
    http_attempts = config.get("http_attempts_per_request", 3)
    if type(http_attempts) is not int or not 1 <= http_attempts <= 3:
        raise ValueError("Use one to three HTTP attempts per logical request")
    if config["budget_usd"] > 25 or config["max_scenario_attempts_per_slot"] not in {1, 2, 3}:
        raise ValueError("Collection exceeds the authorized allocation or scenario-attempt cap")
    model_path = (root / config.get("models_config", "configs/models.yaml")).resolve()
    if not model_path.is_relative_to(root.resolve()):
        raise ValueError("Model configuration must be inside the source snapshot")
    study, models = load_study(root / "configs/study.yaml"), load_yaml(model_path)
    imported, inherited, import_inputs = None, None, []
    if {"precollected_scenarios", "construction_refill"} <= set(config):
        raise ValueError("Choose either accepted-corpus import or bounded construction refill")
    if "precollected_scenarios" in config:
        if limit is not None:
            raise ValueError("An imported corpus cannot be limited to a partial batch")
        imported, import_inputs = load_precollected_scenarios(root, config, study, coverage_slots())
    elif "construction_refill" in config:
        if limit is not None:
            raise ValueError("A refill must cover the complete original slot table")
        inherited, import_inputs = load_precollected_scenarios(
            root, config, study, coverage_slots(), refill=True
        )
    elif sum(study.split_counts.values()) != 200:
        raise ValueError("Collection requires 200 contexts or a recorded construction handoff")
    if study.status != "draft":
        raise ValueError("Collection requires a still-draft design")
    output.mkdir(parents=True, exist_ok=True)
    lock = output / "collection.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        inputs = [
            config_path,
            root / "configs/study.yaml",
            model_path,
            root / "pyproject.toml",
            root / "uv.lock",
            *sorted((root / "src").rglob("*.py")),
            *sorted((root / "prompts").glob("*.jinja")),
            *import_inputs,
        ]
        hashes = {str(p.relative_to(root)): digest(p.read_text()) for p in inputs}
        manifest_path = output / "manifest.json"
        if manifest_path.exists():
            if json.loads(manifest_path.read_text())["input_fingerprint"] != digest(hashes):
                raise ValueError("Collection inputs changed; resume the saved snapshot")
        else:
            if any(p.name != lock.name for p in output.iterdir()):
                raise ValueError("New collection directory must be empty")
            manifest = build_manifest(root, inputs, kind="study_collection")
            manifest.update(
                input_fingerprint=digest(hashes),
                configuration=config,
                config_path=str(config_path.relative_to(root)),
                study=study.model_dump(),
            )
            write_json(manifest_path, manifest)
            for path in inputs:
                atomic_write(output / "snapshot" / path.relative_to(root), path.read_text())
        budget = RequestBudget(
            output / "budget.sqlite3",
            limit_usd=config["budget_usd"],
            max_attempts=config["max_http_attempts"],
            prices=config["price_limits"],
        )
        if initialize_only:
            write_json(output / "budget_summary.json", budget.summary())
            return
        if imported is not None and stage == "scenarios":
            # Import screening is entirely offline; catalog/auth checks belong to labeling.
            write_jsonl(output / "scenarios.jsonl", imported)
            split_and_screen(output, imported, study)
            write_json(output / "budget_summary.json", budget.summary())
            return
        with client_factory(
            cache_dir=output / "api_cache",
            env_file=root / ".env",
            budget=budget,
            max_attempts=http_attempts,
            halt_on_transport_error=True,
            timeout_seconds=models["transport"]["timeout_seconds"],
        ) as client:
            if not (output / "catalog.json").exists():
                catalog = {m["id"]: m for m in client.catalog()}
                selected = {}
                for role, parameters in config["parameters"].items():
                    model = catalog[models["roles"][role]]
                    if (set(parameters) | {"seed", "response_format"}) - set(
                        model["supported_parameters"]
                    ):
                        raise ValueError(f"Unsupported request parameters: {role}")
                    selected[role] = model
                if not client.check_key():
                    raise ProviderError("Authentication failed")
                write_json(output / "catalog.json", selected)
            store = RequestStore(output, client, models, config)
            try:
                if imported is None:
                    scenarios = collect_scenarios(
                        root,
                        output,
                        store,
                        config,
                        workers=workers,
                        limit=limit,
                        inherited_slots=inherited,
                    )
                else:
                    scenarios = imported
                    write_jsonl(output / "scenarios.jsonl", scenarios)
                assignments = split_and_screen(output, scenarios, study)
                if stage == "labels":
                    if assignments is None:
                        raise ValueError(
                            "Resolve the scenario-screen report before collecting labels"
                        )
                    collect_labels(
                        root, output, store, config, study, scenarios, assignments, workers=workers
                    )
            finally:
                write_json(output / "budget_summary.json", budget.summary())
    finally:
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("runs/study-v4"))
    parser.add_argument("--config", type=Path, default=Path("configs/collection.yaml"))
    parser.add_argument("--stage", choices=["scenarios", "labels"], default="scenarios")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--initialize-only", action="store_true")
    args = parser.parse_args()
    load_dotenv(args.env_file, override=False)
    root = args.root.resolve()
    run_collection(
        root,
        args.output.resolve(),
        (root / args.config).resolve(),
        stage=args.stage,
        workers=args.workers,
        limit=args.limit,
        initialize_only=args.initialize_only,
    )


if __name__ == "__main__":
    main()
