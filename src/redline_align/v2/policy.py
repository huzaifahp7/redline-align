"""Clause-only policy: loading, greedy generation, log-probs, DPO loss and a CLI (DESIGN section 8).

torch, transformers, peft and trl are imported inside functions so the module imports without them.
"""

import argparse
import contextlib
import json
import re
from pathlib import Path

from redline_align.artifacts import digest
from redline_align.training.runtime import load_base
from redline_align.training.tokenization import encode_pair
from redline_align.v2.schemas import ClauseOutput

_FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*?)\n?```", re.DOTALL)


def parse_clause(raw: str, finish_reason: str) -> tuple[str | None, str]:
    """Return (clause, status); status is truncated, empty or ok, and only ok carries a clause."""
    if finish_reason == "length":
        return None, "truncated"
    text = raw.strip()
    fenced = _FENCE.fullmatch(text)
    if fenced and "```" not in fenced.group(1):
        # Only a reply that is entirely one fence (optionally tagged json) is unwrapped.
        text = fenced.group(1).strip()
    elif len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    if not text:
        return None, "empty"
    return text, "ok"


def load_policy(settings: dict, adapter: Path | None):
    """Load the frozen base checkpoint and, when given, a saved LoRA adapter on top of it."""
    from peft import PeftModel

    model, tokenizer = load_base(settings)
    if adapter is not None:
        model = PeftModel.from_pretrained(model, adapter, is_trainable=False)
    return model, tokenizer


def _autocast(device):
    """bf16 autocast on CUDA, as v1's generation does; a no-op on other devices."""
    import torch

    if device.type == "cuda":
        return torch.autocast("cuda", dtype=torch.bfloat16)
    return contextlib.nullcontext()


def generate(
    model,
    tokenizer,
    jobs: list[dict],
    *,
    policy_id: str,
    seed: int | None,
    max_new_tokens: int = 768,
    max_context: int = 3072,
) -> list[ClauseOutput]:
    """Greedily generate one clause per job; prompt plus allowance must fit the context.

    [GUESS] seed is recorded on each output only; greedy decoding draws no random numbers.
    """
    import torch

    model.eval()
    eos = model.generation_config.eos_token_id or tokenizer.eos_token_id
    eos_ids = set(eos if isinstance(eos, list) else [eos])
    outputs = []
    for job in jobs:
        prompt = tokenizer.apply_chat_template(
            job["prompt"], tokenize=False, add_generation_prompt=True
        )
        inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
        prompt_tokens = inputs.input_ids.shape[-1]
        if prompt_tokens + max_new_tokens > max_context:
            raise ValueError("Prompt plus output allowance exceeds the context budget")
        with torch.inference_mode(), _autocast(model.device):
            generated = model.generate(
                input_ids=inputs.input_ids,
                attention_mask=inputs.attention_mask,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                use_cache=True,
                temperature=None,
                top_p=None,
                top_k=None,
                pad_token_id=tokenizer.pad_token_id,
            )
        completion = generated[0, prompt_tokens:].tolist()
        finish_reason = "eos" if completion and completion[-1] in eos_ids else "length"
        raw = tokenizer.decode(completion, skip_special_tokens=True)
        clause, status = parse_clause(raw, finish_reason)
        outputs.append(
            ClauseOutput(
                id=digest([policy_id, job["scenario_id"], job["profile"]])[:24],
                scenario_id=job["scenario_id"],
                profile=job["profile"],
                policy_id=policy_id,
                seed=seed,
                clause=clause,
                raw_text=raw,
                status=status,
            )
        )
    return outputs


def _scored_ids(tokenizer, prompt: list[dict], completion: str) -> tuple[list[int], int]:
    """Return (prompt plus completion ids as TRL 0.24 tokenizes a training pair, prompt length)."""
    messages = [{"role": "assistant", "content": completion}]
    encoded = encode_pair({"prompt": prompt, "chosen": messages, "rejected": messages}, tokenizer)
    prompt_ids = encoded["prompt_input_ids"]
    if not prompt_ids or not encoded["chosen_input_ids"]:
        raise ValueError("prompt and completion must yield a prompt and a completion token")
    return prompt_ids + encoded["chosen_input_ids"], len(prompt_ids)


