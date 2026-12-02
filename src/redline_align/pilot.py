"""An isolated, resumable data-generation pilot; never exports study training data."""

import csv
import io
import json
import os
import random
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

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
from redline_align.data.preferences import build_pairs, calibrate_margin
from redline_align.data.scenario_specs import load_specifications
from redline_align.data.splits import find_near_duplicates
from redline_align.pilot_report import pilot_report
from redline_align.pilot_review import write_review_packet
from redline_align.prompts import context_payload, render_prompt
from redline_align.providers import OpenRouterClient, ProviderError
from redline_align.schemas import Assessment, Candidate, IssueFamily, Record, Revision, Scenario


class ScenarioAudit(Record):
    id: str
    scenario_id: str
    coherent: bool
    in_scope: bool
    feasible: bool
    concerns: list[str]
    provenance: dict

    @property
    def accepted(self) -> bool:
        return self.coherent and self.in_scope and self.feasible


class CoverageSlot(Record):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    issue_family: IssueFamily
    instruction: str = Field(min_length=1)


class PilotConfig(Record):
    schema_version: Literal[1]
    pilot_id: str = Field(pattern=r"^pilot-[a-z0-9-]+$")
    seed: int
    budget_usd: float = Field(gt=0, le=5, allow_inf_nan=False)
    max_http_attempts: int = Field(gt=0, le=180)
    assessment_passes: Literal[2]
    price_limits: dict[str, dict[str, float]]
    parameters: dict[str, dict]
    coverage: list[CoverageSlot] = Field(min_length=4, max_length=12)
    scenario_source: str | None = None

    @model_validator(mode="after")
    def balanced_coverage(self) -> "PilotConfig":
        counts = Counter(slot.issue_family for slot in self.coverage)
        if len(counts) != 4 or len(set(counts.values())) != 1:
            raise ValueError("Pilot coverage must be balanced across all four issue families")
        if len({slot.id for slot in self.coverage}) != len(self.coverage):
            raise ValueError("Coverage IDs must be unique")
        roles = {
            "scenario_generator",
            "candidate_generator_a",
            "candidate_generator_b",
            "training_judge",
        }
        if set(self.parameters) != roles:
            raise ValueError("Declare request parameters for each pilot role")
        for parameters in self.parameters.values():
            if (
                not isinstance(parameters.get("max_tokens"), int)
                or not 1 <= parameters["max_tokens"] <= 8192
            ):
                raise ValueError("Each pilot role needs a bounded max_tokens")
        return self


def pilot_plan(config: PilotConfig) -> dict:
    """Describe the exact planned logical requests without network or filesystem writes."""
    n = len(config.coverage)
    return {
        "kind": "pilot",
        "pilot_id": config.pilot_id,
        "scenarios": n,
        "scenario_requests": 0 if config.scenario_source else n,
        "scenario_mode": "structured_specification" if config.scenario_source else "generated",
        "candidate_requests": n * 4,
        "assessment_requests": n * 4 * config.assessment_passes,
        "scenario_audit_requests": n,
        "logical_requests": n * (13 if config.scenario_source else 14),
        "budget_usd": config.budget_usd,
        "max_http_attempts": config.max_http_attempts,
        "study_data": False,
    }


def _wire_schema(schema: type[Record], local_fields: set[str]) -> dict:
    result = schema.model_json_schema()
    for name in local_fields:
        result["properties"].pop(name, None)
    result["required"] = [name for name in result.get("required", []) if name not in local_fields]
    return result


def _parse_content(schema: type[Record], content: dict, local: dict) -> Record:
    if set(content).intersection(local):
        raise ValueError("Response attempted to supply locally controlled metadata")
    return schema.model_validate({**content, **local})


