"""Training-loss curves per stage from saved trainer_state.json files (no retraining).

    .venv-train/bin/python scripts/v2_plot_losses.py

Writes docs/v2/figures/stage{N}_loss.png (DPO-type runs) and stage{N}_loss_sft.png (SFT runs),
docs/v2/figures/loss_curves.csv (stage, run, step, train_loss) and run_summary.csv.
"""

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs/v2/figures"
STAGES = {
    0: ["runs/v2-stage0/results"],
    2: ["runs/v2/results"],
    3: ["runs/v2-stage3/results"],
    4: ["runs/v2-stage4/results"],
    5: ["runs/v2-stage5/results"],
    6: ["runs/v2-stage6/results", "runs/v2-stage6b/results", "runs/v2-stage6c/results"],
    7: ["runs/v2-stage7/results", "runs/v2-stage7b/results"],
}


def label(run: str) -> str:
    parts = run.split("__")
    tail = [
        p for p in parts if p.startswith(("lr", "beta", "s3_", "s4_", "s5_", "s6_", "s7_", "s7b_"))
    ]
    return " ".join(tail) if tail else run


def rolling(values, window=5):
    out = []
    for i in range(len(values)):
        chunk = values[max(0, i - window + 1) : i + 1]
        out.append(sum(chunk) / len(chunk))
    return out


def direction_scores() -> dict:
    path = ROOT / "runs/v2/results/validation_e1.json"
    scores = {}
    for p in (path, ROOT / "runs/v2/stage2_snapshot/validation_e1.json"):
        if p.exists():
            for k, v in json.loads(p.read_text())["policies"].items():
                scores.setdefault(k, v.get("e1"))
    return scores


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    scores = direction_scores()
    curves, summary, missing = [], [], []
    for stage, dirs in STAGES.items():
        runs = []
        for d in dirs:
            base = ROOT / d
            if not base.exists():
                continue
            for run_dir in sorted(p for p in base.iterdir() if p.is_dir()):
                if (
                    not (run_dir / "result.json").exists()
                    and not (run_dir / "trainer_state.json").exists()
                ):
                    continue
                if stage == 2 and "__s" in run_dir.name.split("beta")[-1]:
                    continue
                state = run_dir / "trainer_state.json"
                if not state.exists():
                    missing.append(f"stage{stage}:{run_dir.name}")
                    continue
                hist = json.loads(state.read_text())["log_history"]
                steps = [h["step"] for h in hist if "loss" in h]
                loss = [h["loss"] for h in hist if "loss" in h]
                result = (
                    json.loads((run_dir / "result.json").read_text())
                    if (run_dir / "result.json").exists()
                    else {}
                )
                settings = result.get("variant_settings", {})
                sft = settings.get("objective") == "sft" or "_sft" in run_dir.name
                runs.append((run_dir.name, steps, loss, result, sft))
                for s, v in zip(steps, loss, strict=True):
                    curves.append([stage, run_dir.name, s, v])
                lr = result.get("learning_rate")
                beta = next(
                    (p[4:] for p in run_dir.name.split("__") if p.startswith("beta")), "0.1"
                )
                summary.append(
                    [
                        stage,
                        run_dir.name,
                        "sft" if sft else settings.get("loss_type", "dpo"),
                        lr,
                        beta,
                        result.get("global_step", steps[-1] if steps else None),
                        result.get("metrics", {}).get("train_loss"),
                        result.get("validation_loss"),
                        scores.get(run_dir.name),
                    ]
                )
        for kind, subset in (
            ("", [r for r in runs if not r[4]]),
            ("_sft", [r for r in runs if r[4]]),
        ):
            if not subset:
                continue
            fig, ax = plt.subplots(figsize=(7.5, 4.2))
            for name, steps, loss, result, _ in subset:
                vl = result.get("validation_loss")
                lab = label(name) + (f" (val {vl:.3f})" if vl is not None else "")
                ax.plot(steps, rolling(loss), lw=1.6, label=lab)
            if not kind:
                ax.axhline(
                    math.log(2), ls="--", c="grey", lw=1, label="ln 2: no preference learned"
                )
            ax.set_xlabel("optimizer step")
            ax.set_ylabel("training loss")
            ax.legend(fontsize=7, frameon=False)
            fig.tight_layout()
            fig.savefig(FIG / f"stage{stage}_loss{kind}.png", dpi=150)
            plt.close(fig)
    with (FIG / "loss_curves.csv").open("w", newline="") as h:
        w = csv.writer(h)
        w.writerow(["stage", "run", "step", "train_loss"])
        w.writerows(curves)
    with (FIG / "run_summary.csv").open("w", newline="") as h:
        w = csv.writer(h)
        w.writerow(
            [
                "stage",
                "run",
                "objective",
                "lr",
                "beta",
                "steps",
                "final_train_loss",
                "validation_loss",
                "validation_direction_score",
            ]
        )
        w.writerows(summary)
    print(
        json.dumps(
            {
                "runs": len(summary),
                "missing_trainer_state": missing,
                "figures": sorted(p.name for p in FIG.glob("stage*_loss*.png")),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
