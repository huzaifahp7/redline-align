"""Generation prompts (policy prompt, base variant, both profiles) for screened set C contexts."""

import sys
from pathlib import Path

from redline_align.artifacts import read_jsonl, write_jsonl
from redline_align.schemas import Scenario
from redline_align.v2.config import load_v2_study
from redline_align.v2.dataset import _policy_prompt

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / sys.argv[1]
study = load_v2_study(ROOT / "configs/v2/study.yaml")
scen = read_jsonl(out / "scenarios__setC.jsonl", Scenario)
rows = [
    {
        "id": f"{s.id}__{p}",
        "kind": "plain",
        "scenario_id": s.id,
        "profile": p,
        "max_new_tokens": 768,
        "messages": _policy_prompt(
            s, ROOT / "prompts" / "v2", study.profile_description(p, "base")
        ),
    }
    for s in sorted(scen, key=lambda s: s.id)
    for p in ("protect", "close")
]
write_jsonl(out / "prompts__setC.jsonl", rows)
print(len(scen), len(rows))