def sequence_logprob(model, tokenizer, prompt: list[dict], completion: str) -> float:
    """Sum of log-probs of the completion tokens (EOS included) under the pair tokenization."""
    import torch

    ids, start = _scored_ids(tokenizer, prompt, completion)
    device = next(model.parameters()).device
    input_ids = torch.tensor([ids], device=device)
    with torch.no_grad(), _autocast(device):
        logits = model(input_ids=input_ids).logits[0]
    # Token t is predicted by the logits at position t-1.
    logprobs = torch.log_softmax(logits[start - 1 : -1].float(), dim=-1)
    targets = input_ids[0, start:]
    return float(logprobs.gather(1, targets.unsqueeze(1)).sum().item())


def implicit_rewards(
    model, tokenizer, items: list[dict], beta: float, policy_id: str
) -> dict[tuple[str, str, str, str], float]:
    """beta * (log p under the adapter - log p with it disabled), keyed as endpoints expects."""
    model.eval()
    rewards = {}
    for item in items:
        policy, reference = _with_reference(model, tokenizer, item["prompt"], item["completion"])
        key = (policy_id, item["scenario_id"], item["profile"], item["candidate_id"])
        rewards[key] = beta * (policy - reference)
    return rewards


def validation_scores(model, tokenizer, rows: list[dict], beta: float) -> tuple[float, dict]:
    """Mean sigmoid DPO loss and reward_accuracy summary of arm-view rows, from one pass."""
    if not rows:
        raise ValueError("validation scores need at least one row")
    margins = _margins(model, tokenizer, rows)
    return _mean_loss(margins, beta), _reward_summary(margins, rows)


def reward_accuracy(model, tokenizer, rows: list[dict]) -> dict:
    """Share of rows with a positive implicit-reward margin: overall, on reversal rows, by profile.

    The margin is (log p - log p_ref) of chosen minus that of rejected, unscaled by beta, so the
    sign, and hence the accuracy, does not depend on beta.
    """
    if not rows:
        raise ValueError("reward_accuracy needs at least one row")
    return _reward_summary(_margins(model, tokenizer, rows), rows)


def _margins(model, tokenizer, rows: list[dict]) -> list[float]:
    """Per row, the margin of chosen over rejected in adapter-minus-reference log-probs."""
    model.eval()
    margins = []
    for row in rows:
        chosen = _with_reference(model, tokenizer, row["prompt"], row["chosen"][0]["content"])
        rejected = _with_reference(model, tokenizer, row["prompt"], row["rejected"][0]["content"])
        margins.append((chosen[0] - chosen[1]) - (rejected[0] - rejected[1]))
    return margins


def _mean_loss(margins: list[float], beta: float) -> float:
    """Mean of -log(sigmoid(beta * margin)) over the rows."""
    import torch

    # -log(sigmoid(m)) == softplus(-m), computed stably.
    losses = [
        torch.nn.functional.softplus(torch.tensor(-beta * margin, dtype=torch.float64))
        for margin in margins
    ]
    return float(torch.stack(losses).mean().item())


def _reward_summary(margins: list[float], rows: list[dict]) -> dict:
    """Reward accuracy overall, on reversal rows and per label profile (None where no rows)."""

    def share(pairs: list[tuple[float, dict]]) -> float | None:
        return sum(margin > 0 for margin, _ in pairs) / len(pairs) if pairs else None

    scored = list(zip(margins, rows, strict=True))
    # Training rows carry no is_reversal flag; their reversal summary is computed offline.
    reversal = [pair for pair in scored if pair[1].get("is_reversal")]
    by_profile = {}
    for profile in sorted({row["label_profile"] for row in rows}):
        group = [pair for pair in scored if pair[1]["label_profile"] == profile]
        by_profile[profile] = {"n": len(group), "accuracy": share(group)}
    return {
        "n": len(rows),
        "accuracy": share(scored),
        "mean_margin": sum(margins) / len(margins),
        "n_reversal": len(reversal),
        "reversal_accuracy": share(reversal),
        "by_profile": by_profile,
    }


