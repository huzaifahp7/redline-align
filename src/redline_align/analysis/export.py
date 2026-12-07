"""Export study figures and numerical tables from preserved analysis results."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from redline_align.analysis.workflow import draw
from redline_align.artifacts import write_json
from redline_align.training.bundle import sha256

LABELS = {
    "primary": "Conditional vs. pooled",
    "shuffled_control": "Conditional vs. shuffled",
    "conditional_vs_base": "Conditional vs. base",
    "pooled_vs_base": "Pooled vs. base",
}


def table(path, columns, rows):
    """Write explicit column names and unrounded numerical observations."""
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)


def export(root: Path, output: Path):
    """Regenerate tables and both figures without model calls."""
    source = root / "data/study/results.json"
    study = json.loads(source.read_text())
    strict = study["strict_evaluation"]["comparisons"]
    completed = study["completed_evaluation"]["comparisons"]
    if study["provenance"]["confirmatory"] or completed["primary"]["status"] != "complete":
        raise ValueError("Expected the completed exploratory primary analysis")
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for key, label in LABELS.items():
        row = strict[key]
        rows.append(
            [
                label,
                row["wins"],
                row["ties"],
                row["losses"],
                row["missing_comparisons"],
                None,
                *row["missing_outcome_bounds"],
                "missing-outcome bounds",
            ]
        )
    row = completed["primary"]
    rows.append(
        [
            "Primary, recovered",
            row["wins"],
            row["ties"],
            row["losses"],
            0,
            row["win_rate"],
            *row["confidence_interval"],
            "95% bootstrap interval",
        ]
    )
    table(
        output / "policy_comparisons.csv",
        [
            "comparison",
            "wins",
            "ties",
            "losses",
            "missing",
            "win_score",
            "lower",
            "upper",
            "interval",
        ],
        rows,
    )
    table(
        output / "followup_comparisons.csv",
        ["comparison", "wins", "ties", "losses", "win_score", "lower", "upper"],
        [
            [
                LABELS[key],
                row["wins"],
                row["ties"],
                row["losses"],
                row["win_rate"],
                *row["confidence_interval"],
            ]
            for key, row in study["followup"]["completed"]["comparisons"].items()
        ],
    )
    table(
        output / "calibration.csv",
        ["margin", "agree", "compared", "distinct_pairs", "contexts", "qualifies"],
        [
            [
                row["margin"],
                counts["agree"],
                counts["total"],
                row["distinct_pairs"],
                row["contexts"],
                row["qualifies"],
            ]
            for row, counts in zip(
                study["calibration"]["thresholds"],
                study["calibration"]["repeat_direction_counts"],
                strict=True,
            )
        ],
    )
    menu = study["pretraining"]["pre_margin_directions_by_split"]["train"]
    filtered = study["pretraining"]["supervision_by_split"]["train"]
    final = study["signal"]["training"]["conditional-seed-17"]
    followup = study["followup"]["signal"]["training"]["conditional-seed-17"]
    table(
        output / "training_signal.csv",
        ["stage", "distinct_pairs", "both_profiles", "opposing"],
        [
            [
                "Valid menu, before margin",
                menu["valid_distinct_unordered_pairs"],
                menu["strict_under_both_profiles"],
                menu["opposite_winners"],
            ],
            [
                "Margin 0.20 and pair cap",
                filtered["distinct_unordered_pairs"],
                filtered["unordered_pairs_retained_under_both_profiles"],
                filtered["opposite_winners_under_both_profiles"],
            ],
            [
                "After author exclusions",
                final["rows"] - final["pairs_under_both_profiles"],
                final["pairs_under_both_profiles"],
                final["pairs_with_opposing_winners"],
            ],
            [
                "Margin 0.05 follow-up",
                followup["rows"] - followup["pairs_under_both_profiles"],
                followup["pairs_under_both_profiles"],
                followup["pairs_with_opposing_winners"],
            ],
        ],
    )
    table(
        output / "judge_audit.csv",
        ["comparison", "same_winner", "complete_pairs", "opposite_strict", "tie_vs_strict"],
        [
            [
                name,
                row["same_winner_including_ties"],
                row["completed_pairs"],
                row["opposite_strict_winners"],
                row["tie_vs_strict"],
            ]
            for name, row in study["completed_evaluation"]["audit"].items()
            if name
            in {
                "primary_order",
                "cross_judge_original",
                "audit_judge_order",
                "cross_judge_reversed",
            }
        ],
    )
    table(
        output / "human_validity.csv",
        ["reviewer", "valid", "invalid", "uncertain"],
        [
            [name, counts["V"], counts["I"], counts["U"]]
            for name, counts in study["human_test_review"]["reviewer_counts"].items()
        ],
    )
    inputs = {str(source.relative_to(root)): sha256(source)}
    heldout_path = root / "data/study/heldout_extension.json"
    heldout = None
    if heldout_path.exists():
        heldout = json.loads(heldout_path.read_text())
        result = heldout["primary"]
        if result["status"] != "complete":
            raise ValueError("The fresh held-out primary comparison must be complete")
        inputs[str(heldout_path.relative_to(root))] = sha256(heldout_path)
        table(
            output / "heldout_comparison.csv",
            ["contexts", "wins", "ties", "losses", "win_score", "lower", "upper"],
            [
                [
                    result["n_transactions"],
                    result["wins"],
                    result["ties"],
                    result["losses"],
                    result["win_rate"],
                    *result["confidence_interval"],
                ]
            ],
        )
    external = [("original", study["external"])]
    extension = root / "data/study/external_expansion.json"
    clauses = 3
    if extension.exists():
        report = json.loads(extension.read_text())
        external.append(("extension", report))
        clauses += report["clause_cases"]
        inputs[str(extension.relative_to(root))] = sha256(extension)
    table(
        output / "external_comparisons.csv",
        ["scope", "judge", "conditional_wins", "ties", "pooled_wins", "missing"],
        [
            [
                scope,
                role,
                counts.get("conditional", 0),
                counts.get("tie", 0),
                counts.get("pooled", 0),
                counts.get("missing", 0),
            ]
            for scope, report in external
            for role, counts in report["judge_outcomes"].items()
        ],
    )
    plt.rcParams.update(
        {
            "font.size": 8,
            "font.family": "DejaVu Sans",
            "font.weight": "normal",
            "svg.hashsalt": "redline-align",
        }
    )
    followup_comparisons = study["followup"]["completed"]["comparisons"]
    rows = [completed["primary"], *(followup_comparisons[key] for key in LABELS)]
    labels = ["67: Conditional / pooled"] + [
        "229: " + label.replace(" vs. ", " / ") for label in LABELS.values()
    ]
    colors = ["#2e6dab", *["#e48625"] * 4]
    markers = ["o", *["s"] * 4]
    if heldout:
        rows.insert(0, heldout["primary"])
        labels.insert(0, "229: Conditional / base†")
        colors.insert(0, "#24836c")
        markers.insert(0, "D")
    fig, axes = plt.subplots(
        1, 2, figsize=(7, 2.9 if heldout else 2.65), gridspec_kw={"width_ratios": [1.7, 1]}
    )
    ax = axes[0]
    for index, row in enumerate(rows):
        mean = row["win_rate"] * 100
        lo, hi = [value * 100 for value in row["confidence_interval"]]
        ax.errorbar(
            mean,
            index,
            xerr=[[mean - lo], [hi - mean]],
            fmt=markers[index],
            markersize=4,
            capsize=3,
            color=colors[index],
        )
    ax.axvline(50, linestyle=":", color="#666666", linewidth=1)
    ax.set(
        yticks=range(len(rows)),
        yticklabels=labels,
        xlim=(
            min(42, min(r["confidence_interval"][0] * 100 for r in rows) - 1),
            max(61, max(r["confidence_interval"][1] * 100 for r in rows) + 1),
        ),
        xlabel="Win score (%) with 95% interval",
        title="(a) Policy comparisons",
    )
    ax.invert_yaxis()
    ax = axes[1]
    same = [
        result["output_overlap"]["primary"]["identical_clause"]
        for result in (study["signal"], study["followup"]["signal"])
    ]
    bars = ax.barh([0, 1], same, height=0.48, color=["#2e6dab", "#e48625"])
    ax.bar_label(bars, labels=[f"{n} / 120" for n in same], padding=3, fontsize=8)
    ax.set(
        yticks=[0, 1],
        yticklabels=["67 pairs", "229 pairs"],
        xlim=(0, 124),
        xlabel="Identical clauses",
        title="(b) Conditional / pooled overlap",
    )
    ax.invert_yaxis()
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(w_pad=1.7)
    fig.savefig(output / "study_results.svg", metadata={"Date": None}, bbox_inches="tight")
    fig.savefig(output / "study_results.png", dpi=180, bbox_inches="tight")
    fig.savefig(output / "study_results.pdf", metadata={"CreationDate": None}, bbox_inches="tight")
    plt.close(fig)
    draw(output / "workflow", completed["primary"], clauses)
    write_json(output / "sources.json", {"inputs_sha256": inputs})
    return {"output": str(output), "model_calls": 0, "tables": 7 + bool(heldout), "figures": 2}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("runs/analysis-exports"))
    args = parser.parse_args()
    print(json.dumps(export(args.root.resolve(), args.output.resolve()), indent=2))
