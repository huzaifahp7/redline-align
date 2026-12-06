"""Derive transaction-level results and audit agreement without outcome-based selection."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_json
from redline_align.config import load_study, load_yaml
from redline_align.evaluation.metrics import summarize_comparison
from redline_align.schemas import Judgment, Scenario
from redline_align.training.bundle import load_bundle, sha256


def agreement(rows, judgments, first, second):
    """Compare paired judge outcomes, separating reversals from tie disagreements."""

    cases = defaultdict(dict)
    for row in rows:
        cases[row["case_id"]][(row["judge_role"], row["order"])] = judgments.get(row["id"])
    expected, complete = 0, []
    for values in cases.values():
        if first not in values or second not in values:
            continue
        expected += 1
        a, b = values[first], values[second]
        if a is not None and b is not None and a.status == b.status == "ok":
            complete.append((a, b))
    return {
        "expected_pairs": expected,
        "completed_pairs": len(complete),
        "missing_pairs": expected - len(complete),
        "same_winner_including_ties": sum(a.winner == b.winner for a, b in complete),
        "opposite_strict_winners": sum(
            {a.winner, b.winner} == {"left", "right"} for a, b in complete
        ),
        "tie_vs_strict": sum((a.winner == "tie") != (b.winner == "tie") for a, b in complete),
        "left_validity_disagreements": sum(a.left_valid != b.left_valid for a, b in complete),
        "right_validity_disagreements": sum(a.right_valid != b.right_valid for a, b in complete),
        "scope": "Descriptive agreement on eight sampled transactions.",
    }


def apply_supplement(judgments, execution, supplement):
    """Add verified recovered judgments while preserving the strict originals."""

    selection = json.loads((supplement / "selection.json").read_text())
    if selection["primary_input_manifest_sha256"] != sha256(execution / "input_manifest.json"):
        raise ValueError("Supplement refers to a different primary execution")
    original = {j.id: j for j in judgments}
    replacements, result_hashes, methods = {}, {}, Counter()
    for task, expected in selection["original_result_sha256"].items():
        if sha256(execution / "tasks" / task / "result.json") != expected:
            raise ValueError("Original missing judgment changed")
        if original[task].status != "missing":
            raise ValueError("Supplement can only replace a missing judgment")
        path = supplement / "tasks" / task / "result.json"
        result = json.loads(path.read_text())
        if result["judgment_id"] != task or result["predeclared"] is not False:
            raise ValueError("Supplement metadata differs from its selection")
        if result["status"] == "ok":
            replacement = Judgment.model_validate(result["judgment"])
            if replacement.id != task or replacement.status != "ok":
                raise ValueError("Recovered judgment identity or status differs")
            replacements[task] = replacement
            methods[result.get("method", "additional_attempt")] += 1
        result_hashes[task] = sha256(path)
    return [replacements.get(j.id, j) for j in judgments], {
        "selected": len(result_hashes),
        "recovered": len(replacements),
        "selection_sha256": sha256(supplement / "selection.json"),
        "result_sha256": result_hashes,
        "predeclared": False,
        "method": selection.get("method", "additional_attempt"),
        "source_methods": dict(methods),
    }


def build_report(root, collection, design, bundle, execution, supplement=None):
    """Recompute the report from preserved inputs and validate their provenance."""

    plan = json.loads(design.read_text())
    for name, expected in plan["protocol_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Protocol changed: {name}")
    for name, expected in plan["collection_sha256"].items():
        if sha256(collection / name) != expected:
            raise ValueError(f"Collection changed: {name}")
    manifest = json.loads((execution / "input_manifest.json").read_text())
    if manifest["design_sha256"] != sha256(design):
        raise ValueError("Execution used a different evaluation design")
    frozen = load_bundle(bundle)
    if frozen["study_interpretation"] not in {
        "exploratory_only",
        "post_hoc_exploratory_sensitivity",
    }:
        raise ValueError("This report requires an explicitly exploratory study bundle")
    study = load_study(collection / "snapshot/configs/study.yaml")
    registry = load_yaml(root / "configs/experiments.yaml")
    scenarios = {s.id: s for s in read_jsonl(collection / "scenarios.jsonl", Scenario)}
    rows = {row["id"]: row for row in plan["judgments"]}
    judgments = read_jsonl(execution / "judgments.private.jsonl", Judgment)
    supplemental = None
    if supplement is not None:
        judgments, supplemental = apply_supplement(judgments, execution, supplement)
    for judgment in judgments:
        row = rows[judgment.id]
        for key in (
            "comparison_id",
            "transaction_id",
            "profile",
            "seed",
            "left_output_id",
            "right_output_id",
            "order",
        ):
            if getattr(judgment, key) != row[key]:
                raise ValueError("Judgment metadata differs from the fixed design")
        if judgment.judge != manifest["models"]["roles"][row["judge_role"]]:
            raise ValueError("Judgment serving model differs from the frozen role")
    lookup = {j.id: j for j in judgments}
    primary_rows = [
        r
        for r in rows.values()
        if r["judge_role"] == "evaluation_judge" and r["order"] == "original"
    ]
    comparisons = {}
    for comparison in registry["comparisons"]:
        selected = [r for r in primary_rows if r["comparison_id"] == comparison["id"]]
        values = [lookup[r["id"]] for r in selected if r["id"] in lookup]
        transactions = sorted({r["transaction_id"] for r in selected})
        result = summarize_comparison(
            values,
            transaction_ids=transactions,
            profiles=list(study.profiles),
            seeds=comparison["seeds"],
            analysis=study.analysis,
        )
        result["per_issue"] = {}
        for family in study.issue_families:
            subset = [r for r in selected if scenarios[r["scenario_id"]].issue_family == family]
            result["per_issue"][family] = summarize_comparison(
                [lookup[r["id"]] for r in subset if r["id"] in lookup],
                transaction_ids=sorted({r["transaction_id"] for r in subset}),
                profiles=list(study.profiles),
                seeds=comparison["seeds"],
                analysis=study.analysis,
            )
        result.update(interpretation=frozen["study_interpretation"], confirmatory=False)
        comparisons[comparison["id"]] = result
    audits = {
        "primary_order": (("evaluation_judge", "original"), ("evaluation_judge", "reversed")),
        "cross_judge_original": (("evaluation_judge", "original"), ("audit_judge", "original")),
        "audit_judge_order": (("audit_judge", "original"), ("audit_judge", "reversed")),
        "cross_judge_reversed": (("evaluation_judge", "reversed"), ("audit_judge", "reversed")),
    }
    # Keep repeated validity assessments together for each output.
    validity_by_output = defaultdict(list)
    for row in primary_rows:
        judgment = lookup.get(row["id"])
        if judgment is not None and judgment.status == "ok":
            validity_by_output[judgment.left_output_id].append(judgment.left_valid)
            validity_by_output[judgment.right_output_id].append(judgment.right_valid)
    return {
        "kind": "fixed_policy_evaluation_report",
        "interpretation": frozen["study_interpretation"],
        "confirmatory": False,
        "analysis_variant": (
            "posthoc_format_recovery"
            if supplemental
            and supplemental["method"]
            in {"format_recovery_with_prior_retry", "terminal_json_from_first_response"}
            else "posthoc_extra_attempt"
            if supplemental
            else "original_attempt_limit"
        ),
        "supplemental_retry": supplemental,
        "reason": "The predeclared calibration evidence requirement did not pass.",
        "comparisons": comparisons,
        "audit": {
            name: agreement(list(rows.values()), lookup, a, b) for name, (a, b) in audits.items()
        },
        "validity_consistency": {
            "distinct_outputs_assessed": len(validity_by_output),
            "outputs_with_repeated_assessment": sum(
                len(v) > 1 for v in validity_by_output.values()
            ),
            "outputs_with_conflicting_validity": sum(
                len(set(v)) > 1 for v in validity_by_output.values()
            ),
            "note": "Primary-judge original-presentation assessments. Each label is preserved.",
        },
        "provenance": {
            "design_sha256": sha256(design),
            "bundle_sha256": sha256(bundle / "manifest.json"),
            "judgments_sha256": sha256(execution / "judgments.private.jsonl"),
            "execution_sha256": sha256(execution / "input_manifest.json"),
            "analysis_code_sha256": sha256(Path(__file__)),
            "metrics_code_sha256": sha256(root / "src/redline_align/evaluation/metrics.py"),
        },
    }


def human_packet(root, collection, design, generations, destination):
    """Create the preselected blinded output-review packet and separate mapping."""

    from redline_align.evaluation.runner import load_inputs

    plan, outputs, scenarios, study, hashes = load_inputs(root, collection, design, generations)
    rows = {r["id"]: r for r in plan["outputs"]}
    selected = plan["human_audit_output_ids"]
    text = [
        "# Final policy-output review",
        "",
        "Review independently before viewing the other reviewer's labels or AI judgments. "
        "Record reviewer, date, prior exposure and any assistance. These outputs were selected "
        "before generation. Assess the clause against each constraint. Check each rationale "
        "against the clause wording. Preserve the supplied output. Use V (valid), I (invalid), "
        "or U (uncertain), cite constraint IDs, and describe how the terms serve or frustrate the "
        "stated priorities. Record confidence and any ambiguity without forcing a preference.",
    ]
    mapping = []
    for index, oid in enumerate(selected, 1):
        row, output = rows[oid], outputs[oid]
        scenario = scenarios[row["scenario_id"]]
        label = f"H{index:02d}"
        mapping.append({"display_id": label, **row})
        text.extend(
            [
                "",
                f"## {label}",
                "",
                f"Represented party: {scenario.represented_party}",
                "",
                f"Priorities: {study.profiles[row['profile']].description}",
                "",
                f"Original clause: {scenario.original_clause}",
                "",
                f"Counterparty edit: {scenario.counterparty_edit}",
                "",
                f"Deal facts: {scenario.deal_facts}",
                "",
                f"History: {scenario.history}",
                "",
                f"Negotiation stage: {scenario.negotiation_stage}",
                "",
                "Mandatory constraints:",
                "",
            ]
        )
        text.extend(f"- {c.id}: {c.text}" for c in scenario.hard_constraints)
        text.extend(
            [
                "",
                "Raw response (verbatim):",
                "",
                "````text",
                output.raw_text,
                "````",
                "",
                f"{label}: validity=",
                "Confidence:",
                "Reason and profile fit:",
            ]
        )
    destination.mkdir(parents=True, exist_ok=True)
    packet = destination / "packet.md"
    content = "\n".join(text) + "\n"
    if packet.exists() and packet.read_text() != content:
        raise ValueError("Do not replace an existing human packet")
    packet.write_text(content)
    write_json(destination / "mapping.private.json", mapping)
    write_json(
        destination / "manifest.json",
        {
            "packet_sha256": sha256(packet),
            "design_sha256": sha256(design),
            "outputs": len(selected),
            "transactions": len({rows[o]["transaction_id"] for o in selected}),
            "selection": "prospective_fixed_category_coverage_sample",
            "model_metadata_included": False,
            "raw_output_preserved": True,
            "exposes_ai_judgments": False,
            "profile_counts": dict(Counter(rows[o]["profile"] for o in selected)),
            "input_output_sha256": hashes,
        },
    )


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--mode", choices=["report", "human-packet"], default="report")
    for name in ("collection", "design", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for name in ("bundle", "execution", "generations"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--supplement", type=Path)
    args = parser.parse_args()
    if args.mode == "human-packet":
        if args.generations is None:
            parser.error("human-packet requires --generations")
        human_packet(args.root, args.collection, args.design, args.generations, args.output)
        print(json.dumps({"human_packet": str(args.output / "packet.md"), "outputs": 30}))
        return
    if args.bundle is None or args.execution is None:
        parser.error("report requires --bundle and --execution")
    report = build_report(
        args.root, args.collection, args.design, args.bundle, args.execution, args.supplement
    )
    write_json(args.output, report)
    print(
        json.dumps(
            {
                "interpretation": report["interpretation"],
                "comparisons": {k: v["status"] for k, v in report["comparisons"].items()},
            }
        )
    )


if __name__ == "__main__":
    main()
