"""Mixed-precision probe regression, isolated from Accelerate's process-global state."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def exercise_precision_probe():
    import torch
    from accelerate import Accelerator
    from peft import PeftModel, get_peft_model
    from transformers import set_seed

    from redline_align.config import load_yaml
    from redline_align.training.runtime import frozen_state_digest, lora_config, probe_logits
    from redline_align.training.smoke import tiny_model

    set_seed(17)
    root = Path(__file__).resolve().parents[1]
    model, tokenizer = tiny_model()
    model = get_peft_model(model, lora_config(load_yaml(root / "configs/training.yaml")))
    # A persistent buffer stands in for extra tensor state such as quantization metadata.
    model.register_buffer("probe_metadata", torch.tensor([1.0]))
    accelerator = Accelerator(cpu=True, mixed_precision="bf16")
    assert accelerator.native_amp
    probe = tokenizer("Payment is due within 30 days .", return_tensors="pt")
    model.eval()
    with torch.no_grad(), model.disable_adapter():
        old_before = model(**probe).logits.detach().float().cpu()
        reference_before = probe_logits(model, probe, accelerator)
    frozen_before = frozen_state_digest(model)
    model = accelerator.prepare_model(model)
    with torch.no_grad(), model.disable_adapter():
        old_after = model(**probe).logits.detach().float().cpu()
        prepared = probe_logits(model, probe, accelerator)
    # Reproduce the old false alarm without any weight change.
    assert not torch.equal(old_before, old_after)
    assert frozen_before == frozen_state_digest(model)
    torch.testing.assert_close(reference_before, prepared, rtol=0, atol=0)

    # Nonzero adapter weights test reference isolation and a nontrivial reload.
    with torch.no_grad():
        for name, parameter in model.named_parameters():
            if "lora_B" in name:
                parameter.normal_(std=0.03)
    assert frozen_before == frozen_state_digest(model)
    model.train()
    with model.disable_adapter():
        reference_after = probe_logits(model, probe, accelerator)
    assert model.training  # The probe restores the original mode.
    torch.testing.assert_close(reference_before, reference_after, rtol=0, atol=0)
    trained = probe_logits(model, probe, accelerator)
    assert not torch.equal(reference_after, trained)

    # The digest must detect both frozen-weight and persistent-buffer corruption.
    with torch.no_grad():
        weight = next(p for n, p in model.named_parameters() if "lora_" not in n)
        original = weight.view(-1)[0].clone()
        weight.view(-1)[0] += 1
        assert frozen_state_digest(model) != frozen_before
        weight.view(-1)[0].copy_(original)
    assert frozen_state_digest(model) == frozen_before
    model.probe_metadata.add_(1)
    assert frozen_state_digest(model) != frozen_before
    model.probe_metadata.sub_(1)
    assert frozen_state_digest(model) == frozen_before

    with tempfile.TemporaryDirectory() as directory:
        model.save_pretrained(directory)
        base = model.unload()
        reloaded = PeftModel.from_pretrained(base, directory)
        loaded = probe_logits(reloaded, probe, accelerator)
    torch.testing.assert_close(trained, loaded, rtol=0, atol=0)

    print("Mixed-precision probes, exact reference/reload checks and state digests passed.")


@unittest.skipUnless(importlib.util.find_spec("trl"), "requires pinned training environment")
class PrecisionProbeTest(unittest.TestCase):
    def test_probe_before_and_after_accelerate_preparation(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--probe-case"],
            cwd=root,
            env={**os.environ, "PYTHONPATH": str(root / "src"), "TOKENIZERS_PARALLELISM": "false"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    if "--probe-case" in sys.argv:
        exercise_precision_probe()
    else:
        unittest.main()