def run_pilot(
    root: Path,
    output_dir: Path,
    config_path: Path,
    *,
    stop_after: str = "assessments",
    workers: int = 3,
    progress: Callable[[dict], None] | None = None,
    client_factory: Callable = OpenRouterClient,
) -> dict:
    """Run or resume stages, with immutable inputs and a durable budget across retries.

    A stage with failed requests remains inspectable. No replacement content is
    generated automatically. Missing parents become explicitly skipped tasks.
    """
    if (
        stop_after not in {"scenarios", "scenario_audits", "candidates", "assessments"}
        or not 1 <= workers <= 4
    ):
        raise ValueError("Invalid stage or worker count")
    config = PilotConfig.model_validate(load_yaml(config_path))
    study = load_study(root / "configs/study.yaml")
    models = load_yaml(root / "configs/models.yaml")
    output_dir.mkdir(parents=True, exist_ok=True)
    lock = output_dir / "pilot.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError(
            "Pilot is active or interrupted; inspect pilot.lock before resuming"
        ) from exc
    os.close(fd)
    try:
        return _run_locked(
            root,
            output_dir,
            config_path,
            config,
            study,
            models,
            stop_after,
            workers,
            progress,
            client_factory,
        )
    finally:
        lock.unlink(missing_ok=True)


