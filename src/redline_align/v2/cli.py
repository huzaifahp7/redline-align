"""Command-line dispatch for the v2 pipeline steps: `python -m redline_align.v2 <step> --root .`.

Steps are resolved by name after a lazy import, so a renamed function fails with a clear message
at dispatch rather than breaking the module. A step that takes a store is paid: it needs --paid
and otherwise prints what it would call and exits 2.
"""

import argparse
import importlib
import inspect
import json
import sys
from pathlib import Path

from redline_align.artifacts import read_jsonl
from redline_align.budget import RequestBudget
from redline_align.config import load_yaml
from redline_align.providers import OpenRouterClient, RequestStore
from redline_align.schemas import Scenario
from redline_align.v2.config import load_v2_study

# step name -> (module under redline_align.v2, options the step reads from the command line)
STEPS = {
    "grade": ("pipeline", ["passes", "scenario_ids", "workers"]),
    "rank": ("pipeline", ["scenario_ids", "variant", "repeats", "workers"]),
    "pilot": ("pipeline", ["source", "workers"]),
    "label_split": ("pipeline", ["source", "split", "workers"]),
    "build_dataset": ("pipeline", ["source", "maximum", "tokenizer"]),
    "export_bundles": ("pipeline", ["source", "purpose", "tokenizer"]),
    "decide_study": ("pipeline", []),
    "slice_ids": ("pipeline", ["split"]),
    "median_diagnostic": ("pipeline", ["source", "workers"]),
    "select_lr": ("pipeline", ["results_dir"]),
    "collect_scenarios": ("collect", ["workers"]),
    "screen_and_split": ("collect", ["prior"]),
    "collect_menu": ("collect", ["workers"]),
    "write_generation_inputs": ("evaluate", ["split", "source"]),
    "stage_gate": ("evaluate", ["results_dir"]),
    "manipulation": ("evaluate", ["run_id"]),
    "judge_test": ("evaluate", ["workers"]),
    "score": ("evaluate", []),
}
OPTIONS = {
    "passes": {"type": int, "nargs": "+"},
    "repeats": {"type": int, "nargs": "+"},
    "scenario_ids": {"nargs": "+"},
    "variant": {"choices": ["base", "sharpened"], "default": "base"},
    "source": {},
    "split": {},
    "maximum": {"type": int},
    "tokenizer": {},
    "purpose": {"choices": ["lr_selection", "main", "shuffled_control", "no_reversal_control"]},
    "results_dir": {"type": Path},
    "run_id": {},
    "workers": {"type": int, "default": 4},
    "prior": {"type": Path},
}
# Structural arguments the dispatcher supplies itself; they are never options.
CONTEXT = {
    "root",
    "output",
    "study",
    "collection",
    "config",
    "store",
    "sequence_length",
    "scenarios",
    "prior",
}


def _step(name: str):
    """The function implementing a step, resolved by name after a lazy import."""
    module_name, _ = STEPS[name]
    module = importlib.import_module(f"redline_align.v2.{module_name}")
    function = getattr(module, name, None)
    if function is None:
        raise RuntimeError(f"{module_name}.{name} is missing: the step was renamed or removed")
    return function


# Roles checked against the live catalog only by the steps that call them. The evaluation judge
# (anthropic/claude-opus-5.5) lists no `seed` support on OpenRouter (checked 2026-12-06), so
# checking it in every paid step blocked collection; judge_test still checks it.
LATE_ROLES = {"evaluation_judge": {"judge_test"}}


def _store(root: Path, output: Path, collection: dict, step: str | None = None):
    """A RequestStore with the budget and client settings of v1's collection stage."""
    transport = load_yaml(root / "configs/models.yaml")["transport"]
    models = {"roles": collection["roles"], "transport": transport}
    budget = RequestBudget(
        output / "budget.sqlite3",
        limit_usd=collection["budget_usd"],
        max_attempts=collection["max_http_attempts"],
        prices=collection["price_limits"],
    )
    client = OpenRouterClient(
        cache_dir=output / "api_cache",
        env_file=root / ".env",
        budget=budget,
        max_attempts=transport["max_attempts"],
        halt_on_transport_error=True,
        timeout_seconds=transport["timeout_seconds"],
    )
    checked = {
        role: settings
        for role, settings in collection["parameters"].items()
        if step is None or step in LATE_ROLES.get(role, {step})
    }
    catalog = "catalog.json" if checked == collection["parameters"] else f"catalog__{step}.json"
    no_seed = _roles_without_seed(client, output / catalog, models, checked)
    check_model_support(client, output / catalog, models, checked, no_seed=no_seed)
    store = NoSeedRequestStore(output, client, models, collection)
    store.no_seed = no_seed
    return store


