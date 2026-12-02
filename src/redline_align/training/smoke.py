"""Real optimizer-step smoke tests; fixture observations are never study evidence."""

import argparse
import gc
import json
import math
import time
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.config import load_yaml
from redline_align.training.runtime import (
    adapter_digest,
    check_environment,
    file_hashes,
    load_base,
    make_trainer,
    smoke_code_hashes,
)


def fixture_rows(n: int = 20) -> list[dict]:
    return [
        {
            "pair_id": f"engineering-fixture-{i:02d}",
            "prompt": [
                {
                    "role": "user",
                    "content": (
                        f"Fictional fixture {i}: payment must be due within 30 days. "
                        "Return one clause."
                    ),
                }
            ],
            "chosen": [
                {"role": "assistant", "content": "Payment is due within 30 days of receipt."}
            ],
            "rejected": [{"role": "assistant", "content": "Payment may be deferred indefinitely."}],
        }
        for i in range(n)
    ]


def tiny_model():
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace
    from transformers import PreTrainedTokenizerFast, Qwen3Config, Qwen3ForCausalLM

    words = [
        "[PAD]",
        "[UNK]",
        "[EOS]",
        "user",
        "assistant",
        "Payment",
        "is",
        "due",
        "within",
        "30",
        "days",
        "of",
        "receipt",
        ".",
        "may",
        "be",
        "deferred",
        "indefinitely",
    ]
    raw = Tokenizer(WordLevel({word: i for i, word in enumerate(words)}, unk_token="[UNK]"))
    raw.pre_tokenizer = Whitespace()
    tokenizer = PreTrainedTokenizerFast(
        tokenizer_object=raw, pad_token="[PAD]", unk_token="[UNK]", eos_token="[EOS]"
    )
    tokenizer.chat_template = (
        "{% for m in messages %}{{ m['role'] + ' ' + m['content'] + ' [EOS] ' }}{% endfor %}"
        "{% if add_generation_prompt %}{{ 'assistant ' }}{% endif %}"
    )
    model = Qwen3ForCausalLM(
        Qwen3Config(
            vocab_size=len(words),
            max_position_embeddings=256,
            hidden_size=32,
            intermediate_size=64,
            num_hidden_layers=1,
            num_attention_heads=2,
            num_key_value_heads=1,
            head_dim=16,
            bos_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.pad_token_id,
            attention_dropout=0,
            use_cache=False,
            attn_implementation="sdpa",
        )
    )
    return model, tokenizer


