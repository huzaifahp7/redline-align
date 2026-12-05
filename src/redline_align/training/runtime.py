"""Pinned DPO/QLoRA runtime. Heavy dependencies are imported only on the GPU path."""

import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

PINNED_PACKAGES = {
    "torch": "2.8.0",
    "transformers": "4.56.2",
    "trl": "0.24.0",
    "peft": "0.17.1",
    "accelerate": "1.10.1",
    "datasets": "4.2.0",
    "huggingface-hub": "0.35.3",
    "tokenizers": "0.22.1",
    "safetensors": "0.6.2",
}


def compute_dtype_name(settings: dict) -> str:
    """Validate the requested training compute precision."""

    name = settings["quantization"]["compute_dtype"]
    if name not in {"bfloat16", "float16"}:
        raise ValueError(f"Unsupported training compute dtype: {name}")
    return name


def check_environment(*, cuda: bool, compute_dtype: str = "bfloat16") -> dict:
    """Verify pinned packages and the requested CUDA precision support."""

    import torch

    expected = {**PINNED_PACKAGES, **({"bitsandbytes": "0.48.1"} if cuda else {})}
    packages = {name: version(name) for name in expected}
    mismatch = {
        name: actual for name, actual in packages.items() if actual.split("+")[0] != expected[name]
    }
    if platform.python_version_tuple()[:2] != ("3", "12") or mismatch:
        raise ValueError(f"Use the pinned Python 3.12 training environment: {mismatch}")
    if compute_dtype not in {"bfloat16", "float16"}:
        raise ValueError(f"Unsupported training compute dtype: {compute_dtype}")
    if cuda and not torch.cuda.is_available():
        raise ValueError("This protocol requires a CUDA GPU")
    if (
        cuda
        and compute_dtype == "bfloat16"
        and not torch.cuda.is_bf16_supported(including_emulation=False)
    ):
        raise ValueError("This protocol requires native bfloat16 support (L4 or A100)")
    return {
        "python": platform.python_version(),
        "packages": packages,
        "cuda_version": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if cuda else None,
        "gpu_memory_bytes": torch.cuda.get_device_properties(0).total_memory if cuda else None,
    }