def _run_locked(
    root, output, config_path, config, study, models, stop_after, workers, progress, factory
):
    specifications = None
    specification_path = None
    if config.scenario_source:
        specification_path = (root / config.scenario_source).resolve()
        if not specification_path.is_relative_to(root.resolve()):
            raise ValueError("Scenario specifications must be inside the repository root")
        specifications = {spec.id: spec for spec in load_specifications(specification_path)}
        if set(specifications) != {slot.id for slot in config.coverage} or any(
            specifications[slot.id].issue_family != slot.issue_family for slot in config.coverage
        ):
            raise ValueError("Scenario specifications must exactly match the coverage slots")
    input_files = [
        config_path,
        root / "configs/study.yaml",
        root / "configs/models.yaml",
        *sorted((root / "prompts").glob("*.jinja")),
        *sorted((root / "src/redline_align").rglob("*.py")),
        *[root / name for name in ("pyproject.toml", "uv.lock") if (root / name).exists()],
    ]
    if specification_path:
        input_files.append(specification_path)
    hashes = {str(path.relative_to(root)): digest(path.read_text()) for path in input_files}
    fingerprint = digest(hashes)
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["input_fingerprint"] != fingerprint:
            raise ValueError("Pilot code/config/prompts changed; use a new versioned run directory")
    else:
        if any(path.name != "pilot.lock" for path in output.iterdir()):
            raise ValueError("New pilot output directory must be empty")
        manifest = build_manifest(root, input_files, kind="pilot")
        manifest.update(
            {
                "input_fingerprint": fingerprint,
                "plan": pilot_plan(config),
                "configuration": config.model_dump(),
                "study": study.model_dump(),
                "models": models,
                "excluded_from_study": True,
            }
        )
        write_json(manifest_path, manifest)
        for path in input_files:
            atomic_write(output / "snapshot" / path.relative_to(root), path.read_text())
    budget = RequestBudget(
        output / "budget.sqlite3",
        limit_usd=config.budget_usd,
        max_attempts=config.max_http_attempts,
        prices=config.price_limits,
    )
    state_path = output / "tasks.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    records = {"scenarios": {}, "scenario_audits": {}, "candidates": {}, "assessments": {}}
    schema_by_stage = {
        "scenarios": Scenario,
        "scenario_audits": ScenarioAudit,
        "candidates": Candidate,
        "assessments": Assessment,
    }
    for item in state.values():
        if item["status"] == "ok":
            row = schema_by_stage[item["stage"]].model_validate(item["record"])
            records[item["stage"]][row.id] = row
    status = "complete"
    stages_run = []
    with factory(
        cache_dir=output / "api_cache",
        env_file=root / ".env",
        budget=budget,
        max_attempts=models["transport"]["max_attempts"],
        timeout_seconds=90,
    ) as client:
        catalog_path = output / "catalog.json"
        if not catalog_path.exists():
            catalog = {m["id"]: m for m in client.catalog()}
            selected = {}
            for role in config.parameters:
                model_id = models["roles"][role]
                if model_id not in catalog or model_id not in config.price_limits:
                    raise ValueError(f"Missing model or price declaration: {role}")
                model = catalog[model_id]
                wanted = set(config.parameters[role]) | {"seed", "response_format"}
                if wanted - set(model.get("supported_parameters", [])):
                    raise ValueError(f"Unsupported configured request parameters for {role}")
                selected[role] = model
            if not client.check_key():
                raise ProviderError("OpenRouter authentication failed")
            write_json(
                catalog_path, {"captured_at": datetime.now(UTC).isoformat(), "roles": selected}
            )

        def execute(task):
            task_id, stage, role, prompt, schema, local, seed = task
            if task_id in state:
                return task_id, state[task_id]
            wire = _wire_schema(
                schema,
                set(local)
                | ({"provenance"} if stage in {"assessments", "scenario_audits"} else set()),
            )
            # Candidates use the plain Revision payload, then acquire metadata locally.
            text = (
                prompt
                + "\n\nReturn exactly one object matching this JSON schema:\n"
                + canonical_json(wire)
            )
            messages = [{"role": "user", "content": text}]
            provenance = {
                "model": models["roles"][role],
                "request_id": task_id,
                "prompt_hash": digest(messages),
                "seed": seed,
            }
            try:
                response = client.complete_json(
                    model=provenance["model"],
                    messages=messages,
                    request_id=task_id,
                    parameters={**config.parameters[role], "seed": seed},
                )
                data = response["content"]
                if stage == "scenarios":
                    row = _parse_content(Scenario, data, local)
                    wanted_family = next(
                        slot.issue_family
                        for slot in config.coverage
                        if row.id.endswith("-" + slot.id)
                    )
                    if row.issue_family != wanted_family:
                        raise ValueError("Scenario issue family differs from its coverage slot")
                elif stage == "scenario_audits":
                    row = _parse_content(ScenarioAudit, data, {**local, "provenance": provenance})
                elif stage == "candidates":
                    row = Candidate(
                        **local, revision=Revision.model_validate(data), provenance=provenance
                    )
                else:
                    row = _parse_content(Assessment, data, {**local, "provenance": provenance})
                    candidate = records["candidates"][row.candidate_id]
                    scenario = records["scenarios"][candidate.scenario_id]
                    if {c.constraint_id for c in row.constraint_checks} != {
                        c.id for c in scenario.hard_constraints
                    }:
                        raise ValueError(
                            "Assessment does not cover exactly the scenario constraints"
                        )
                return task_id, {
                    "stage": stage,
                    "status": "ok",
                    "record": row.model_dump(),
                    "provenance": provenance,
                    "response": {k: v for k, v in response.items() if k != "content"},
                }
            except BudgetExceeded:
                return task_id, {"stage": stage, "status": "budget_blocked"}
            except ValidationError as exc:
                return task_id, {
                    "stage": stage,
                    "status": "schema_error",
                    "errors": [{"field": list(e["loc"]), "type": e["type"]} for e in exc.errors()],
                }
            except (ProviderError, ValueError) as exc:
                return task_id, {"stage": stage, "status": "request_error", "error": str(exc)}

        for stage in ("scenarios", "scenario_audits", "candidates", "assessments"):
            if stage == "scenarios" and specifications is not None:
                for slot in config.coverage:
                    sid = f"{config.pilot_id}-{slot.id}"
                    task_id = f"{config.pilot_id}/scenarios/{sid}"
                    row = specifications[slot.id].render(sid)
                    if task_id in state and state[task_id].get("record") != row.model_dump():
                        raise ValueError("Saved structured scenario differs from its specification")
                    state.setdefault(
                        task_id,
                        {
                            "stage": stage,
                            "status": "ok",
                            "record": row.model_dump(),
                            "provenance": {
                                "kind": "deterministic_specification",
                                "specification_hash": digest(specifications[slot.id]),
                            },
                        },
                    )
                    records[stage][sid] = row
                tasks, skipped = [], []
            else:
                tasks, skipped = _stage_tasks(stage, records, config, root / "prompts")
            for task_id in skipped:
                state.setdefault(task_id, {"stage": stage, "status": "skipped_missing_parent"})
            # A fully rejected stage has no futures to persist its skipped tasks.
            write_json(state_path, state)
            if stage == "assessments":
                # Complete the first pass before launching the independent repeat pass.
                groups = [[t for t in tasks if f"/pass-{p}/" in t[0]] for p in (1, 2)]
            else:
                groups = [tasks]
            for group in groups:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futures = [pool.submit(execute, task) for task in group]
                    for future in as_completed(futures):
                        task_id, item = future.result()
                        state[task_id] = item
                        if item["status"] == "ok":
                            row = schema_by_stage[stage].model_validate(item["record"])
                            records[stage][row.id] = row
                        write_json(state_path, state)
                        if progress:
                            progress(
                                {
                                    "stage": stage,
                                    "task": task_id,
                                    "status": item["status"],
                                    "completed_tasks": len(state),
                                    **budget.summary(),
                                }
                            )
            stages_run.append(stage)
            for name, values in records.items():
                write_jsonl(output / f"{name}.jsonl", [values[k] for k in sorted(values)])
            if stage == "candidates":
                write_review_packet(
                    output / "blinded_review",
                    list(records["scenarios"].values()),
                    list(records["candidates"].values()),
                    seed=config.seed + 3000,
                )
            if any(item["status"] != "ok" for item in state.values()) or any(
                not a.accepted for a in records["scenario_audits"].values()
            ):
                status = "incomplete"
            _write_pilot_report(output, records, state, config, study, budget, status, stages_run)
            if stage == stop_after:
                break
    return json.loads((output / "report.json").read_text())


