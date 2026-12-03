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
    for key, label in LABELS.items():
        r = results[key]
        complete = r["status"] == "complete"
        score = f"{r['win_rate']:.3f}" if complete else "--"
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
    for key, label in audit_labels.items():
        r = report["audit"][key]
        rows.append(
            f"{label} & {r['same_winner_including_ties']}/{r['completed_pairs']} & "
            f"{r['opposite_strict_winners']} & {r['tie_vs_strict']} & "
            f"{r['missing_pairs']} \\\\"
        )
    (destination / "judge_audit_rows.tex").write_text("\n".join(rows) + "\n")
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, ax = plt.subplots(figsize=(7, 2.8))
    for index, key in enumerate(LABELS):
        r = results[key]
        if r["status"] != "complete":
            ax.plot(r["missing_outcome_bounds"], [index, index], "--", color="#737d87")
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
    ax.set_title("Points: 95% transaction-bootstrap intervals. Dashes: missing-outcome bounds.")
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