def load_base(settings: dict):
    """Load the pinned quantized checkpoint and its matching tokenizer."""

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    revision = settings["base_revision"]
    if not isinstance(revision, str) or len(revision) != 40:
        raise ValueError("Pin an immutable base-model revision before training")
    quant = settings["quantization"]
    compute_dtype = getattr(torch, compute_dtype_name(settings))
    model = AutoModelForCausalLM.from_pretrained(
        settings["base_model"],
        revision=revision,
        trust_remote_code=False,
        dtype=compute_dtype,
        device_map={"": 0},
        attn_implementation=settings["attn_implementation"],
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=quant["load_in_4bit"],
            bnb_4bit_quant_type=quant["quant_type"],
            bnb_4bit_use_double_quant=quant["use_double_quant"],
            bnb_4bit_compute_dtype=compute_dtype,
        ),
    )
    tokenizer = AutoTokenizer.from_pretrained(
        settings["base_model"], revision=revision, trust_remote_code=False
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model.config.use_cache = False
    return model, tokenizer


def lora_config(settings: dict):
    """Build the declared PEFT adapter configuration."""

    from peft import LoraConfig

    config = settings["lora"]
    return LoraConfig(
        r=config["r"],
        lora_alpha=config["alpha"],
        lora_dropout=config["dropout"],
        target_modules=config["target_modules"],
        task_type="CAUSAL_LM",
        bias="none",
    )


def dpo_config(settings: dict, output: Path, seed: int, *, cuda: bool, smoke: bool = False):
    """Build matched TRL settings with explicit seeds and update limits."""

    from trl import DPOConfig

    compute_dtype = compute_dtype_name(settings)
    return DPOConfig(
        output_dir=str(output),
        seed=seed,
        data_seed=seed,
        learning_rate=settings["learning_rate"],
        beta=settings["beta"],
        loss_type=settings["loss_type"],
        num_train_epochs=settings["num_train_epochs"],
        max_steps=2 if smoke else -1,
        per_device_train_batch_size=settings["per_device_train_batch_size"],
        gradient_accumulation_steps=settings["gradient_accumulation_steps"],
        gradient_checkpointing=settings["gradient_checkpointing"],
        gradient_checkpointing_kwargs={"use_reentrant": False},
        disable_dropout=settings["disable_dropout"],
        optim=settings["optimizer"],
        lr_scheduler_type=settings["lr_scheduler_type"],
        warmup_ratio=settings["warmup_ratio"],
        weight_decay=settings["weight_decay"],
        max_grad_norm=settings["max_grad_norm"],
        # The exact same tokenizer path rejects overlength pairs before this point.
        max_length=settings["max_sequence_length"],
        max_prompt_length=None,
        max_completion_length=None,
        # Keep all context; skip prompt-only vocabulary projections in both forwards.
        use_logits_to_keep=settings["use_logits_to_keep"],
        precompute_ref_log_probs=settings["precompute_ref_log_probs"],
        bf16=cuda and compute_dtype == "bfloat16",
        fp16=cuda and compute_dtype == "float16",
        use_cpu=not cuda,
        tf32=False,
        report_to="none",
        push_to_hub=False,
        logging_steps=1,
        save_strategy="no" if smoke else "steps",
        save_steps=50,
        save_total_limit=2,
        eval_strategy="no",
        load_best_model_at_end=False,
        dataloader_num_workers=0,
        dataset_num_proc=None,
        remove_unused_columns=True,
    )


def make_trainer(
    model,
    tokenizer,
    rows: list[dict],
    settings: dict,
    output: Path,
    seed: int,
    *,
    cuda: bool,
    smoke: bool = False,
):
    """Construct the DPO trainer with adapter-disabled reference evaluation."""

    from datasets import Dataset
    from trl import DPOTrainer

    from redline_align.training.tokenization import validate_lengths

    validate_lengths(rows, tokenizer, settings["max_sequence_length"])
    data = [{key: row[key] for key in ("prompt", "chosen", "rejected")} for row in rows]
    trainer = DPOTrainer(
        model=model,
        ref_model=None,
        args=dpo_config(settings, output, seed, cuda=cuda, smoke=smoke),
        processing_class=tokenizer,
        train_dataset=Dataset.from_list(data),
        peft_config=lora_config(settings),
    )
    if any(
        parameter.requires_grad
        for name, parameter in trainer.model.named_parameters()
        if "lora_" not in name
    ):
        raise ValueError("Only LoRA parameters may receive optimizer updates")
    return trainer


def adapter_digest(model) -> str:
    """Hash trainable adapter state without copying the complete base model."""
    import torch
    from peft import get_peft_model_state_dict

    digest = hashlib.sha256()
    for name, value in sorted(get_peft_model_state_dict(model).items()):
        digest.update(name.encode())
        digest.update(value.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return digest.hexdigest()


def frozen_state_digest(model) -> str:
    """Hash non-LoRA state, including saved quantization state, in bounded CPU chunks."""
    import torch

    digest = hashlib.sha256()
    for name, value in sorted(model.state_dict().items()):
        if "lora_" in name:
            continue
        digest.update(json.dumps([name, str(value.dtype), list(value.shape)]).encode())
        # Slicing before copying avoids keeping a second full checkpoint in CPU memory.
        flat = value.detach().reshape(-1)
        chunk_size = max(1, (16 * 1024**2) // value.element_size())
        for start in range(0, flat.numel(), chunk_size):
            chunk = flat[start : start + chunk_size].cpu().contiguous().view(torch.uint8)
            digest.update(chunk.numpy().tobytes())
    return digest.hexdigest()


def probe_logits(model, inputs: dict, accelerator):
    """Use the same autocast policy before/after Trainer prepares the forward wrapper."""
    import torch

    was_training = model.training
    model.eval()
    try:
        with torch.no_grad(), accelerator.autocast():
            return model(**inputs).logits.detach().float().cpu()
    finally:
        model.train(was_training)


def file_hashes(directory: Path) -> dict:
    """Hash each saved file using paths relative to its artifact directory."""

    return {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def smoke_code_hashes(root: Path) -> dict:
    """Identify the source files covered by a training smoke report."""

    paths = [
        root / "training/requirements.txt",
        *[
            root / "src/redline_align/training" / name
            for name in ("runtime.py", "tokenization.py", "smoke.py")
        ],
    ]
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths
    }
