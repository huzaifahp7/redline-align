"""Precision guards must reject emulated BF16 and keep the T4 trial explicit."""

import sys
from types import SimpleNamespace

import pytest

from redline_align.training import runtime


def test_t4_requires_explicit_float16(monkeypatch):
    calls = []

    def bf16_supported(*, including_emulation=True):
        calls.append(including_emulation)
        return including_emulation

    cuda = SimpleNamespace(
        is_available=lambda: True,
        is_bf16_supported=bf16_supported,
        get_device_name=lambda _: "Tesla T4",
        get_device_properties=lambda _: SimpleNamespace(total_memory=16 * 1024**3),
    )
    monkeypatch.setitem(
        sys.modules, "torch", SimpleNamespace(cuda=cuda, version=SimpleNamespace(cuda="12.8"))
    )
    versions = {**runtime.PINNED_PACKAGES, "bitsandbytes": "0.48.1"}
    monkeypatch.setattr(runtime, "version", versions.__getitem__)
    monkeypatch.setattr(runtime.platform, "python_version_tuple", lambda: ("3", "12", "10"))
    with pytest.raises(ValueError, match="native bfloat16"):
        runtime.check_environment(cuda=True)
    assert calls == [False]
    assert runtime.check_environment(cuda=True, compute_dtype="float16")["gpu"] == "Tesla T4"
    with pytest.raises(ValueError, match="Unsupported"):
        runtime.check_environment(cuda=True, compute_dtype="float32")


@pytest.mark.parametrize("dtype", ["bfloat16", "float16"])
def test_model_and_quantization_use_same_precision(monkeypatch, dtype):
    model_args = {}

    def from_pretrained(*args, **kwargs):
        model_args.update(kwargs)
        return SimpleNamespace(config=SimpleNamespace(use_cache=True))

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(bfloat16="bf16", float16="fp16"))
    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(
            AutoModelForCausalLM=SimpleNamespace(from_pretrained=from_pretrained),
            AutoTokenizer=SimpleNamespace(
                from_pretrained=lambda *a, **k: SimpleNamespace(pad_token_id=0)
            ),
            BitsAndBytesConfig=lambda **kwargs: kwargs,
        ),
    )
    settings = {
        "base_revision": "a" * 40,
        "base_model": "test-model",
        "attn_implementation": "sdpa",
        "quantization": {
            "compute_dtype": dtype,
            "load_in_4bit": True,
            "quant_type": "nf4",
            "use_double_quant": True,
        },
    }
    runtime.load_base(settings)
    expected = {"bfloat16": "bf16", "float16": "fp16"}[dtype]
    assert model_args["torch_dtype"] == expected
    assert model_args["quantization_config"]["bnb_4bit_compute_dtype"] == expected
