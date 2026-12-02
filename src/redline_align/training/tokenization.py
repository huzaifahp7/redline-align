"""Use the pinned TRL transformation for both length checks and actual DPO inputs."""


def encode_pair(row: dict, tokenizer) -> dict:
    """Mirror TRL 0.24.0 without truncation, including its appended completion EOS."""
    from trl import DPOTrainer
    from trl.data_utils import maybe_apply_chat_template, maybe_extract_prompt

    example = {name: row[name] for name in ("prompt", "chosen", "rejected")}
    example.update(maybe_extract_prompt(example))
    rendered = maybe_apply_chat_template(example, tokenizer)
    return DPOTrainer.tokenize_row(
        rendered,
        tokenizer,
        max_prompt_length=None,
        max_completion_length=None,
        add_special_tokens=False,
    )


def sequence_length(tokenizer):
    """Return the callback consumed by the shared, cross-arm length filter."""

    def length(prompt, completion):
        encoded = encode_pair(
            {"prompt": prompt, "chosen": completion, "rejected": completion}, tokenizer
        )
        return len(encoded["prompt_input_ids"]) + len(encoded["chosen_input_ids"])

    return length


def validate_lengths(rows: list[dict], tokenizer, maximum: int) -> list[dict]:
    """Fail before training if any frozen example would be truncated."""
    result = []
    for index, row in enumerate(rows):
        encoded = encode_pair(row, tokenizer)
        prompt = len(encoded["prompt_input_ids"])
        sizes = {key: prompt + len(encoded[f"{key}_input_ids"]) for key in ("chosen", "rejected")}
        if not prompt or any(size <= prompt or size > maximum for size in sizes.values()):
            raise ValueError(f"Empty/overlength frozen pair: {row.get('pair_id', index)} {sizes}")
        result.append({"pair_id": row.get("pair_id", str(index)), **sizes})
    return result