def _roles_without_seed(client, path: Path, models: dict, parameters: dict) -> set[str]:
    """Roles whose model lists no `seed` support in the live catalog (recorded in the catalog file).

    anthropic/claude-opus-5.5, the evaluation judge, has none (2026-12-06); its requests are sent
    without a seed and their provenance records seed None.
    """
    record = path.with_name(path.stem + "__seed_support.json")
    if record.exists():
        support = json.loads(record.read_text())
    else:
        catalog = {model["id"]: model for model in client.catalog()}
        support = {
            role: "seed" in catalog[models["roles"][role]]["supported_parameters"]
            for role in parameters
        }
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(support, indent=2, sort_keys=True))
    return {role for role, supported in support.items() if not supported}


def check_model_support(client, path: Path, models: dict, parameters: dict, *, no_seed=()):
    """providers.check_model_support, except that roles in no_seed need not support `seed`."""
    if path.exists():
        return
    catalog = {model["id"]: model for model in client.catalog()}
    selected = {}
    for role, settings in parameters.items():
        model = catalog[models["roles"][role]]
        needed = set(settings) | {"response_format"} | (set() if role in no_seed else {"seed"})
        if needed - set(model["supported_parameters"]):
            raise ValueError(f"Unsupported request parameters: {role}")
        selected[role] = {**model, "seed_supported": role not in no_seed}
    if not client.check_key():
        raise ValueError("Authentication failed")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(selected, indent=2, sort_keys=True))


class NoSeedRequestStore(RequestStore):
    """RequestStore that sends no `seed` for roles whose model does not support one.

    The provenance of such a request records seed None (seed not supported); every other role is
    unchanged, so their cached requests keep their identity.
    """

    no_seed: set[str] = set()

    def request(self, request_id, role, schema, prompt, local, seed):
        if role not in self.no_seed:
            return super().request(request_id, role, schema, prompt, local, seed)
        client = self.client

        class _Unseeded:
            def __getattr__(self, name):
                return getattr(client, name)

            def complete_json(self, **kwargs):
                kwargs["parameters"] = {
                    k: v for k, v in kwargs["parameters"].items() if k != "seed"
                }
                return client.complete_json(**kwargs)

        self.client = _Unseeded()
        try:
            return super().request(request_id, role, schema, prompt, local, None)
        finally:
            self.client = client


def _tokenizer(path: str):
    """The tokenizer named on the command line, loaded lazily (transformers is heavy)."""
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(path)


def run_step(name: str, args: argparse.Namespace) -> int:
    """Call one step with the arguments its signature accepts; return the process exit code."""
    function = _step(name)
    accepted = inspect.signature(function).parameters
    root, output = args.root.resolve(), args.output
    output = output if output.is_absolute() else root / output
    if "store" in accepted and not args.paid:
        print(
            json.dumps(
                {
                    "step": name,
                    "paid": True,
                    "would_call": "OpenRouter requests through RequestStore, budget from "
                    "configs/v2/collection.yaml (budget_usd, max_http_attempts)",
                    "output": str(output),
                    "message": "rerun with --paid to make these calls",
                },
                indent=2,
            )
        )
        return 2
    values = {k: v for k, v in vars(args).items() if k not in ("command", "paid")}
    values.update(root=root, output=output)
    study = load_v2_study(root / "configs/v2/study.yaml")
    collection = load_yaml(root / "configs/v2/collection.yaml")
    values.update(study=study, collection=collection, config=collection)
    if "scenarios" in accepted:
        values["scenarios"] = read_jsonl(output / "scenarios.jsonl", Scenario)
    if "prior" in accepted:  # scenarios of earlier collections that the screen compares against
        values["prior"] = read_jsonl(values["prior"], Scenario) if values.get("prior") else []
    if values.get("results_dir") is None:
        values["results_dir"] = output / "results"
    if values.get("tokenizer"):
        from redline_align.training.tokenization import sequence_length

        tokenizer = _tokenizer(values["tokenizer"])
        values.update(tokenizer=tokenizer, sequence_length=sequence_length(tokenizer))
    missing = [
        f"--{key.replace('_', '-')}"
        for key, param in accepted.items()
        if param.default is inspect.Parameter.empty
        and key not in CONTEXT
        and values.get(key) is None
    ]
    if "sequence_length" in accepted and "sequence_length" not in values:
        missing.append("--tokenizer")
    if missing:
        print(f"Error: step {name} needs {', '.join(missing)}", file=sys.stderr)
        return 2
    if "store" in accepted:
        values["store"] = _store(root, output, collection, name)
    kwargs = {k: values[k] for k in accepted if k in values}
    result = function(**kwargs)
    print(json.dumps({"step": name, "result": result}, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """One subcommand per pipeline and evaluation step, with the options each reads."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    common.add_argument("--output", type=Path, default=Path("runs/v2"), help="run directory")
    parser = argparse.ArgumentParser(prog="python -m redline_align.v2", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, options) in STEPS.items():
        command = commands.add_parser(name, parents=[common], help=f"step {name}")
        command.add_argument("--paid", action="store_true", help="allow paid API calls")
        for option in options:
            command.add_argument(f"--{option.replace('_', '-')}", dest=option, **OPTIONS[option])
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run one step; errors print to stderr and exit 1."""
    args = build_parser().parse_args(argv)
    try:
        return run_step(args.command, args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
