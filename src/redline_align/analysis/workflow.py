"""Draw the completed study using the original overview's palette and layout."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

# These colors are sampled from the author's original overview.
COLORS = {
    "context": "#f4f4f4",
    "candidate": "#edd2d0",
    "rubric": "#f9f0cc",
    "pairs": "#dee6f5",
    "training": "#d7e5d4",
    "evaluation": "#d6d1e6",
    "red": "#da9085",
    "yellow": "#efc983",
    "blue": "#7186b2",
    "green": "#9ccdc0",
    "protect": "#406cb0",
    "close": "#d38038",
    "ink": "#111111",
}


def draw(destination: Path, primary: dict, external_clauses: int):
    """Render a vector diagram with the completed sample sizes and controls."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans Mono",
            "font.weight": "bold",
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "svg.hashsalt": "redline-align",
        }
    )
    fig, ax = plt.subplots(figsize=(16.34, 8.96))
    ax.set(xlim=(0, 1634), ylim=(896, 0))
    ax.axis("off")

    def box(x, y, width, height, color, radius=22, edge="none", lw=2.5):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                width,
                height,
                boxstyle=f"round,pad=0,rounding_size={radius}",
                facecolor=color,
                edgecolor=edge,
                linewidth=lw,
            )
        )

    def label(x, y, value, size=19, align="center", color=COLORS["ink"]):
        ax.text(
            x, y, value, fontsize=size * 0.72, ha=align, va="center", color=color, linespacing=1.4
        )

    def arrow(start, end, color=COLORS["ink"]):
        ax.add_patch(
            FancyArrowPatch(
                start, end, arrowstyle="-|>", mutation_scale=23, linewidth=3, color=color
            )
        )

    def sheet(x, y, scale=1):
        points = [
            (x, y),
            (x + 47 * scale, y),
            (x + 63 * scale, y + 16 * scale),
            (x + 63 * scale, y + 85 * scale),
            (x, y + 85 * scale),
        ]
        ax.add_patch(Polygon(points, facecolor="white", edgecolor=COLORS["ink"], lw=2))
        for i, color in enumerate(("#555555", "#555555", "#d93f3f", "#27885c", "#555555")):
            ax.plot(
                [x + 9 * scale, x + 54 * scale], [y + (28 + i * 10) * scale] * 2, color=color, lw=2
            )

    box(65, 35, 1504, 174, COLORS["context"], 30, "#bdbdbd", 2)
    sheet(92, 66, 1.12)
    label(190, 78, "Contexts x", 25, "left")
    label(
        190,
        140,
        "200 fictional briefs\nliability, termination,\nconfidentiality, payment",
        18,
        "left",
    )
    label(660, 78, "Profiles z", 25, "left")
    for y, color, text in (
        (114, "protect", "Protect: downside protection"),
        (148, "close", "Close: commercial closure"),
    ):
        ax.add_patch(Rectangle((660, y - 9), 18, 18, facecolor=COLORS[color], edgecolor="black"))
        label(690, y, text, 18, "left")
    label(660, 184, "shared hard constraints", 18, "left")
    ax.plot([570, 570], [75, 173], color="#111111", lw=4)
    ax.plot([540, 600], [173, 173], color="#111111", lw=4)
    ax.plot([529, 611], [88, 88], color="#111111", lw=3)
    for x, color in ((529, "protect"), (611, "close")):
        ax.plot([x, x - 22, x + 22, x], [88, 132, 132, 88], color="#111111", lw=1.6)
        ax.add_patch(
            Polygon(
                [(x - 22, 132), (x + 22, 132), (x + 12, 143), (x - 12, 143)],
                facecolor=COLORS[color],
                edgecolor="black",
                lw=1.6,
            )
        )
    label(1325, 77, "Split by transaction", 22)
    for x, w, n, c in (
        (1110, 260, "140", "white"),
        (1370, 80, "30", "#cccccc"),
        (1450, 80, "30", "#555555"),
    ):
        ax.add_patch(Rectangle((x, 104), w, 42, facecolor=c, edgecolor="#111111", lw=2))
        label(x + w / 2, 125, n, 19, color="white" if n == "30" and x == 1450 else "#111111")
    label(1240, 176, "train", 19)
    label(1410, 176, "val", 19)
    label(1490, 176, "test", 19)

    starts = (65, 385, 805, 1195)
    widths = (290, 390, 360, 374)
    for x, w, key in zip(starts, widths, ("candidate", "rubric", "pairs", "training"), strict=True):
        box(x, 270, w, 384, COLORS[key], 32)
    arrow((210, 210), (210, 268))
    arrow((570, 210), (570, 268))
    for x1, x2 in ((355, 385), (775, 805), (1165, 1195)):
        arrow((x1, 460), (x2, 460))
    label(210, 311, "Stage I:\nCandidates", 24)
    for y, model in ((357, "Qwen3.5\n397B-A17B"), (460, "DeepSeek\nV4.1 Flash 1017")):
        box(85, y, 250, 88, COLORS["red"], 8, "#111111")
        label(99, y + 42, model, 18, "left")
        sheet(292, y + 20, 0.45)
    label(210, 604, "4 profile-blind\nrevisions per x", 21)

    label(580, 311, "Stage II:\nRubric Scoring", 24)
    box(407, 357, 346, 40, COLORS["yellow"], 8, "#111111")
    label(580, 377, "GPT-6.1 Sol judge", 21)
    label(580, 420, "shared grades, profile weights", 17)
    dimensions = ("protection", "commercial", "negotiation", "acceptability", "closing")
    for i, (dimension, wp, wc) in enumerate(
        zip(dimensions, (0.4, 0.25, 0.15, 0.1, 0.1), (0.1, 0.25, 0.15, 0.15, 0.35), strict=True)
    ):
        y = 449 + i * 31
        label(569, y + 5, dimension, 17, "right")
        ax.add_patch(
            Rectangle(
                (580, y - 5), wp * 350, 10, facecolor=COLORS["protect"], edgecolor="black", lw=1
            )
        )
        ax.add_patch(
            Rectangle(
                (580, y + 5), wc * 350, 10, facecolor=COLORS["close"], edgecolor="black", lw=1
            )
        )
    label(580, 623, "weighted utility in [0,1]", 18)

    label(985, 311, "Stage III:\nPreference Pairs", 24)
    box(828, 357, 314, 150, COLORS["blue"], 8, "#111111")
    label(985, 383, "Opposing preferences", 20, color="white")
    label(985, 420, "43 pairs before filtering", 17, color="white")
    arrow((985, 436), (985, 467), "white")
    label(985, 488, "0 jointly retained", 19, color="white")
    label(985, 539, "Coverage gate failed", 20)
    label(985, 575, "Fallback margin: 0.20", 19)
    label(985, 620, "67 pairs / 38 contexts", 19)

    label(1382, 311, "Stage IV:\nMatched DPO", 24)
    box(1218, 357, 328, 40, COLORS["green"], 8, "#111111")
    label(1382, 377, "Qwen3-4B-Instruct-2507", 18)
    for y, text in (
        (411, "Pooled: unspecified"),
        (454, "Conditional: true profile"),
        (497, "Shuffled: permuted profile"),
    ):
        box(1218, y, 328, 35, "white", 8, "#111111")
        label(1382, y + 17.5, text, 17)
    label(1382, 567, "same pairs and update budget", 17)
    label(1382, 602, "QLoRA adapters", 20)
    label(1382, 633, "6 runs: 3 arms x 2 seeds", 18)

    arrow((1382, 655), (1382, 700))
    ax.plot([1535, 1535, 1594, 1594, 1550], [209, 239, 239, 785, 785], color="#555555", lw=3)
    arrow((1570, 785), (1547, 785), "#555555")
    label(1460, 241, "test inputs", 17)
    box(65, 697, 1504, 166, COLORS["evaluation"], 32)
    label(182, 775, "Held-out\nEvaluation", 25)
    box(295, 711, 275, 138, "white", 12, "#111111")
    label(432, 735, "Paired win score", 20)
    ax.plot([325, 540], [794, 794], color="#111111", lw=2)

    def map_x(value):
        return 325 + (value - 0.40) / 0.20 * 215

    ax.plot([map_x(0.5)] * 2, [757, 807], color="#111111", lw=2, ls=":")
    low, high = primary["confidence_interval"]
    mean = primary["win_rate"]
    ax.plot([map_x(low), map_x(high)], [778, 778], color="#111111", lw=2)
    ax.plot(
        map_x(mean),
        778,
        "o",
        color="#111111",
        markerfacecolor="white",
        markersize=9,
        markeredgewidth=2,
    )
    label(432, 828, f"{mean:.2%} [{100 * low:.2f},{100 * high:.2f}]*", 16)
    box(600, 711, 509, 138, "white", 12, "#111111")
    label(854, 735, "Profile-specific judging", 21)
    label(617, 773, "Claude Opus 5.5: primary judge", 18, "left")
    label(617, 803, "Gemini 4 Argon: 8/30 audit", 18, "left")
    label(617, 831, f"RedlineBench: {external_clauses} clauses, 3 deals", 17, "left")
    box(1139, 711, 407, 138, "white", 12, "#111111")
    label(1342, 742, "60 paired inputs", 22)
    label(1342, 781, "30 contexts x 2 profiles", 19)
    label(1342, 817, "7 policies / 420 outputs", 19)
    arrow((1139, 779), (1110, 779))
    arrow((600, 779), (571, 779))
    label(817, 882, "*Post hoc primary recovery. Interval: 95% transaction bootstrap CI.", 12)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(destination.with_suffix(".svg"), metadata={"Date": None})
    fig.savefig(destination.with_suffix(".png"), dpi=120)
    plt.close(fig)