def run_smoke(root: Path, output: Path, *, tiny: bool, compute_dtype: str | None = None) -> dict:
    import torch
    from peft import PeftModel
    from transformers import set_seed

    if output.exists() and any(output.iterdir()):
        raise ValueError("Use an empty smoke output directory; preserve previous attempts")
    output.mkdir(parents=True, exist_ok=True)
    settings = load_yaml(root / "configs/training.yaml")
    if compute_dtype is not None:
        if tiny:
            raise ValueError("A compute-dtype override is only meaningful for the GPU smoke test")
        settings = {
            **settings,
            "quantization": {**settings["quantization"], "compute_dtype": compute_dtype},
        }
    if tiny:
        settings = {**settings, "max_sequence_length": 256, "gradient_checkpointing": False}
    environment = check_environment(
        cuda=not tiny, compute_dtype=settings["quantization"]["compute_dtype"]
    )
    write_json(output / "environment.json", environment)
    attempt = {
        "kind": "engineering_smoke",
        "study_evidence": False,
        "mode": "tiny_cpu" if tiny else "qwen4b_qlora_cuda",
        "environment": environment,
        "settings": settings,
        "code_sha256": smoke_code_hashes(root),
    }
    write_json(output / "attempt.json", attempt)
    print(json.dumps({"stage": "starting", **attempt}), flush=True)
    started = time.monotonic()
    set_seed(17)
    model, tokenizer = tiny_model() if tiny else load_base(settings)
    rows = fixture_rows()
    if not tiny:
        # Also exercise a near-budget prompt; short fixtures alone do not establish L4 fit.
        from redline_align.training.tokenization import sequence_length

        length = sequence_length(tokenizer)
        long_row = rows[0]
        while length(long_row["prompt"], long_row["chosen"]) < 2900:
            long_row["prompt"][0]["content"] += " Background fact: this is a synthetic memory test."
        # Every sampled batch exercises the long input, independent of sampler order.
        for row in rows[1:]:
            row["prompt"][0]["content"] = long_row["prompt"][0]["content"]
    trainer = make_trainer(
        model, tokenizer, rows, settings, output / "trainer", 17, cuda=not tiny, smoke=True
    )
    from redline_align.training.tokenization import encode_pair

    lengths = []
    for row, processed in zip(rows, trainer.train_dataset, strict=True):
        for key, values in encode_pair(row, tokenizer).items():
            if processed[key] != values:
                raise ValueError("Length-check tokenization differs from trainer tokenization")
        lengths.append(
            {key: len(processed[f"{key}_input_ids"]) for key in ("prompt", "chosen", "rejected")}
        )
    print(json.dumps({"stage": "training", "fixture_token_lengths": lengths}), flush=True)
    probe = tokenizer("Payment is due within 30 days .", return_tensors="pt").to(model.device)
    trainer.model.eval()
    with torch.no_grad(), trainer.null_ref_context():
        reference_before = trainer.model(**probe).logits.detach().float().cpu()
    adapter_before = adapter_digest(trainer.model)
    result = trainer.train()
    if not math.isfinite(result.training_loss):
        raise ValueError("Nonfinite DPO smoke loss")
    adapter_after = adapter_digest(trainer.model)
    if adapter_before == adapter_after:
        raise ValueError("No adapter parameter changed during DPO")
    trainer.model.eval()
    with torch.no_grad(), trainer.null_ref_context():
        reference_after = trainer.model(**probe).logits.detach().float().cpu()
    torch.testing.assert_close(reference_before, reference_after, rtol=0, atol=0)
    with torch.no_grad():
        trained_logits = trainer.model(**probe).logits.detach().float().cpu()
    adapter_dir = output / "adapter"
    trainer.save_model(str(adapter_dir))
    tokenizer.save_pretrained(adapter_dir)
    # Remove adapter tensors, then reload the saved artifact onto the unchanged base.
    base = trainer.model.unload()
    reloaded = PeftModel.from_pretrained(base, adapter_dir).eval()
    with torch.no_grad():
        reload_logits = reloaded(**probe).logits.detach().float().cpu()
    torch.testing.assert_close(trained_logits, reload_logits, rtol=1e-5, atol=1e-5)
    report = {
        "kind": "engineering_smoke",
        "study_evidence": False,
        "status": "passed",
        "mode": "tiny_cpu" if tiny else "qwen4b_qlora_cuda",
        "environment": environment,
        "base_model": settings["base_model"] if not tiny else "random_tiny_qwen3",
        "base_revision": settings["base_revision"] if not tiny else None,
        "steps": result.global_step,
        "loss": result.training_loss,
        "adapter_changed": True,
        "reference_unchanged": True,
        "save_reload_matches": True,
        "tokenization_matches_trainer": True,
        "fixture_token_lengths": lengths,
        "elapsed_seconds": time.monotonic() - started,
        "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated() if not tiny else None,
        "settings": settings,
        "artifact_sha256": file_hashes(adapter_dir),
        "code_sha256": smoke_code_hashes(root),
    }
    write_json(output / "smoke_report.json", report)
    del trainer, model, base, reloaded
    gc.collect()
    if not tiny:
        torch.cuda.empty_cache()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tiny", action="store_true")
    parser.add_argument(
        "--compute-dtype",
        choices=("bfloat16", "float16"),
        help="Engineering-only precision override; does not amend the study configuration",
    )
    args = parser.parse_args()
    report = run_smoke(
        args.root.resolve(),
        args.output.resolve(),
        tiny=args.tiny,
        compute_dtype=args.compute_dtype,
    )
    print({key: report[key] for key in ("status", "mode", "steps", "loss", "elapsed_seconds")})


if __name__ == "__main__":
    main()
