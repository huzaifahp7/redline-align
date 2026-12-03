"""Build manuscript tables and figures from the saved study results."""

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


def percent_range(values):
    return f"[{100 * values[0]:.2f}, {100 * values[1]:.2f}]"


def build(root):
    source = root / "data/study/results.json"
    study = json.loads(source.read_text())
    strict = study["strict_evaluation"]["comparisons"]
    completed = study["completed_evaluation"]["comparisons"]
    if study["provenance"]["confirmatory"] or completed["primary"]["status"] != "complete":
        raise ValueError("Expected the completed exploratory primary analysis")
    generated, figures = root / "paper/generated", root / "paper/figures"
    generated.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    tables = {}
    rows = []
    for key, label in LABELS.items():
        r = strict[key]
        rows.append(
            f"{label} & {r['wins']}/{r['ties']}/{r['losses']} & "
            f"{r['missing_comparisons']} & -- & "
            f"{percent_range(r['missing_outcome_bounds'])} bounds \\\\"
        )
    r = completed["primary"]
    rows.append(
        f"Primary, recovered & {r['wins']}/{r['ties']}/{r['losses']} & 0 & "
        f"{100 * r['win_rate']:.2f} & {percent_range(r['confidence_interval'])} CI \\\\"
    )
    tables["PolicyRows"] = rows
    tables["CalibrationRows"] = [
        f"{r['margin']:.2f} & {c['agree']}/{c['total']} & "
        f"{r['distinct_pairs']} & {r['contexts']} & No \\\\"
        for r, c in zip(
            study["calibration"]["thresholds"],
            study["calibration"]["repeat_direction_counts"],
            strict=True,
        )
    ]
    menu = study["pretraining"]["pre_margin_directions_by_split"]["train"]
    filtered = study["pretraining"]["supervision_by_split"]["train"]
    final = study["signal"]["training"]["conditional-seed-17"]
    tables["SignalRows"] = [
        f"Valid menu, before margin & {menu['valid_distinct_unordered_pairs']} & "
        f"{menu['strict_under_both_profiles']} & {menu['opposite_winners']} \\\\",
        f"Margin 0.20 and pair cap & {filtered['distinct_unordered_pairs']} & "
        f"{filtered['unordered_pairs_retained_under_both_profiles']} & "
        f"{filtered['opposite_winners_under_both_profiles']} \\\\",
        f"After author exclusions & {final['rows'] - final['pairs_under_both_profiles']} & "
        f"{final['pairs_under_both_profiles']} & {final['pairs_with_opposing_winners']} \\\\",
    ]
    tables["AuditRows"] = [
        f"{label} & {r['same_winner_including_ties']}/{r['completed_pairs']} & "
        f"{r['opposite_strict_winners']} & {r['tie_vs_strict']} \\\\"
        for key, label in {
            "primary_order": "Primary judge, swapped order",
            "cross_judge_original": "Across judges, original order",
            "audit_judge_order": "Audit judge, swapped order",
            "cross_judge_reversed": "Across judges, swapped order",
        }.items()
        for r in [study["completed_evaluation"]["audit"][key]]
    ]
    tables["HumanRows"] = [
        f"{name} & {counts['V']} & {counts['I']} & {counts['U']}" + r" \\"
        for name, counts in study["human_test_review"]["reviewer_counts"].items()
    ]
    (generated / "tables.tex").write_text(
        "\n".join(
            "\\newcommand{\\" + name + "}{%\n" + "\n".join(rows) + "\n}\n"
            for name, rows in tables.items()
        )
    )
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.8), gridspec_kw={"width_ratios": [1.35, 1]})
    ax = axes[0]
    for index, key in enumerate(LABELS):
        r = completed[key]
        if r["status"] == "complete":
            lo, hi = r["confidence_interval"]
            mean = r["win_rate"]
            ax.errorbar(
                mean, index, xerr=[[mean - lo], [hi - mean]], fmt="o", capsize=3, color="#385d8a"
            )
        else:
            # Incomplete comparisons retain their missing-outcome bounds.
            ax.plot(r["missing_outcome_bounds"], [index, index], "|--", color="#737d87")
    ax.axvline(0.5, color="#b85c41", linestyle=":")
    ax.set(
        yticks=range(4),
        yticklabels=["Cond./pooled*", "Cond./shuffled", "Cond./base", "Pooled/base"],
    )
    ax.invert_yaxis()
    ax.set_xlim(0.40, 0.60)
    ax.set_xlabel("Win score, ties receive half credit")
    ax.set_title("(a) Policy comparisons")
    ax.text(
        0,
        -0.37,
        "*Post hoc primary: 95% bootstrap CI\nDashed: missing-outcome bounds",
        transform=ax.transAxes,
        fontsize=7,
    )
    ax = axes[1]
    same = [study["signal"]["output_overlap"][key]["identical_clause"] for key in LABELS]
    bars = ax.barh(range(4), same, color="#2e8075", height=0.6)
    ax.bar_label(bars, labels=[f"{n}/120" for n in same], padding=3, fontsize=8)
    ax.set(yticks=range(4), yticklabels=[], xlim=(0, 125))
    ax.invert_yaxis()
    ax.set_xlabel("Comparisons with identical clause text")
    ax.set_title("(b) Exact clause overlap")
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(figures / "study_results.pdf", metadata={"CreationDate": None}, bbox_inches="tight")
    plt.close(fig)
    write_json(
        generated / "sources.json",
        {"results_sha256": sha256(source), "builder_sha256": sha256(Path(__file__))},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    build(parser.parse_args().root.resolve())
