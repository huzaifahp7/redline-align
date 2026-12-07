"""RedlineBench texts on Modal: prompts in, texts out, resumable (workspace azq only).

    MODAL_PROFILE=azq .venv-modal/bin/modal run scripts/v2_redlinebench_modal.py \
        --prompts runs/v2-redlinebench/prepared/prompts__v2.jsonl \
        --policy base --adapter NONE --out-dir /redlinebench/base/v2 [--profiles protect,close]

Greedy decoding as in validation generation, per-row max_new_tokens. Triage rows run first; an
edit row runs only if its required triage text starts with EDIT (case-insensitive, stripped).
Each task (one policy and one profile) appends finished rows to <out-dir>/<profile>.jsonl on the
volume and commits every few rows, so a restarted (preempted) task skips finished ids.
--adapter is a volume path such as /results/<input>/<run>/work/adapter, or NONE for base.
Base model settings come from configs/training.yaml (the same file every bundle starts from).
"""

import json
import os
import sys
import time
from pathlib import Path

import modal
import yaml

ROOT = Path(__file__).resolve().parents[1]
if modal.is_local():
    sys.path.insert(0, str(ROOT / "src"))
    from redline_align.v2 import modal_guard

    CONFIG = yaml.safe_load((ROOT / "configs/v2/modal.yaml").read_text())
    WORKSPACE = modal_guard.check_launch(CONFIG)  # before any App, Volume or image exists
else:
    from redline_align.v2 import modal_guard

    CONFIG = json.loads(os.environ["REDLINE_MODAL_CONFIG"])
    WORKSPACE = modal_guard.require_workspace(modal_guard.active_workspace(), CONFIG)

app = modal.App(CONFIG["app_name"] + "-redlinebench")
volume = modal.Volume.from_name(CONFIG["volume_name"])
image = None
if modal.is_local():
    image = (
        modal.Image.from_registry(
            "python:3.12.10-slim-bookworm@"
            "sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db"
        )
        .apt_install("git", "libgomp1")
        .pip_install_from_requirements(str(ROOT / "training/requirements.txt"))
        .env(
            {
                "PYTHONPATH": "/project/src",
                "HF_HOME": "/results/hf-cache",
                "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
                "TOKENIZERS_PARALLELISM": "false",
                "PYTHONUNBUFFERED": "1",
                "REDLINE_MODAL_CONFIG": json.dumps(CONFIG),
            }
        )
        .add_local_dir(ROOT / "src", "/project/src", copy=True)
        .add_local_file(ROOT / "configs/training.yaml", "/project/configs/training.yaml", copy=True)
    )


