"""Recompute manuscript metrics and figures from released observations, with no API calls."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from redline_align.analysis.geometry import grade_geometry, single_grade_sensitive
from redline_align.analysis.precision import simulate_precision
from redline_align.artifacts import read_jsonl, write_json
from redline_align.config import Study, load_study
from redline_align.data.preferences import build_pairs
from redline_align.pilot_report import pilot_report
from redline_align.schemas import Assessment, Candidate, Scenario


def load_run(path: Path) -> tuple[dict, list, list, list, list, Study]:
    """Verify a release, then reconstruct its scores using its own declared weights."""
    provenance = json.loads((path / "provenance.json").read_text())
    for name, expected in provenance["files_sha256"].items():
        if hashlib.sha256((path / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Released observation changed: {path / name}")
    study = Study.model_validate(provenance["study"])
    scenarios = read_jsonl(path / "scenarios.jsonl", Scenario)
    candidates = read_jsonl(path / "candidates.jsonl", Candidate)
    assessments = read_jsonl(path / "assessments.jsonl", Assessment)
    first = [a for a in assessments if a.id.endswith("-pass-1")]
    repeat = [a for a in assessments if a.id.endswith("-pass-2")]
    recomputed = pilot_report(scenarios, candidates, first, repeat, study)
    saved = json.loads((path / "report.json").read_text())
    for key in (
        "first_pass_valid",
        "first_pass_assessments",
        "validity_repeat_agreement",
        "cross_profile_before_margin",
        "margin_diagnostics",
        "dimension_repeat_agreement",
        "feature_geometry",
    ):
        if key in saved and recomputed[key] != saved[key]:
            raise ValueError(f"Recomputed metric differs from saved result: {path.name}/{key}")
    # Older immutable reports predate the extra geometry diagnostics. Derive those
    # from their original observations; never rewrite the historical report.
    return {**saved, **recomputed}, scenarios, candidates, first, repeat, study


def main() -> None:
    """Build all table inputs, static scientific figures, and their source manifest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--runs", nargs="+", default=["pilot-v2", "pilot-v3", "pilot-v4"])
    args = parser.parse_args()
    root = args.root.resolve()
    output = root / "paper/generated"
    figures = root / "paper/images"
    output.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "savefig.bbox": "tight",
        }
    )
    colors = ["#385d8a", "#bd5a3c", "#2e8075"]
    results, source_hashes, observed_gaps = [], {}, []
    for name in args.runs:
        path = root / "data/release" / name
        saved, scenarios, candidates, first, repeat, study = load_run(path)
        assessments = {a.candidate_id: a for a in first}
        sensitivities = []
        for margin in study.preferences.margin_options:
            pairs, _ = build_pairs(scenarios, candidates, first, study, margin)
            fragile = sum(
                single_grade_sensitive(
                    assessments[p.chosen_id].scores,
                    assessments[p.rejected_id].scores,
                    study.profiles[p.profile].weights,
                )
                for p in pairs
            )
            sensitivities.append(
                {
                    "margin": margin,
                    "retained_pairs": len(pairs),
                    "single_grade_sensitive_pairs": fragile,
                }
            )
        result = {
            "run": name,
            "scenarios": len(scenarios),
            "audits_accepted": saved["scenario_audits"]["accepted"],
            "candidates": len(candidates),
            "first_assessments": len(first),
            "repeat_assessments": len(repeat),
            "first_valid": saved["first_pass_valid"],
            "repeat_valid": sum(a.valid for a in repeat),
            "validity_repeat_agreement": saved["validity_repeat_agreement"],
            "dimension_repeat_agreement": saved["dimension_repeat_agreement"],
            "margin_diagnostics": saved["margin_diagnostics"],
            "cross_profile_before_margin": saved["cross_profile_before_margin"],
            "feature_geometry": saved["feature_geometry"],
            "single_grade_sensitivity": sensitivities,
            "execution_status": saved["execution_status"],
            "request_statuses": saved["request_statuses"],
            "budget": saved["budget"],
        }
        results.append(result)
        observed_gaps.append(
            np.array(
                [
                    [float(pair["utility_gap_a_minus_b"][p]) for p in ("protect", "close")]
                    for pair in saved["valid_pair_features"]
                ]
            ).reshape(-1, 2)
        )
        for source in path.glob("*.json*"):
            source_hashes[str(source.relative_to(root))] = hashlib.sha256(
                source.read_bytes()
            ).hexdigest()

    shared_study = load_study(root / "configs/study.yaml")
    geometry, gaps = grade_geometry(shared_study)
    write_json(output / "pilot_metrics.json", results)
    write_json(output / "grade_geometry.json", geometry)
    precision = [
        simulate_precision(contexts=n, mean_score=mu, seed=20261205 + n + int(mu * 1000))
        for n in (30, 60, 120)
        for mu in (0.5, 0.6, 0.7)
    ]
    write_json(output / "precision.json", precision)

    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.25))
    labels = [r["run"].replace("pilot-", "") for r in results]
    for ax, field, denominator, title in (
        (axes[0], "audits_accepted", "scenarios", "Scenario audit acceptance"),
        (axes[1], "first_valid", "first_assessments", "First-pass candidate validity"),
    ):
        values = [r[field] / r[denominator] if r[denominator] else 0 for r in results]
        ax.bar(labels, values, color=colors[: len(results)], width=0.6)
        for i, r in enumerate(results):
            ax.text(i, values[i] + 0.035, f"{r[field]}/{r[denominator]}", ha="center", fontsize=8)
        ax.set_ylim(0, 1.18)
        ax.set_yticks([0, 0.5, 1])
        ax.set_title(title, fontsize=9)
    agreements = [r["margin_diagnostics"][0]["repeat_direction_agreement"] for r in results]
    axes[2].bar(labels, [x or 0 for x in agreements], color=colors[: len(results)], width=0.6)
    for i, r in enumerate(results):
        count = r["margin_diagnostics"][0]["retained_profile_pairs"]
        numerator = round((agreements[i] or 0) * count)
        axes[2].text(
            i, (agreements[i] or 0) + 0.035, f"{numerator}/{count}", ha="center", fontsize=8
        )
    axes[2].axhline(0.85, color="#777777", linestyle="--", linewidth=0.8)
    axes[2].set_ylim(0, 1.18)
    axes[2].set_yticks([0, 0.5, 1])
    axes[2].set_title("Repeat direction at margin 0.05", fontsize=9)
    fig.tight_layout(pad=0.6)
    fig.savefig(figures / "pipeline_diagnostics.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.7))
    points, counts = np.unique(gaps, axis=0, return_counts=True)
    axes[0].scatter(
        points[:, 0],
        points[:, 1],
        s=2 + np.log1p(counts),
        alpha=0.25,
        color="#58708a",
        rasterized=True,
    )
    axes[0].set_title("All hypothetical ordinal grade pairs", fontsize=9)
    for i, (name, observed) in enumerate(zip(labels, observed_gaps, strict=True)):
        axes[1].scatter(
            observed[:, 0],
            observed[:, 1],
            s=24,
            alpha=0.75,
            label=f"{name} (n={len(observed)})",
            color=colors[i],
            marker=["o", "s", "^"][i],
        )
    axes[1].set_title("Observed first-pass valid pairs", fontsize=9)
    for ax in axes:
        ax.axhline(0, color="black", linewidth=0.5)
        ax.axvline(0, color="black", linewidth=0.5)
        for threshold in (-0.05, 0.05):
            ax.axhline(threshold, color="#777777", linewidth=0.5, linestyle="--")
            ax.axvline(threshold, color="#777777", linewidth=0.5, linestyle="--")
        ax.set_xlabel("Utility(A) − Utility(B), Protect")
        ax.set_ylabel("Utility(A) − Utility(B), Close")
        ax.set_xlim(-1.05, 1.05)
        ax.set_ylim(-1.05, 1.05)
    axes[1].legend(fontsize=7, loc="upper left", frameon=False)
    fig.tight_layout(pad=0.8)
    fig.savefig(figures / "utility_geometry.pdf")
    plt.close(fig)

    dimensions = list(results[0]["dimension_repeat_agreement"])
    fig, ax = plt.subplots(figsize=(7.0, 2.35))
    positions = np.arange(len(dimensions))
    width = 0.24
    for i, r in enumerate(results):
        ax.bar(
            positions + (i - 1) * width,
            [r["dimension_repeat_agreement"][d] for d in dimensions],
            width,
            label=labels[i],
            color=colors[i],
        )
    ax.set_xticks(positions, [d.replace("_", "\n") for d in dimensions], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Exact repeat-grade agreement")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.18), frameon=False, fontsize=8)
    fig.tight_layout(pad=0.6)
    fig.savefig(figures / "dimension_agreement.pdf")
    plt.close(fig)

    # TeX tables are generated from exact numeric denominators, never manually retyped.
    rows = []
    for r in results:
        name = r["run"].replace("pilot-", "")
        rows.append(
            (
                f"{name} & {r['audits_accepted']}/{r['scenarios']} & {r['candidates']}/48 & "
                f"{r['first_valid']}/{r['first_assessments']} & "
                f"{r['validity_repeat_agreement']:.1%}"
            ).replace("%", r"\%")
            + r" \\"
        )
    (output / "pipeline_rows.tex").write_text("\n".join(rows) + "\n")
    rows = []
    for r in results:
        for m in r["margin_diagnostics"]:
            n = m["retained_profile_pairs"]
            agreement = m["repeat_direction_agreement"]
            matched = str(round(agreement * n)) + f"/{n}" if agreement is not None else "--"
            eligible = m["jointly_eligible_unordered_pairs_before_cap"]
            reversal = (
                str(m["cross_profile_reversals_before_cap"]) + f"/{eligible}" if eligible else "--"
            )
            rows.append(
                f"{r['run'].replace('pilot-', '')} & {m['margin']:.2f} & {n} & "
                f"{m['contexts_with_pairs']} & {matched} & {reversal}" + r" \\"
            )
    (output / "margin_rows.tex").write_text("\n".join(rows) + "\n")
    for source in [
        root / "configs/study.yaml",
        root / "docs/annotation_review_02.json",
        root / "docs/annotation_review_03.json",
        Path(__file__),
        root / "src/redline_align/analysis/geometry.py",
        root / "src/redline_align/analysis/precision.py",
        root / "src/redline_align/pilot_report.py",
    ]:
        source_hashes[str(source.relative_to(root))] = hashlib.sha256(
            source.read_bytes()
        ).hexdigest()
    write_json(output / "sources.json", {"source_sha256": source_hashes, "api_calls": 0})
    print(
        json.dumps(
            {"runs": args.runs, "output": str(output), "figures": str(figures), "api_calls": 0}
        )
    )


if __name__ == "__main__":
    main()
