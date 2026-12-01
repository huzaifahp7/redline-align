"""Command-line entry points; all defaults are offline and credential-safe."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from redline_align.artifacts import read_jsonl, write_json
from redline_align.budget import BudgetExceeded
from redline_align.config import load_study, load_yaml
from redline_align.experiments import experiment_plan
from redline_align.providers import OpenRouterClient, ProviderError, api_key_available


def main(argv: list[str] | None = None) -> int:
    """Run one reproducible stage from an explicit repository root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="Repository containing configs/"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    quickstart = commands.add_parser("quickstart", help="Run the offline fixture pipeline")
    quickstart.add_argument("--output", type=Path, default=Path("runs/quickstart"))
    commands.add_parser("plan", help="Validate study settings and derive run/call counts")
    pilot = commands.add_parser("pilot", help="Run the isolated live pilot with a bounded budget")
    pilot.add_argument("--config", type=Path, default=Path("configs/pilot_v3.yaml"))
    pilot.add_argument("--output", type=Path, help="Defaults to runs/<pilot_id> from configuration")
    pilot.add_argument(
        "--dry-run", action="store_true", help="Print planned counts without API calls"
    )
    pilot.add_argument(
        "--stop-after",
        choices=["scenarios", "scenario_audits", "candidates", "assessments"],
        default="assessments",
    )
    pilot.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    doctor = commands.add_parser("doctor", help="Inspect environment without revealing secrets")
    doctor.add_argument(
        "--online", action="store_true", help="Read-only model catalog and key check"
    )
    validate = commands.add_parser("validate", help="Validate JSONL records against a schema")
    validate.add_argument(
        "schema",
        choices=[
            "Scenario",
            "Candidate",
            "Assessment",
            "PreferencePair",
            "PolicyOutput",
            "Judgment",
        ],
    )
    validate.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "quickstart":
            from redline_align.quickstart import run_quickstart

            output = args.output if args.output.is_absolute() else root / args.output
            result = run_quickstart(root, output)
        elif args.command == "pilot":
            from redline_align.pilot import PilotConfig, pilot_plan, run_pilot

            config = args.config if args.config.is_absolute() else root / args.config
            pilot_config = PilotConfig.model_validate(load_yaml(config))
            destination = args.output or Path("runs") / pilot_config.pilot_id
            output = destination if destination.is_absolute() else root / destination
            if args.dry_run:
                result = pilot_plan(pilot_config)
            else:

                def progress(item):
                    print(json.dumps(item), flush=True)

                result = run_pilot(
                    root,
                    output,
                    config,
                    stop_after=args.stop_after,
                    workers=args.workers,
                    progress=progress,
                )
                print(json.dumps(result, indent=2))
                return 0 if result["execution_status"] == "complete" else 1
        elif args.command == "plan":
            study = load_study(root / "configs/study.yaml")
            result = experiment_plan(
                study,
                load_yaml(root / "configs/experiments.yaml"),
                load_yaml(root / "configs/evaluation.yaml"),
            )
        elif args.command == "validate":
            from redline_align import schemas

            path = args.path if args.path.is_absolute() else root / args.path
            records = read_jsonl(path, getattr(schemas, args.schema))
            result = {"schema": args.schema, "records": len(records), "valid": True}
        else:
            study = load_study(root / "configs/study.yaml")
            result = {
                "python": sys.version.split()[0],
                "study_status": study.status,
                "openrouter_key_present": api_key_available(root / ".env"),
                "online_checks": False,
                "billable_requests": 0,
            }
            if args.online:
                models = load_yaml(root / "configs/models.yaml")
                with OpenRouterClient(
                    cache_dir=root / "runs/api_cache", env_file=root / ".env"
                ) as client:
                    catalog = {entry["id"]: entry for entry in client.catalog()}
                    result["key_authenticated"] = client.check_key()
                result["online_checks"] = True
                result["models"] = {
                    role: {"id": model_id, "available": model_id in catalog}
                    for role, model_id in models["roles"].items()
                }
                write_json(
                    root / "runs/preflight/model_catalog.json",
                    {role: catalog.get(model_id) for role, model_id in models["roles"].items()},
                )
                write_json(root / "runs/preflight/doctor.json", result)
                print(json.dumps(result, indent=2))
                return (
                    0
                    if result["key_authenticated"]
                    and all(item["available"] for item in result["models"].values())
                    else 1
                )
        print(json.dumps(result, indent=2))
        return 0
    except ValidationError as exc:
        # Pydantic's verbose error includes input values; print only field paths and error types.
        locations = [f"{'.'.join(map(str, e['loc']))}: {e['type']}" for e in exc.errors()]
        print("Validation failed: " + "; ".join(locations), file=sys.stderr)
    except (OSError, ValueError, ProviderError, BudgetExceeded) as exc:
        print(f"Error: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