@app.function(
    image=image,
    gpu=CONFIG["gpu"],
    volumes={"/results": volume},
    timeout=3 * 3600,
    retries=1,  # one automatic restart after preemption; finished rows are skipped
    max_containers=CONFIG["max_containers"],
)
def texts(rows_text: str, adapter: str, out_file: str) -> dict:
    """Generate the rows of one task, appending {"id", "text"} lines to out_file."""
    import torch

    from redline_align.v2 import policy

    modal_guard.require_workspace(modal_guard.active_workspace(), CONFIG)
    rows = [json.loads(line) for line in rows_text.splitlines() if line.strip()]
    path = Path("/results") / out_file.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    cut = path.with_suffix(".truncated.jsonl")
    volume.reload()
    done = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                item = json.loads(line)
                done[item["id"]] = item["text"]
    if cut.exists():
        for line in cut.read_text().splitlines():
            if line.strip():
                done[json.loads(line)["id"]] = None
    settings = yaml.safe_load(Path("/project/configs/training.yaml").read_text())
    model, tokenizer = policy.load_policy(settings, None if adapter == "NONE" else Path(adapter))
    model.eval()
    started, written = time.monotonic(), 0

    def run(row):
        text = tokenizer.apply_chat_template(
            row["messages"], tokenize=False, add_generation_prompt=True
        )
        ids = tokenizer(text, return_tensors="pt", add_special_tokens=False).to(model.device)
        with torch.inference_mode(), policy._autocast(model.device):
            out = model.generate(
                input_ids=ids.input_ids,
                attention_mask=ids.attention_mask,
                do_sample=False,
                max_new_tokens=row["max_new_tokens"],
                use_cache=True,
                temperature=None,
                top_p=None,
                top_k=None,
                pad_token_id=tokenizer.pad_token_id,
            )
        completion = out[0, ids.input_ids.shape[-1] :]
        eos = model.generation_config.eos_token_id or tokenizer.eos_token_id
        eos_ids = set(eos if isinstance(eos, list) else [eos])
        hit_limit = len(completion) >= row["max_new_tokens"] and int(completion[-1]) not in eos_ids
        return tokenizer.decode(completion, skip_special_tokens=True), hit_limit

    def sample(row):
        """n_samples drafts at row temperature/top_p, seeded; returns [(text, hit_limit)]."""
        text = tokenizer.apply_chat_template(
            row["messages"], tokenize=False, add_generation_prompt=True
        )
        ids = tokenizer(text, return_tensors="pt", add_special_tokens=False).to(model.device)
        torch.manual_seed(row["seed"])
        with torch.inference_mode(), policy._autocast(model.device):
            out = model.generate(
                input_ids=ids.input_ids,
                attention_mask=ids.attention_mask,
                do_sample=True,
                temperature=row["temperature"],
                top_p=row["top_p"],
                top_k=None,
                num_return_sequences=row["n_samples"],
                max_new_tokens=row["max_new_tokens"],
                use_cache=True,
                pad_token_id=tokenizer.pad_token_id,
            )
        eos = model.generation_config.eos_token_id or tokenizer.eos_token_id
        eos_ids = set(eos if isinstance(eos, list) else [eos]) | {tokenizer.pad_token_id}
        results = []
        for seq in out:
            completion = seq[ids.input_ids.shape[-1] :].tolist()
            ended = any(t in eos_ids for t in completion)
            results.append((tokenizer.decode(completion, skip_special_tokens=True), not ended))
        return results

    with path.open("a") as handle:
        for row in rows:  # sample rows: n_samples drafts each, ids <id>__s<k>
            if row["kind"] != "sample" or f"{row['id']}__s0" in done:
                continue
            for k, (text, hit_limit) in enumerate(sample(row)):
                sid = f"{row['id']}__s{k}"
                done[sid] = text
                handle.write(json.dumps({"id": sid, "text": text, "truncated": hit_limit}) + "\n")
            handle.flush()
            volume.commit()
        for kind in ("plain", "triage", "edit"):  # plain: unconditional (v2_confirm.py)
            for row in rows:
                if row["kind"] != kind or row["id"] in done:
                    continue
                if kind == "edit":
                    gate = done.get(row["requires"]) or ""
                    if not gate.strip().upper().startswith("EDIT"):
                        continue
                text, hit_limit = run(row)
                if kind == "edit" and hit_limit:
                    # Stopped at max_new_tokens: no text, so the paragraph stays unchanged.
                    done[row["id"]] = None
                    with cut.open("a") as cut_handle:
                        cut_handle.write(json.dumps({"id": row["id"]}) + "\n")
                    continue
                done[row["id"]] = text
                handle.write(json.dumps({"id": row["id"], "text": text}) + "\n")
                handle.flush()
                written += 1
                if written % 10 == 0:
                    volume.commit()
    volume.commit()
    return {
        "out_file": out_file,
        "rows": len(done),
        "written": written,
        "seconds": round(time.monotonic() - started),
    }


@app.local_entrypoint()
def main(prompts: str, policy: str, adapter: str, out_dir: str, profiles: str = "protect,close"):
    print(json.dumps({"verified_workspace": WORKSPACE, "policy": policy, "adapter": adapter}))
    rows = [json.loads(line) for line in Path(prompts).read_text().splitlines() if line.strip()]
    calls = []
    for profile in profiles.split(","):
        mine = [r for r in rows if r["profile"] == profile]
        text = "\n".join(json.dumps(r) for r in mine)
        calls.append(texts.spawn(text, adapter, f"{out_dir.rstrip('/')}/{profile}.jsonl"))
    for call in calls:
        print(json.dumps(call.get()))
