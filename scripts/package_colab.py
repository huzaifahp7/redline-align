"""Build a credential-free source ZIP and its checksum-pinned Colab smoke notebook."""

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--t4", action="store_true", help="Build a separate FP16 engineering trial")
    parser.add_argument("--prompt-tokens", type=int)
    parser.add_argument("--completion-tokens", type=int)
    args = parser.parse_args()
    workload = args.prompt_tokens is not None or args.completion_tokens is not None
    if workload and (
        args.prompt_tokens is None
        or args.completion_tokens is None
        or min(args.prompt_tokens, args.completion_tokens) <= 0
    ):
        parser.error("Provide both positive prompt and completion targets")
    gpu = "T4" if args.t4 else "L4"
    dtype = "float16" if args.t4 else "bfloat16"
    stem = "redline-align-colab-t4-source" if args.t4 else "redline-align-colab-source"
    if workload:
        stem += f"-p{args.prompt_tokens}-c{args.completion_tokens}"
    root = Path(__file__).resolve().parents[1]
    output = root / "dist"
    output.mkdir(exist_ok=True)
    source = output / f"{stem}.zip"
    files = [root / name for name in ("pyproject.toml", "requirements.txt", "README.md")]
    for directory, pattern in (
        ("src", "*.py"),
        ("configs", "*.yaml"),
        ("prompts", "*.jinja"),
        ("training", "requirements.*"),
    ):
        files.extend((root / directory).rglob(pattern))
    with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            name = str(Path("redline-align") / path.relative_to(root))
            entry = zipfile.ZipInfo(name, date_time=(2026, 12, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, path.read_bytes())
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    checked_paths = [
        "configs/training.yaml",
        "training/requirements.txt",
        *[
            str(p.relative_to(root))
            for p in sorted((root / "src/redline_align/training").glob("*.py"))
        ],
    ]
    checked_hashes = {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in checked_paths
    }
    cells = []

    def cell(kind, text):
        value = {"cell_type": kind, "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            value.update(execution_count=None, outputs=[])
        cells.append(value)

    cell(
        "markdown",
        """# RedlineAlign: L4 training smoke test

Select **Runtime → Change runtime type → L4 GPU**, then run these cells in order.
Upload the accompanying `redline-align-colab-source.zip` when prompted. This uses
Colab compute and downloads the pinned public Qwen 4B checkpoint. It needs no
OpenRouter key and makes no OpenRouter requests.

This is an engineering check using 20 synthetic fixtures, not a paper experiment.
It checks near-budget memory, actual LoRA updates, an unchanged reference, and
save/reload agreement. The full study still requires the reviewed data freeze,
then all six matched jobs. Download the report at the end and return it in chat.

This version preserves the full prompt but computes vocabulary logits only for
the completion suffix. If retrying a failed smoke, replace all three code cells
in your existing connected notebook with these updated cells, then rerun in order
and upload the new matching ZIP. Existing model downloads and packages are reused.
""",
    )
    cell(
        "code",
        f'''import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from google.colab import files

SMI = shutil.which("nvidia-smi") or next(
    (p for p in ("/usr/bin/nvidia-smi", "/usr/local/nvidia/bin/nvidia-smi")
     if Path(p).is_file() and os.access(p, os.X_OK)), None
)
if SMI is None:
    raise RuntimeError(
        "NVIDIA GPU utility is unavailable in this session. In Colab choose Runtime > "
        "Change runtime type > L4 GPU, save, and reconnect to the hosted runtime. "
        "Then rerun this cell. If L4 is already selected, report the runtime/device "
        "diagnostics before installing anything. No source upload or training has started."
    )
subprocess.run([SMI], check=True)
uploaded = files.upload()
assert len(uploaded) == 1, "Upload exactly one accompanying source ZIP."
# Colab may append (1), (2), etc. to avoid overwriting a previous upload.
name, payload = next(iter(uploaded.items()))
SOURCE_SHA256 = "{checksum}"
assert hashlib.sha256(payload).hexdigest() == SOURCE_SHA256, "Source ZIP checksum mismatch."
destination = Path("/content/redline-align-work")
destination.mkdir(exist_ok=True)
with zipfile.ZipFile(io.BytesIO(payload)) as archive:
    for member in archive.infolist():
        assert (destination / member.filename).resolve().is_relative_to(destination.resolve())
    archive.extractall(destination)
PROJECT = destination / "redline-align"
print("Verified source:", PROJECT, "SHA-256:", SOURCE_SHA256)
''',
    )
    cell(
        "code",
        """# Isolate pinned dependencies from Colab's preinstalled Python packages.
def run_setup(command, **kwargs):
    # Surface stderr in the notebook, including the reason for a failed command.
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, **kwargs,
    ) as process:
        for line in process.stdout:
            print(line, end="", flush=True)
        code = process.wait()
    if code:
        raise subprocess.CalledProcessError(code, command)


run_setup([sys.executable, "-m", "pip", "install", "-q", "uv==0.11.29"])
run_setup(["uv", "python", "install", "3.12.10"])
run_setup([
    "uv", "venv", str(PROJECT / ".venv-training"),
    "--python", "3.12.10", "--allow-existing",
])
PYTHON = str(PROJECT / ".venv-training/bin/python")
run_setup(["uv", "pip", "sync", "--python", PYTHON,
           str(PROJECT / "training/requirements.txt")])
ENV = dict(os.environ, PYTHONPATH=str(PROJECT / "src"), TOKENIZERS_PARALLELISM="false",
           HF_HOME="/content/redline-align-hf-cache", PYTHONUNBUFFERED="1")
run_setup([PYTHON, "-c", "from redline_align.training.runtime import check_environment; "
           "print(check_environment(cuda=True))"], env=ENV, cwd=PROJECT)
""",
    )
    cell(
        "code",
        f'''from datetime import UTC, datetime

# Check the installed files before paying for another model load/training attempt.
EXPECTED_SOURCE_SHA256 = "{checksum}"
EXPECTED_FILE_SHA256 = dict({json.dumps(list(checked_hashes.items()), indent=4)})
if globals().get("SOURCE_SHA256") != EXPECTED_SOURCE_SHA256:
    raise RuntimeError("Run this notebook's updated upload cell with its matching ZIP first.")
for relative, expected in EXPECTED_FILE_SHA256.items():
    path = PROJECT / relative
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError("Installed source is stale or modified: " + relative
                           + ". Rerun the updated upload cell with the matching ZIP.")
print("Verified installed source:", EXPECTED_SOURCE_SHA256, flush=True)

'''
        + """RUN = PROJECT / "runs" / ("l4-smoke-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
LOG = PROJECT / (RUN.name + ".log")
command = [PYTHON, "-u", "-m", "redline_align.training.smoke", "--root", str(PROJECT),
           "--output", str(RUN)]
with LOG.open("w") as log:
    log.write(json.dumps({"source_zip_sha256": SOURCE_SHA256}) + "\\n")
    process = subprocess.Popen(command, env=ENV, cwd=PROJECT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in process.stdout:
        print(line, end="")
        log.write(line)
    code = process.wait()
if code:
    files.download(str(LOG))
    raise RuntimeError("Smoke failed. Return the downloaded log before changing settings.")
report = json.loads((RUN / "smoke_report.json").read_text())
print(json.dumps(report, indent=2))
files.download(str(RUN / "smoke_report.json"))
""",
    )
    cell(
        "markdown",
        """## After this check

Return `smoke_report.json` in chat. Keep the runtime for the next step if practical;
the six study jobs use the same environment. Do not train on these fixtures or pilot
observations as if they were study data. A reviewed training bundle is required by
the training command, with matched pairs, shared length exclusions, and fixed seeds.
No study dataset is included in this upload.
""",
    )
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "cells": cells,
        "metadata": {
            "colab": {"name": "RedlineAlign_L4_smoke.ipynb", "provenance": []},
            "accelerator": "GPU",
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
            "language_info": {"name": "python"},
        },
    }
    if args.t4:
        for entry in cells:
            content = "".join(entry["source"])
            content = content.replace("L4", gpu).replace("l4-smoke", "t4-smoke")
            content = content.replace("redline-align-colab-source.zip", source.name)
            content = content.replace(
                "check_environment(cuda=True)",
                f"check_environment(cuda=True, compute_dtype={dtype!r})",
            )
            content = content.replace(
                '"--output", str(RUN)]', '"--output", str(RUN), "--compute-dtype", "float16"]'
            )
            entry["source"] = content.splitlines(keepends=True)
        cells[0]["source"].extend(
            [
                "\nThis is an explicit FP16 fallback trial. The frozen study still uses BF16.\n",
                "A pass does not authorize study training: amend and freeze one shared precision\n",
                "configuration for all six jobs first. Length and batch size are unchanged.\n",
            ]
        )
    notebook_name = f"RedlineAlign_{gpu}_smoke.ipynb"
    if workload:
        notebook_name = f"RedlineAlign_{gpu}_workload_smoke.ipynb"
        for entry in cells:
            content = "".join(entry["source"])
            content = content.replace("redline-align-colab-source.zip", source.name)
            content = content.replace("near-budget memory", "candidate-sized memory")
            content = content.replace(f"{gpu.lower()}-smoke-", f"{gpu.lower()}-workload-smoke-")
            content = content.replace(
                '"--output", str(RUN)',
                f'"--output", str(RUN),\n           "--prompt-tokens", "{args.prompt_tokens}", '
                f'"--completion-tokens", "{args.completion_tokens}"',
            )
            content = content.replace(
                'files.download(str(RUN / "smoke_report.json"))',
                'DOWNLOAD_REPORT = PROJECT / (RUN.name + "-report.json")\n'
                'shutil.copyfile(RUN / "smoke_report.json", DOWNLOAD_REPORT)\n'
                "files.download(str(DOWNLOAD_REPORT))",
            )
            content = content.replace(
                "Return `smoke_report.json` in chat.",
                "Return the downloaded `*-workload-smoke-*-report.json` in chat.",
            )
            entry["source"] = content.splitlines(keepends=True)
        cells[0]["source"].append(
            f"\nThis separate workload check targets at least {args.prompt_tokens} prompt tokens "
            f"and {args.completion_tokens} tokens in EACH completion. It uses synthetic padding, "
            "contains no study examples, and reports actual token lengths. Return its newly "
            "named workload report. It retains all reference, update and reload checks.\n"
        )
    notebook["metadata"]["colab"]["name"] = notebook_name
    path = root / "notebooks" / notebook_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(notebook, indent=2) + "\n")
    subprocess.run(
        ["uv", "run", "--locked", "ruff", "format", str(path)],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    (output / f"{stem}.sha256").write_text(checksum + "  " + source.name + "\n")
    # Distinct download names make old local copies distinguishable from this packet.
    versioned_source = output / f"{stem}-{checksum[:12]}.zip"
    versioned_source.write_bytes(source.read_bytes())
    variant = f"_p{args.prompt_tokens}_c{args.completion_tokens}" if workload else ""
    versioned_notebook = output / f"{path.stem}{variant}_{checksum[:12]}.ipynb"
    versioned_notebook.write_text(
        path.read_text()
        .replace(source.name, versioned_source.name)
        .replace(notebook_name, versioned_notebook.name)
    )
    print(
        json.dumps(
            {
                "notebook": str(path),
                "source_zip": str(source),
                "versioned_notebook": str(versioned_notebook),
                "versioned_source_zip": str(versioned_source),
                "sha256": checksum,
            }
        )
    )


if __name__ == "__main__":
    main()