def logprob_margin_accuracy(model, tokenizer, rows: list[dict]) -> dict:
    """Share of rows whose chosen completion has the higher log-prob under this model alone.

    Unlike reward_accuracy this needs no reference, so it applies to the base policy too: it shows
    which side of each pair the model already prefers before (or after) training.
    """
    if not rows:
        raise ValueError("logprob_margin_accuracy needs at least one row")
    model.eval()
    return _reward_summary(_logprob_margins(model, tokenizer, rows), rows)


def _logprob_margins(model, tokenizer, rows: list[dict]) -> list[float]:
    """Per row, chosen minus rejected summed log-prob under this model alone."""
    return [
        sequence_logprob(model, tokenizer, row["prompt"], row["chosen"][0]["content"])
        - sequence_logprob(model, tokenizer, row["prompt"], row["rejected"][0]["content"])
        for row in rows
    ]


def _with_reference(model, tokenizer, prompt: list[dict], completion: str) -> tuple[float, float]:
    """Return (log p under the adapter, log p with the adapter disabled) for one completion."""
    policy = sequence_logprob(model, tokenizer, prompt, completion)
    with model.disable_adapter():
        reference = sequence_logprob(model, tokenizer, prompt, completion)
    return policy, reference


def _adapter_arg(value: str) -> Path | None:
    """An adapter directory, or NONE for the base policy."""
    return None if value == "NONE" else Path(value)


BASE_POLICY_ID = "base"


def _check_policy_id(policy_id: str, adapter: Path | None) -> None:
    """Only the base policy is 'base', and only the base policy has no adapter."""
    if adapter is None and policy_id != BASE_POLICY_ID:
        raise ValueError(f"policy id {policy_id!r} needs --adapter; the base policy is 'base'")
    if adapter is not None and policy_id == BASE_POLICY_ID:
        raise ValueError("policy id 'base' is the untrained policy and cannot take --adapter")


def _bundle_variant(bundle: Path) -> str:
    """The prompt variant one trained run's bundle was built with (bundle.export records it)."""
    jobs = json.loads((bundle / "manifest.json").read_text())["jobs"]
    if len(jobs) != 1:
        raise ValueError(f"{bundle} must hold exactly one run")
    return jobs[0]["variant"]


def _run_generate(args: argparse.Namespace) -> None:
    """Write one ClauseOutput per scenario and profile with the base policy or an adapter."""
    from redline_align.artifacts import read_jsonl, write_jsonl
    from redline_align.schemas import Scenario
    from redline_align.v2.config import load_v2_study
    from redline_align.v2.dataset import _policy_prompt

    study = load_v2_study(args.root / "configs/v2/study.yaml")
    settings = json.loads((args.bundle / "training.json").read_text())
    if args.adapter is None:
        variant = args.variant or BASE_POLICY_ID
    else:
        # A trained run is prompted with the variant its training rows were built with.
        variant = _bundle_variant(args.bundle)
        if args.variant not in (None, variant):
            raise ValueError(f"--variant {args.variant} differs from the bundle's {variant!r}")
    scenarios = read_jsonl(args.scenarios, Scenario)
    jobs = [
        {
            "scenario_id": scenario.id,
            "profile": profile,
            "prompt": _policy_prompt(
                scenario,
                args.root / "prompts" / "v2",
                study.profile_description(profile, variant),
            ),
        }
        for scenario in scenarios
        for profile in args.profiles
    ]
    model, tokenizer = load_policy(settings, args.adapter)
    # [GUESS] the bundle's single seed labels an adapter's outputs; the base policy has none.
    seed = settings["seed_values"][0] if args.adapter is not None else None
    outputs = generate(model, tokenizer, jobs, policy_id=args.policy_id, seed=seed)
    write_jsonl(args.output, outputs)


