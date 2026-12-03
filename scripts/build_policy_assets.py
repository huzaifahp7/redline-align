"""Build policy-result tables and a figure from the verified evaluation report."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from redline_align.artifacts import write_json
from redline_align.training.bundle import sha256

LABELS = {
    "primary": "Conditional vs. pooled",
    "shuffled_control": "Conditional vs. shuffled",
    "conditional_vs_base": "Conditional vs. base",
    "pooled_vs_base": "Pooled vs. base",
}


def interval(values):
    return f"[{values[0]:.3f}, {values[1]:.3f}]"


def build(report_path, destination):
    report = json.loads(report_path.read_text())
    if report["kind"] != "fixed_policy_evaluation_report" or report["confirmatory"]:
        raise ValueError("Use the recorded exploratory evaluation report")
    results = report["comparisons"]
    if set(results) != set(LABELS) or any(r["n_transactions"] != 30 for r in results.values()):
        raise ValueError("The report must preserve the fixed comparison grid")
    destination.mkdir(parents=True, exist_ok=True)
    rows, detail = [], []
    markdown = [
        "# Policy evaluation results",
        "",
        "All results are exploratory. The evaluation contains 30 test transactions, "
        "two priority profiles and two matched training seeds. The calibration coverage "
        "requirement did not pass.",
        "",
        "| Comparison | Usable / expected | Wins / ties / losses | Missing | "
        "Win score | Interval or bounds | Invalid left / right |",
        "| --- | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    if report.get("analysis_variant") == "posthoc_extra_attempt":
        r = report["supplemental_retry"]
        markdown[0] = "# Supplemental retry sensitivity"
        markdown.insert(
            2,
            (
                f"Post hoc analysis: one additional attempt recovered {r['recovered']} of "
                f"{r['selected']} selected missing judgments. The original analysis is preserved.\n"
            ),
        )
    elif report.get("analysis_variant") == "posthoc_format_recovery":
        r = report["supplemental_retry"]["source_methods"]
        markdown[0] = "# Primary comparison format-recovery sensitivity"
        markdown.insert(
            2,
            (
                f"Post hoc analysis: retain {r.get('prior_valid_retry', 0)} prior valid retry and "
                f"extract {r.get('terminal_json_from_first_response', 0)} complete terminal JSON "
                "verdicts from preserved first responses. This pass makes no model calls. "
                "The original strict-parsing analysis is preserved.\n"
            ),
        )
    for key, label in LABELS.items():
        r = results[key]
        complete = r["status"] == "complete"
        score = f"{r['win_rate']:.4f}" if complete else "--"
        limits = (
            interval(r["confidence_interval"])
            if complete
            else interval(r["missing_outcome_bounds"]) + " bounds"
        )
        rows.append(
            f"{label} & {r['wins']}/{r['ties']}/{r['losses']} & "
            f"{r['missing_comparisons']} & {score} & {limits} & "
            f"{r['left_invalid']}/{r['right_invalid']} \\\\"
        )
        markdown.append(
            f"| {label} | {r['completed_comparisons']}/{r['expected_comparisons']} | "
            f"{r['wins']}/{r['ties']}/{r['losses']} | {r['missing_comparisons']} | "
            f"{score} | {limits} | {r['left_invalid']}/{r['right_invalid']} |"
        )
        if not complete:
            detail.append(f"{label} & -- & -- & -- & -- & -- \\\\")
            continue
        detail.append(
            f"{label} & {r['per_seed']['17']:.3f} & {r['per_seed']['29']:.3f} & "
            f"{r['per_profile']['protect']:.3f} & {r['per_profile']['close']:.3f} & "
            f"{r['validity_rate_difference']:.3f} "
            f"{interval(r['validity_rate_difference_confidence_interval'])} \\\\"
        )
    (destination / "policy_rows.tex").write_text("\n".join(rows) + "\n")
    (destination / "policy_detail_rows.tex").write_text("\n".join(detail) + "\n")
    audit_labels = {
        "primary_order": "Primary judge, order reversal",
        "cross_judge_original": "Across judges, original order",
        "audit_judge_order": "Audit judge, order reversal",
        "cross_judge_reversed": "Across judges, reversed order",
    }
    rows = []
    markdown.extend(
        [
            "",
            "Win scores give ties half credit. Complete comparisons receive 95% intervals "
            "from 10,000 transaction-level bootstrap resamples. For an incomplete grid, "
            "the bounds assign every missing result a loss or a win. Those bounds do not "
            "measure sampling uncertainty. No complete-grid estimate is reported in that case.",
            "",
            "Invalidity counts refer to the completed pairwise judgments. An output can be "
            "assessed more than once. These counts are separate from unique-output rates.",
            "",
            f"In the primary comparison, {results['primary']['both_invalid']} of "
            f"{results['primary']['ties']} ties have both clauses judged invalid. The remaining "
            "ties have both clauses judged valid.",
            "",
            "## Judge sensitivity",
            "",
            "| Audit | Same winner / paired results | Opposite strict winners | "
            "Tie versus strict | Missing pairs |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for key, label in audit_labels.items():
        r = report["audit"][key]
        rows.append(
            f"{label} & {r['same_winner_including_ties']}/{r['completed_pairs']} & "
            f"{r['opposite_strict_winners']} & {r['tie_vs_strict']} & "
            f"{r['missing_pairs']} \\\\"
        )
        markdown.append(
            f"| {label} | {r['same_winner_including_ties']}/{r['completed_pairs']} | "
            f"{r['opposite_strict_winners']} | {r['tie_vs_strict']} | {r['missing_pairs']} |"
        )
    markdown.extend(
        [
            "",
            "The judge audit covers eight selected transactions. Agreement describes evaluator "
            "consistency and does not establish professional correctness.",
            "",
            f"Numerical source SHA256: `{sha256(report_path)}`.",
        ]
    )
    (destination / "policy_results.md").write_text("\n".join(markdown) + "\n")
    (destination / "judge_audit_rows.tex").write_text("\n".join(rows) + "\n")
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for index, key in enumerate(LABELS):
        r = results[key]
        if r["status"] != "complete":
            ax.plot(
                r["missing_outcome_bounds"],
                [index, index],
                "--",
                marker="|",
                markersize=8,
                color="#737d87",
            )
            continue
        lo, hi = r["confidence_interval"]
        mean = r["win_rate"]
        ax.errorbar(
            mean,
            index,
            xerr=[[mean - lo], [hi - mean]],
            fmt="o",
            capsize=4,
            color="#385d8a" if key == "primary" else "#737d87",
        )
    ax.axvline(0.5, color="#b85c41", linestyle="--", linewidth=1)
    ax.set(yticks=range(4), yticklabels=LABELS.values(), xlim=(0, 1))
    ax.invert_yaxis()
    ax.set_xlabel("Win score with half credit for ties")
    title = "Transaction-bootstrap intervals (95%)\nDashed ranges show missing-outcome bounds"
    if all(r["status"] != "complete" for r in results.values()):
        title = "Missing-outcome bounds\nRanges assign missing judgments a loss or a win"
    if report.get("analysis_variant") == "posthoc_extra_attempt":
        title = "Post hoc retry sensitivity\n" + title
    elif report.get("analysis_variant") == "posthoc_format_recovery":
        title = "Post hoc format-recovery sensitivity\n" + title
    ax.set_title(title, fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(destination / "policy_comparisons.pdf", metadata={"CreationDate": None})
    plt.close(fig)
    write_json(
        destination / "policy_sources.json",
        {
            "report_sha256": sha256(report_path),
            "code_sha256": sha256(Path(__file__)),
            "provenance": report["provenance"],
            "confirmatory": False,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    build(args.report, args.destination)
