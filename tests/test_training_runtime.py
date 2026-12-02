"""Precision guards must reject emulated BF16 and keep the T4 trial explicit."""

import json
import sys
from types import SimpleNamespace

import pytest

from redline_align.training import runtime, train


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
    assert model_args["dtype"] == expected
    assert model_args["quantization_config"]["bnb_4bit_compute_dtype"] == expected


@pytest.mark.parametrize("dtype", ["bfloat16", "float16"])
def test_study_gpu_guard_uses_frozen_precision_and_still_requires_smoke(
    tmp_path, monkeypatch, dtype
):
    settings = {"quantization": {"compute_dtype": dtype}}
    (tmp_path / "training.json").write_text(json.dumps(settings))
    report = tmp_path / "failed-smoke.json"
    report.write_text(json.dumps({"status": "failed"}))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(set_seed=lambda _: None))
    monkeypatch.setattr(train, "load_bundle", lambda _: {"jobs": [{"run_id": "fixture-job"}]})
    observed = []
    monkeypatch.setattr(train, "check_environment", lambda **kw: observed.append(kw) or {})
    with pytest.raises(ValueError, match="successful GPU smoke"):
        train.train_job(tmp_path, tmp_path, "fixture-job", tmp_path / "output", report)
    assert observed == [{"cuda": True, "compute_dtype": dtype}]
    assert not (tmp_path / "output").exists()
