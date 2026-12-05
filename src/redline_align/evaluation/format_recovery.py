"""Recover selected terminal JSON verdicts from preserved responses without API calls."""

import argparse
import json
from pathlib import Path

from redline_align.artifacts import write_json
from redline_align.evaluation.runner import JudgeResponse, canonicalize, load_inputs
from redline_align.training.bundle import sha256


def terminal_verdict(raw):
    """Extract one unambiguous schema-valid terminal verdict from stopped text."""

    choices = raw.get("choices", [])
    if len(choices) != 1 or choices[0].get("finish_reason") != "stop":
        raise ValueError("Require one complete response")
    text = choices[0].get("message", {}).get("content")
    if not isinstance(text, str):
        raise ValueError("Response content must be text")
    matches = []
    for start, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, length = json.JSONDecoder().raw_decode(text[start:])
            parsed = JudgeResponse.model_validate(value)
        except (ValueError, TypeError):
            continue
        matches.append((parsed, start, start + length))
    if len(matches) != 1:
        raise ValueError("Require exactly one schema-valid verdict")
    parsed, start, end = matches[0]
    if text[end:].strip() not in {"", "```"}:
        raise ValueError("Substantive text follows the verdict")
    return parsed, {"start_character": start, "end_character": end}


def recover(root, collection, design, generations, execution, destination):
    """Recover selected format failures without changing their verdict fields."""

    selection = json.loads((destination / "selection.json").read_text())
    manifest = json.loads((execution / "input_manifest.json").read_text())
    if selection["primary_input_manifest_sha256"] != sha256(execution / "input_manifest.json"):
        raise ValueError("Original judging inputs changed")
    for name, expected in manifest["code_sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Judging source changed: {name}")
    plan, outputs, _, _, hashes = load_inputs(root, collection, design, generations)
    if hashes != manifest["outputs_sha256"]:
        raise ValueError("Policy outputs changed")
    rows = {r["id"]: r for r in plan["judgments"]}
    snapshot = {
        "selection_sha256": sha256(destination / "selection.json"),
        "source_sha256": sha256(Path(__file__)),
        "additional_model_calls": 0,
        "predeclared": False,
    }
    saved_manifest = destination / "input_manifest.json"
    if saved_manifest.exists() and json.loads(saved_manifest.read_text()) != snapshot:
        raise ValueError("Recovery inputs changed")
    prepared = []
    for task, expected in selection["original_result_sha256"].items():
        original = execution / "tasks" / task / "result.json"
        if (
            sha256(original) != expected
            or json.loads(original.read_text())["judgment"]["status"] != "missing"
        ):
            raise ValueError("Preserve each original missing judgment")
        row, source = rows[task], selection["sources"][task]
        if (row["comparison_id"], row["judge_role"], row["order"]) != (
            "primary",
            "evaluation_judge",
            "original",
        ):
            raise ValueError("This recovery covers the primary comparison")
        source_path = execution / source["path"]
        if sha256(source_path) != source["sha256"]:
            raise ValueError("Saved response or prior retry changed")
        data = json.loads(source_path.read_text())
        record = {
            "judgment_id": task,
            "predeclared": False,
            "status": "ok",
            "method": source["method"],
            "source_sha256": source["sha256"],
        }
        if source["method"] == "prior_valid_retry":
            if data["status"] != "ok" or data["judgment_id"] != task:
                raise ValueError("Require a previously successful retry for the same judgment")
            record["judgment"] = data["judgment"]
        elif source["method"] == "terminal_json_from_first_response":
            request_path = execution / source["request_path"]
            if sha256(request_path) != source["request_sha256"]:
                raise ValueError("Original request changed")
            request = json.loads(request_path.read_text())
            if request["request_id"] != f"judgment-{task}-attempt-1":
                raise ValueError("Use the first original response")
            if source_path != request_path.parent / "response.json":
                raise ValueError("Response and request must share the same cache entry")
            parsed, span = terminal_verdict(data)
            record["extraction"] = span
            record["judgment"] = canonicalize(
                row,
                request["payload"]["model"],
                parsed,
                outputs[row["left_output_id"]],
                outputs[row["right_output_id"]],
            ).model_dump()
        else:
            raise ValueError("Unknown recovery method")
        prepared.append((destination / "tasks" / task / "result.json", record))
    # Validate every source before writing any recovered result.
    for path, record in prepared:
        if path.exists() and json.loads(path.read_text()) != record:
            raise ValueError("Preserve the existing recovery result")
    write_json(saved_manifest, snapshot)
    for path, record in prepared:
        write_json(path, record)
    return {"recovered": len(prepared), "additional_model_calls": 0, "predeclared": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    for name in ("collection", "design", "generations", "execution", "destination"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    print(json.dumps(recover(**vars(parser.parse_args()))))
