"""CPU audit: what the DPO and SFT trainers see, versus what generation sends (no GPU, no API).

    .venv-train/bin/python scripts/v2_audit_trainer_view.py --bundle DIR [--bundle DIR ...] \
        --tokenizer PATH --show-bundle DIR

1. Effective trl settings from configs/training.yaml through runtime.dpo_config and
   train.make_sft_trainer's SFTConfig, and token-length distributions of each bundle's rows.
2. One context of --show-bundle: the DPO prompt/chosen/rejected as trl tokenizes them, and the
   SFT input with its completion mask, decoded back to text.
3. Diff of the decoded training prompt against the generation prompt string.
"""

import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, action="append", required=True)
    parser.add_argument("--show-bundle", type=Path, required=True)
    parser.add_argument("--tokenizer", required=True)
    args = parser.parse_args()
    from transformers import AutoTokenizer
    from trl import DPOTrainer
    from trl.data_utils import maybe_apply_chat_template

    from redline_align.config import load_yaml
    from redline_align.training import runtime

    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    settings = load_yaml(ROOT / "configs/training.yaml")
    dpo = runtime.dpo_config(settings, Path("/tmp/x"), 17, cuda=False)
    print(
        "DPO effective:",
        {
            k: getattr(dpo, k)
            for k in (
                "max_prompt_length",
                "max_completion_length",
                "max_length",
                "truncation_mode",
                "precompute_ref_log_probs",
                "use_logits_to_keep",
            )
        },
    )
    print(
        "SFT effective: max_length",
        settings["max_sequence_length"],
        "completion_only_loss True packing False (v2/train.make_sft_trainer)",
    )

    def dpo_tokens(row):
        ex = maybe_apply_chat_template(
            {"prompt": row["prompt"], "chosen": row["chosen"], "rejected": row["rejected"]}, tok
        )
        t = DPOTrainer.tokenize_row(ex, tok, None, None, add_special_tokens=False)
        return ex, t

    for b in args.bundle:
        name = b.name
        rows = [json.loads(line) for line in (b / f"{name}-train.jsonl").read_text().splitlines()]
        p, pc = [], []
        for row in rows:
            _, t = dpo_tokens(row)
            p.append(len(t["prompt_input_ids"]))
            pc.append(
                len(t["prompt_input_ids"])
                + max(len(t["chosen_input_ids"]), len(t["rejected_input_ids"]))
            )
        limit = settings["max_sequence_length"]
        print(
            name.split("__")[-1],
            "rows",
            len(rows),
            "prompt tokens min/med/max",
            min(p),
            statistics.median(p),
            max(p),
            "prompt+completion max",
            max(pc),
            "share over",
            limit,
            sum(x > limit for x in pc) / len(pc),
            "share prompt over 512",
            round(sum(x > 512 for x in p) / len(p), 3),
        )

    b = args.show_bundle
    rows = [json.loads(line) for line in (b / f"{b.name}-train.jsonl").read_text().splitlines()]
    sid = rows[0]["scenario_id"]
    for row in [r for r in rows if r["scenario_id"] == sid][:2]:
        ex, t = dpo_tokens(row)
        prompt_text = tok.decode(t["prompt_input_ids"])
        chosen_text = tok.decode(t["chosen_input_ids"])
        print("=" * 30, "DPO row", row["row_id"], "label profile", row["label_profile"])
        print("PROMPT head:", repr(prompt_text[:260]))
        print("PROMPT tail:", repr(prompt_text[-330:]))
        print(
            "CHOSEN tail:",
            repr(chosen_text[-120:]),
            "ends with eos/im_end:",
            t["chosen_input_ids"][-1]
            in (tok.eos_token_id, tok.convert_tokens_to_ids("<|im_end|>")),
        )
        gen = tok.apply_chat_template(row["prompt"], tokenize=False, add_generation_prompt=True)
        print(
            "generation string == trained prompt text:",
            gen == prompt_text,
            "| == chat-template prompt:",
            gen == ex["prompt"],
        )
        if gen != prompt_text:
            import difflib

            print(
                "".join(
                    list(
                        difflib.unified_diff(
                            gen.splitlines(True),
                            prompt_text.splitlines(True),
                            "generation",
                            "training",
                        )
                    )[:20]
                )
            )
        # SFT: prompt-completion conversational, as SFTTrainer tokenizes it
        full = tok.apply_chat_template(row["prompt"] + row["chosen"], tokenize=False)
        prompt_ids = tok(gen, add_special_tokens=False)["input_ids"]
        full_ids = tok(full, add_special_tokens=False)["input_ids"]
        mask = [0] * len(prompt_ids) + [1] * (len(full_ids) - len(prompt_ids))
        same_prefix = full_ids[: len(prompt_ids)] == prompt_ids
        target = tok.decode([i for i, m in zip(full_ids, mask, strict=True) if m])
        print(
            "SFT prefix matches generation prompt:",
            same_prefix,
            "| loss-masked text:",
            repr(target[:160]),
            "...",
            repr(target[-60:]),
        )


if __name__ == "__main__":
    main()
