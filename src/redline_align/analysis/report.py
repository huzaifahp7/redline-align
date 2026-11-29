"""Small, deterministic reports suitable for review and later manuscript reuse."""

import csv
import io
from pathlib import Path

from redline_align.artifacts import atomic_write, write_json


def write_report(summary: dict, output_dir: Path, *, demonstration: bool = False) -> None:
    """Export a table and standalone plot from the same computed summary."""
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "summary.json", {"demonstration": demonstration, **summary})
    columns = [
        "n_transactions",
        "expected_comparisons",
        "completed_comparisons",
        "missing_comparisons",
        "wins",
        "ties",
        "losses",
        "left_invalid",
        "right_invalid",
        "both_invalid",
        "win_rate",
    ]
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=["demonstration", *columns])
    writer.writeheader()
    writer.writerow({"demonstration": demonstration, **{k: summary[k] for k in columns}})
    atomic_write(output_dir / "comparison.csv", table.getvalue())
    if summary["win_rate"] is None:
        return
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    mean = summary["win_rate"]
    low, high = summary["confidence_interval"]
    fig, ax = plt.subplots(figsize=(6, 2.5), layout="constrained")
    ax.errorbar(mean, 0, xerr=[[max(0, mean - low)], [max(0, high - mean)]], fmt="o", capsize=5)
    ax.axvline(0.5, color="gray", linestyle="--", linewidth=1)
    ax.set(xlim=(0, 1), yticks=[], xlabel="Conditional win rate (ties receive half credit)")
    ax.set_title(
        "DEMONSTRATION FIXTURES — not research findings" if demonstration else "Primary comparison"
    )
    ax.text(
        0.02,
        0.04,
        f"{summary['n_transactions']} transactions; 95% cluster bootstrap interval",
        transform=ax.transAxes,
        fontsize=9,
    )
    fig.savefig(output_dir / "comparison.png", dpi=180)
    fig.savefig(output_dir / "comparison.pdf")
    plt.close(fig)
