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
    frozen_state_digest,
    load_base,
    make_trainer,
    probe_logits,
    smoke_code_hashes,
)


def fixture_rows(n: int = 20) -> list[dict]:
    """Create synthetic preference fixtures for the engineering smoke test."""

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


def memory_fixture_rows(tokenizer, maximum: int, *, prompt_tokens=None, completion_tokens=None):
    """Build synthetic shapes without including study text, labels or trained adapters."""
    from redline_align.training.tokenization import encode_pair, sequence_length

    if (prompt_tokens is None) != (completion_tokens is None):
        raise ValueError("Specify both prompt and completion token targets")
    if prompt_tokens is not None and (
        type(prompt_tokens) is not int
        or type(completion_tokens) is not int
        or min(prompt_tokens, completion_tokens) <= 0
        or prompt_tokens + completion_tokens + 64 > maximum
    ):
        raise ValueError("Positive workload targets must leave padding below the sequence limit")
    rows = fixture_rows()
    first = rows[0]
    filler = " Background fact: this is a synthetic memory test."
    if prompt_tokens is None:
        length = sequence_length(tokenizer)
        while length(first["prompt"], first["chosen"]) < 2900:
            first["prompt"][0]["content"] += filler
    else:
        for key in ("chosen", "rejected"):
            while len(encode_pair(first, tokenizer)[f"{key}_input_ids"]) < completion_tokens:
                first[key][0]["content"] += " This sentence is synthetic workload padding."
        while len(encode_pair(first, tokenizer)["prompt_input_ids"]) < prompt_tokens:
            first["prompt"][0]["content"] += filler
    for row in rows[1:]:
        for key in ("prompt", "chosen", "rejected"):
            row[key][0]["content"] = first[key][0]["content"]
    encoded = encode_pair(first, tokenizer)
    if any(
        len(encoded["prompt_input_ids"]) + len(encoded[f"{key}_input_ids"]) > maximum
        for key in ("chosen", "rejected")
    ):
        raise ValueError("Synthetic workload exceeds the configured sequence limit")
    return rows


def tiny_model():
    """Construct a small random model for CPU training checks."""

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


def run_smoke(
    root: Path,
    output: Path,
    *,
    tiny: bool,
    compute_dtype: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
) -> dict:
    """Check updates, reference isolation, memory and adapter save/reload agreement."""

    import torch
    from peft import PeftModel
    from transformers import TrainerCallback, set_seed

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
        if prompt_tokens is not None or completion_tokens is not None:
            raise ValueError("Workload envelope targets are for the GPU smoke test")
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
        "workload_targets": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
    }
    write_json(output / "attempt.json", attempt)
    print(json.dumps({"stage": "starting", **attempt}), flush=True)
    started = time.monotonic()
    set_seed(17)
    model, tokenizer = tiny_model() if tiny else load_base(settings)
    rows = (
        fixture_rows()
        if tiny
        else memory_fixture_rows(
            tokenizer,
            settings["max_sequence_length"],
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
    )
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
    print(json.dumps({"stage": "preflight", "fixture_token_lengths": lengths}), flush=True)
    probe = tokenizer("Payment is due within 30 days .", return_tensors="pt").to(model.device)
    with trainer.null_ref_context():
        reference_before = probe_logits(trainer.model, probe, trainer.accelerator)
    frozen_before = frozen_state_digest(trainer.model)
    adapter_before = adapter_digest(trainer.model)

    class ReferencePreflight(TrainerCallback):
        passed = False

        def __init__(self, trainer):
            self.trainer = trainer

        def on_train_begin(self, args, state, control, **kwargs):
            # Trainer has now installed its mixed-precision wrapper; no step has run.
            trainer = self.trainer
            with trainer.null_ref_context():
                prepared = probe_logits(trainer.model, probe, trainer.accelerator)
            torch.testing.assert_close(reference_before, prepared, rtol=0, atol=0)
            self.passed = True
            print(json.dumps({"stage": "training", "reference_preflight_passed": True}), flush=True)

    preflight = ReferencePreflight(trainer)
    trainer.add_callback(preflight)
    result = trainer.train()
    trainer.remove_callback(preflight)
    adapter_after = adapter_digest(trainer.model)
    frozen_after = frozen_state_digest(trainer.model)
    diagnostics = {
        "status": "training_completed_validation_pending",
        "study_evidence": False,
        "steps": result.global_step,
        "metrics": result.metrics,
        "adapter_before_sha256": adapter_before,
        "adapter_after_sha256": adapter_after,
        "frozen_before_sha256": frozen_before,
        "frozen_after_sha256": frozen_after,
        "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated() if not tiny else None,
        "reference_preflight_passed": preflight.passed,
    }
    write_json(output / "training_diagnostics.json", diagnostics)
    print(json.dumps({"stage": "post_training", **diagnostics}), flush=True)
    if not math.isfinite(result.training_loss):
        raise ValueError("Nonfinite DPO smoke loss")
    if adapter_before == adapter_after:
        raise ValueError("No adapter parameter changed during DPO")
    if frozen_before != frozen_after:
        raise ValueError("Frozen base-model state changed during DPO")
    if not preflight.passed:
        raise ValueError("Reference preflight was not completed")
    adapter_dir = output / "adapter"
    trainer.save_model(str(adapter_dir))
    tokenizer.save_pretrained(adapter_dir)
    with trainer.null_ref_context():
        reference_after = probe_logits(trainer.model, probe, trainer.accelerator)
    torch.testing.assert_close(reference_before, reference_after, rtol=0, atol=0)
    trained_logits = probe_logits(trainer.model, probe, trainer.accelerator)
    # Remove adapter tensors, then reload the saved artifact onto the unchanged base.
    base = trainer.model.unload()
    reloaded = PeftModel.from_pretrained(base, adapter_dir).eval()
    reload_logits = probe_logits(reloaded, probe, trainer.accelerator)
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
        "reference_preflight_passed": True,
        "frozen_state_unchanged": True,
        "frozen_state_sha256": frozen_after,
        "save_reload_matches": True,
        "tokenization_matches_trainer": True,
        "fixture_token_lengths": lengths,
        "workload_targets": attempt["workload_targets"],
        "elapsed_seconds": time.monotonic() - started,
        "peak_cuda_memory_bytes": torch.cuda.max_memory_allocated() if not tiny else None,
        "settings": settings,
        "artifact_sha256": file_hashes(adapter_dir),
        "code_sha256": smoke_code_hashes(root),
    }
    write_json(output / "smoke_report.json", report)
    del trainer, preflight, model, base, reloaded
    gc.collect()
    if not tiny:
        torch.cuda.empty_cache()
    return report


def main():
    """Parse command-line arguments and run this module's entry point."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tiny", action="store_true")
    parser.add_argument("--prompt-tokens", type=int)
    parser.add_argument("--completion-tokens", type=int)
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
        prompt_tokens=args.prompt_tokens,
        completion_tokens=args.completion_tokens,
    )
    print({key: report[key] for key in ("status", "mode", "steps", "loss", "elapsed_seconds")})


if __name__ == "__main__":
    main()
