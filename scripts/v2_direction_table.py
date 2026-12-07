"""Direction scores with intervals and paired comparisons against base (offline).

.venv/bin/python scripts/v2_direction_table.py runs/v2/results/validation_e1.json [more.json]
"""

import json
import random
import sys


def boot(values, reps=10000, seed=7):
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps)]


def main() -> None:
    policies = {}
    for path in sys.argv[1:]:
        policies.update(json.load(open(path))["policies"])
    base = policies["base"]["per_context"]
    print("policy | n | score | 95% CI | identical | splits(flip/tie) | vs base [95% paired CI]")
    for name, p in policies.items():
        per = p["per_context"]
        ids = sorted(s for s in per if per[s] is not None and base.get(s) is not None)
        vals = [per[s] for s in ids]
        lo, hi = boot(vals)
        diffs = [per[s] - base[s] for s in ids]
        dlo, dhi = boot(diffs)
        split = p["split_rate"]
        print(
            f"{name.split('__')[-1]} | {len(vals)} | {sum(vals) / len(vals):.3f} | "
            f"[{lo:.3f}, {hi:.3f}] | {p['n_identical']} | {split['n_split_flip']}/"
            f"{split['n_split_tie']} | {sum(diffs) / len(diffs):+.3f} [{dlo:+.3f}, {dhi:+.3f}]"
        )


if __name__ == "__main__":
    main()