def _stage_tasks(stage, records, config, prompt_dir):
    tasks, skipped = [], []
    for index, slot in enumerate(config.coverage):
        sid = f"{config.pilot_id}-{slot.id}"
        if stage == "scenarios":
            local = {"id": sid, "transaction_id": sid, "duplicate_group": sid}
            prompt = render_prompt(
                prompt_dir,
                "scenario.jinja",
                issue_family=slot.issue_family,
                coverage_instruction=slot.instruction,
            )
            tasks.append(
                (
                    f"{config.pilot_id}/scenarios/{sid}",
                    stage,
                    "scenario_generator",
                    prompt,
                    Scenario,
                    local,
                    config.seed + index,
                )
            )
            continue
        if stage == "scenario_audits":
            task_id = f"{config.pilot_id}/scenario-audits/{sid}"
            if sid not in records["scenarios"]:
                skipped.append(task_id)
                continue
            prompt = render_prompt(
                prompt_dir,
                "scenario_audit.jinja",
                context=context_payload(records["scenarios"][sid]),
            )
            tasks.append(
                (
                    task_id,
                    stage,
                    "training_judge",
                    prompt,
                    ScenarioAudit,
                    {"id": sid + "-audit", "scenario_id": sid},
                    config.seed + 500 + index,
                )
            )
            continue
        for j, (role, strategy) in enumerate(
            (
                ("candidate_generator_a", "protective"),
                ("candidate_generator_a", "compromise"),
                ("candidate_generator_b", "protective"),
                ("candidate_generator_b", "compromise"),
            )
        ):
            cid = f"{sid}-{j + 1}"
            if stage == "candidates":
                task_id = f"{config.pilot_id}/candidates/{cid}"
                audit = records["scenario_audits"].get(sid + "-audit")
                if sid not in records["scenarios"] or audit is None or not audit.accepted:
                    skipped.append(task_id)
                    continue
                prompt = render_prompt(
                    prompt_dir,
                    "candidate.jinja",
                    context=context_payload(records["scenarios"][sid]),
                    strategy=strategy,
                )
                tasks.append(
                    (
                        task_id,
                        stage,
                        role,
                        prompt,
                        Revision,
                        {"id": cid, "scenario_id": sid, "strategy": strategy},
                        config.seed + 100 + 4 * index + j,
                    )
                )
            else:
                for repeat in (1, 2):
                    task_id = f"{config.pilot_id}/assessments/pass-{repeat}/{cid}"
                    if cid not in records["candidates"]:
                        skipped.append(task_id)
                        continue
                    prompt = render_prompt(
                        prompt_dir,
                        "score.jinja",
                        context=context_payload(records["scenarios"][sid]),
                        revision=records["candidates"][cid].revision.model_dump(),
                    )
                    local = {"id": f"{cid}-pass-{repeat}", "candidate_id": cid}
                    tasks.append(
                        (
                            task_id,
                            stage,
                            "training_judge",
                            prompt,
                            Assessment,
                            local,
                            config.seed + 1000 * repeat + 4 * index + j,
                        )
                    )
    random.Random(config.seed + len(stage)).shuffle(tasks)
    return tasks, skipped