def _run_rewards(args: argparse.Namespace) -> None:
    """Write implicit rewards for JSONL candidate rows [GUESS: row format]; base policy refused."""
    from redline_align.artifacts import write_jsonl

    if args.adapter is None:
        raise ValueError("implicit rewards need an adapter: the base policy is its own reference")
    settings = json.loads((args.bundle / "training.json").read_text())
    items = [json.loads(line) for line in args.rows.read_text().splitlines()]
    model, tokenizer = load_policy(settings, args.adapter)
    rewards = implicit_rewards(model, tokenizer, items, settings["beta"], args.policy_id)
    write_jsonl(
        args.output,
        [
            {
                "policy_id": policy_id,
                "scenario_id": scenario_id,
                "profile": profile,
                "candidate_id": candidate_id,
                "reward": reward,
            }
            for (policy_id, scenario_id, profile, candidate_id), reward in rewards.items()
        ],
    )


def _run_scores(args: argparse.Namespace) -> None:
    """Score arm-view rows: implicit-reward accuracy (with an adapter) and log-prob margins."""
    settings = json.loads((args.bundle / "training.json").read_text())
    rows = [json.loads(line) for line in args.rows.read_text().splitlines() if line.strip()]
    model, tokenizer = load_policy(settings, args.adapter)
    result = {"policy_id": args.policy_id, "rows": str(args.rows), "n": len(rows)}
    if args.adapter is not None:
        margins = _margins(model, tokenizer, rows)
        result["reward_accuracy"] = _reward_summary(margins, rows)
        result["reward_margins"] = margins
    model.eval()
    logp = _logprob_margins(model, tokenizer, rows)
    result["logprob_margin_accuracy"] = _reward_summary(logp, rows)
    result["logprob_margins"] = logp
    result["row_ids"] = [row["row_id"] for row in rows]
    result["pair_ids"] = [row["pair_id"] for row in rows]
    result["label_profiles"] = [row["label_profile"] for row in rows]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2))


def build_parser() -> argparse.ArgumentParser:
    """Return the parser of the generate and rewards commands."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate_cmd = commands.add_parser("generate", help="write clause outputs for scenarios")
    rewards_cmd = commands.add_parser("rewards", help="write implicit rewards for candidate rows")
    scores_cmd = commands.add_parser("scores", help="reward and log-prob accuracy on pair rows")
    for command in (generate_cmd, rewards_cmd, scores_cmd):
        command.add_argument("--root", type=Path, required=True, help="the project root")
        command.add_argument("--bundle", type=Path, required=True)
        command.add_argument(
            "--policy-id", required=True, help="the run id, or 'base' for the untrained policy"
        )
        command.add_argument("--adapter", type=_adapter_arg, default=None, help="DIR or NONE")
        command.add_argument("--output", type=Path, required=True)
    generate_cmd.add_argument("--scenarios", type=Path, required=True)
    generate_cmd.add_argument(
        "--profiles", nargs="+", default=["protect", "close"], choices=["protect", "close"]
    )
    generate_cmd.add_argument(
        "--variant",
        choices=["base", "sharpened"],
        default=None,
        help="profile text for the base policy (default base); a trained run uses its bundle's",
    )
    rewards_cmd.add_argument("--rows", type=Path, required=True)
    scores_cmd.add_argument("--rows", type=Path, required=True, help="arm-view training rows")
    return parser


def main(argv: list[str] | None = None) -> None:
    """Parse command-line arguments and run the generate or rewards command."""
    args = build_parser().parse_args(argv)
    _check_policy_id(args.policy_id, args.adapter)
    if args.command == "generate":
        _run_generate(args)
    elif args.command == "scores":
        _run_scores(args)
    else:
        _run_rewards(args)


if __name__ == "__main__":
    main()