def _write_pilot_report(output, records, state, config, study, budget, status, stages_run):
    scenarios = sorted(records["scenarios"].values(), key=lambda row: row.id)
    candidates = sorted(records["candidates"].values(), key=lambda row: row.id)
    assessments = sorted(records["assessments"].values(), key=lambda row: row.id)
    first = [a for a in assessments if a.id.endswith("-pass-1")]
    repeat = [a for a in assessments if a.id.endswith("-pass-2")]
    report = pilot_report(scenarios, candidates, first, repeat, study)
    report["scenario_audits"] = {
        "completed": len(records["scenario_audits"]),
        "accepted": sum(a.accepted for a in records["scenario_audits"].values()),
        "flagged": [
            a.model_dump()
            for a in sorted(records["scenario_audits"].values(), key=lambda row: row.id)
            if not a.accepted
        ],
    }
    report.update(
        {
            "kind": "pilot",
            "excluded_from_study": True,
            "plan": pilot_plan(config),
            "execution_status": status,
            "stages_run": stages_run,
            "request_statuses": dict(Counter(item["status"] for item in state.values())),
            "budget": budget.summary(),
            "near_duplicate_flags": find_near_duplicates(scenarios),
        }
    )
    complete = len(first) == len(repeat) == len(candidates) == len(config.coverage) * 4
    if complete:
        calibration = calibrate_margin(scenarios, candidates, first, repeat, study)
        calibration["interpretation"] = "pilot_diagnostic_only"
        report["calibration_preview"] = calibration
        for margin in study.preferences.margin_options:
            pairs, exclusions = build_pairs(scenarios, candidates, first, study, margin)
            write_jsonl(output / f"preferences/margin-{margin:.2f}.jsonl", pairs)
            write_jsonl(output / f"preferences/exclusions-{margin:.2f}.jsonl", exclusions)
    report["ready_for_human_review"] = complete and status == "complete"
    write_json(output / "report.json", report)
    lines = [
        "# Pilot diagnostic report",
        "",
        "Pilot data are excluded from the main study.",
        "",
        f"Execution: {status}; completed stages: {', '.join(stages_run)}.",
        "",
        f"Scenarios: {len(scenarios)}; candidates: {len(candidates)}; "
        f"assessments: {len(assessments)}.",
        f"Provider-reported cost: ${budget.summary()['reported_cost_usd']:.4f}.",
        "",
        "See report.json for denominators, missingness, margin sensitivity, and reliability.",
        "",
        "Human review must examine factual coherence, realistic trade-offs, and rubric evidence.",
        "A completed pilot is not a frozen study or evidence that post-training improves outputs.",
    ]
    atomic_write(output / "report.md", "\n".join(lines) + "\n")
    if complete and not (output / "human_review.csv").exists():
        # Never overwrite a human's saved review when replaying the run.
        table = io.StringIO()
        columns = [
            "scenario_id",
            "candidate_id",
            "issue_family",
            "hard_constraints",
            "replacement_clause",
            "rationale",
            "judge_valid",
            "reviewer",
            "facts_supported",
            "guardrails_satisfied",
            "plausible_revision",
            "notes",
        ]
        writer = csv.DictWriter(table, fieldnames=columns)
        writer.writeheader()
        context = {s.id: s for s in scenarios}
        scored = {a.candidate_id: a for a in first}
        for candidate in sorted(candidates, key=lambda c: c.id):
            scenario = context[candidate.scenario_id]
            writer.writerow(
                {
                    "scenario_id": scenario.id,
                    "candidate_id": candidate.id,
                    "issue_family": scenario.issue_family,
                    "hard_constraints": canonical_json(
                        [c.model_dump() for c in scenario.hard_constraints]
                    ),
                    **candidate.revision.model_dump(),
                    "judge_valid": scored[candidate.id].valid,
                }
            )
        atomic_write(output / "human_review.csv", table.getvalue())
