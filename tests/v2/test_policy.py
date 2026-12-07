import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from redline_align.artifacts import write_jsonl
from redline_align.schemas import Constraint, Scenario
from redline_align.v2 import policy
from redline_align.v2.endpoints import reversal_accuracy
from redline_align.v2.schemas import Reversal, pair_id

ROOT = Path(__file__).resolve().parents[2]
PROMPT = [{"role": "user", "content": "Payment is due within 30 days ."}]


def scenario(sid: str) -> Scenario:
    return Scenario(
        id=sid,
        transaction_id=sid,
        duplicate_group=sid,
        issue_family="liability",
        represented_party="supplier",
        original_clause="Cap liability at twelve months of fees.",
        counterparty_edit="Raise the cap to twenty-four months.",
        deal_facts="Fixed-fee services contract.",
        history="Customer asked for a higher cap in the first turn.",
        negotiation_stage="second turn",
        hard_constraints=[
            Constraint(id="c1", text="Keep a cap."),
            Constraint(id="c2", text="Keep payment terms."),
        ],
    )


@pytest.mark.parametrize(
    ("raw", "finish", "expected"),
    [
        ("  Payment is due within 30 days.\n", "eos", ("Payment is due within 30 days.", "ok")),
        ("", "eos", (None, "empty")),
        ("   \n", "eos", (None, "empty")),
        ("Payment is due.", "length", (None, "truncated")),
        ('"Payment is due."', "eos", ("Payment is due.", "ok")),
        ("```\nPayment is due.\n```", "eos", ("Payment is due.", "ok")),
        ("```json\nPayment is due.\n```", "eos", ("Payment is due.", "ok")),
        ("```text\nPayment is due.\n```", "eos", ("```text\nPayment is due.\n```", "ok")),
        (
            "Clause:\n```\nPayment is due.\n```",
            "eos",
            ("Clause:\n```\nPayment is due.\n```", "ok"),
        ),
        ('Payment "is" due.', "eos", ('Payment "is" due.', "ok")),
    ],
)
def test_parse_clause_cases(raw, finish, expected) -> None:
    assert policy.parse_clause(raw, finish) == expected


def test_scoring_ids_come_from_encode_pair(monkeypatch) -> None:
    seen = []

    def fake_encode_pair(row, tokenizer):
        seen.append((row, tokenizer))
        return {"prompt_input_ids": [7, 8], "chosen_input_ids": [9, 10]}

    monkeypatch.setattr(policy, "encode_pair", fake_encode_pair)
    tokenizer = object()
    assert policy._scored_ids(tokenizer, PROMPT, "Payment is due.") == ([7, 8, 9, 10], 2)
    row, used = seen[0]
    assert used is tokenizer
    assert row["prompt"] == PROMPT
    assert row["chosen"] == [{"role": "assistant", "content": "Payment is due."}]


def test_implicit_rewards_feed_reversal_accuracy(monkeypatch) -> None:
    # The stub reads each completion as its policy log-prob; the reference log-prob is zero.
    monkeypatch.setattr(
        policy, "_with_reference", lambda model, tok, prompt, completion: (float(completion), 0.0)
    )
    items = [
        {
            "scenario_id": "s1",
            "profile": "protect",
            "candidate_id": "c1",
            "prompt": PROMPT,
            "completion": "1.0",
        },
        {
            "scenario_id": "s1",
            "profile": "protect",
            "candidate_id": "c2",
            "prompt": PROMPT,
            "completion": "0.0",
        },
        {
            "scenario_id": "s1",
            "profile": "close",
            "candidate_id": "c1",
            "prompt": PROMPT,
            "completion": "0.0",
        },
        {
            "scenario_id": "s1",
            "profile": "close",
            "candidate_id": "c2",
            "prompt": PROMPT,
            "completion": "1.0",
        },
    ]
    rewards = policy.implicit_rewards(SimpleNamespace(eval=lambda: None), None, items, 0.1, "run-x")
    assert rewards[("run-x", "s1", "protect", "c1")] == pytest.approx(0.1)
    reversal = Reversal(
        pair_id=pair_id("s1", "c1", "c2"),
        scenario_id="s1",
        source="regime3_domain",
        variant="base",
        protect_winner_id="c1",
        close_winner_id="c2",
    )
    assert reversal_accuracy(rewards, [reversal], "run-x") == (1.0, {"s1": (2, 2)})


@pytest.fixture
def tiny():
    torch = pytest.importorskip("torch")
    pytest.importorskip("peft")
    from redline_align.training.smoke import tiny_model

    torch.manual_seed(0)
    return tiny_model()


def test_sequence_logprob_scores_the_encode_pair_ids(tiny) -> None:
    import torch

    pytest.importorskip("trl")
    from redline_align.training.tokenization import encode_pair

    model, tokenizer = tiny
    completion = "Payment is due within 30 days ."
    messages = [{"role": "assistant", "content": completion}]
    encoded = encode_pair({"prompt": PROMPT, "chosen": messages, "rejected": messages}, tokenizer)
    ids = encoded["prompt_input_ids"] + encoded["chosen_input_ids"]
    start = len(encoded["prompt_input_ids"])

    got = policy.sequence_logprob(model, tokenizer, PROMPT, completion)

    with torch.no_grad():
        logprobs = torch.log_softmax(model(input_ids=torch.tensor([ids])).logits[0].float(), -1)
    expected = sum(logprobs[t - 1, ids[t]].item() for t in range(start, len(ids)))
    assert got == pytest.approx(expected, rel=1e-5, abs=1e-6)


def test_fresh_adapter_has_zero_implicit_reward_and_perturbation_changes_it(tiny) -> None:
    import torch
    from peft import LoraConfig, get_peft_model

    model, tokenizer = tiny
    peft_model = get_peft_model(
        model, LoraConfig(r=4, lora_alpha=8, target_modules=["q_proj", "v_proj"])
    )
    items = [
        {
            "scenario_id": "s1",
            "profile": "protect",
            "candidate_id": "c1",
            "prompt": PROMPT,
            "completion": "Payment is due within 30 days .",
        }
    ]
    key = ("run-x", "s1", "protect", "c1")
    assert policy.implicit_rewards(peft_model, tokenizer, items, 0.1, "run-x")[key] == 0.0

    with torch.no_grad():
        for name, parameter in peft_model.named_parameters():
            if "lora_B" in name:
                parameter.normal_(0.0, 0.5)
    assert abs(policy.implicit_rewards(peft_model, tokenizer, items, 0.1, "run-x")[key]) > 1e-6


def test_dpo_loss_of_untrained_adapter_is_log_two(tiny) -> None:
    from peft import LoraConfig, get_peft_model

    model, tokenizer = tiny
    peft_model = get_peft_model(
        model, LoraConfig(r=4, lora_alpha=8, target_modules=["q_proj", "v_proj"])
    )
    rows = [
        {
            "prompt": PROMPT,
            "chosen": [{"role": "assistant", "content": "Payment is due within 30 days ."}],
            "rejected": [{"role": "assistant", "content": "Payment may be deferred ."}],
            "is_reversal": False,
            "label_profile": "protect",
        }
    ]
    loss, reward = policy.validation_scores(peft_model, tokenizer, rows, 0.1)
    assert loss == pytest.approx(math.log(2))
    assert reward["n"] == 1
    with pytest.raises(ValueError, match="at least one row"):
        policy.validation_scores(peft_model, tokenizer, [], 0.1)


def test_reward_accuracy_counts_reversal_and_profile_subsets(monkeypatch) -> None:
    # (log p policy, log p reference) per completion; margin = chosen gap minus rejected gap.
    logprobs = {
        "c1": (-1.0, -2.0),
        "j1": (-3.0, -2.0),  # row 1: margin 1 - (-1) = 2, correct
        "c2": (-2.0, -2.0),
        "j2": (-1.0, -2.0),  # row 2: margin 0 - 1 = -1, wrong
        "c3": (-1.0, -1.0),
        "j3": (-3.0, -2.0),  # row 3: margin 0 - (-1) = 1, correct
        "c4": (-1.0, -2.0),
        "j4": (-3.0, -2.0),  # row 4: margin 1 - (-1) = 2, correct
    }
    monkeypatch.setattr(policy, "_with_reference", lambda model, tok, prompt, text: logprobs[text])
    rows = [
        {
            "prompt": PROMPT,
            "chosen": [{"role": "assistant", "content": c}],
            "rejected": [{"role": "assistant", "content": j}],
            "is_reversal": reversal,
            "label_profile": profile,
        }
        for c, j, reversal, profile in [
            ("c1", "j1", True, "protect"),
            ("c2", "j2", False, "close"),
            ("c3", "j3", True, "protect"),
            ("c4", "j4", False, "close"),
        ]
    ]
    fake_model = SimpleNamespace(eval=lambda: None)
    assert policy.reward_accuracy(fake_model, None, rows) == {
        "n": 4,
        "accuracy": 0.75,
        "mean_margin": pytest.approx(1.0),
        "n_reversal": 2,
        "reversal_accuracy": 1.0,
        "by_profile": {
            "close": {"n": 2, "accuracy": 0.5},
            "protect": {"n": 2, "accuracy": 1.0},
        },
    }
    with pytest.raises(ValueError, match="at least one row"):
        policy.reward_accuracy(fake_model, None, [])


def test_reward_accuracy_has_no_reversal_share_without_reversal_rows(monkeypatch) -> None:
    monkeypatch.setattr(policy, "_with_reference", lambda model, tok, prompt, text: (-1.0, -2.0))
    row = {
        "prompt": PROMPT,
        "chosen": [{"role": "assistant", "content": "c"}],
        "rejected": [{"role": "assistant", "content": "j"}],
        "is_reversal": False,
        "label_profile": "protect",
    }
    summary = policy.reward_accuracy(SimpleNamespace(eval=lambda: None), None, [row])
    assert summary["n_reversal"] == 0
    assert summary["reversal_accuracy"] is None


def test_generate_returns_one_ok_clause_per_job_deterministically(tiny) -> None:
    import torch

    model, tokenizer = tiny
    text = tokenizer.apply_chat_template(PROMPT, tokenize=False, add_generation_prompt=True)
    ids = tokenizer(text, return_tensors="pt", add_special_tokens=False).input_ids
    with torch.no_grad():
        first = int(model(input_ids=ids).logits[0, -1].argmax())
    # Ending generation on the first greedy token makes each clause a single token.
    model.generation_config.eos_token_id = first
    jobs = [
        {"scenario_id": "s1", "profile": "protect", "prompt": PROMPT},
        {"scenario_id": "s2", "profile": "close", "prompt": PROMPT},
    ]

    def run():
        return policy.generate(model, tokenizer, jobs, policy_id="base", seed=None)

    outputs = run()
    assert [o.status for o in outputs] == ["ok", "ok"]
    assert len({o.id for o in outputs}) == 2
    assert [o.clause for o in outputs] == [o.clause for o in run()]


def write_bundle(path: Path, variant: str = "base") -> Path:
    """A one-run bundle directory with the settings and manifest that generate reads."""
    path.mkdir()
    (path / "training.json").write_text(json.dumps({"seed_values": [17], "beta": 0.1}))
    job = {"run_id": "run-x", "variant": variant}
    (path / "manifest.json").write_text(json.dumps({"jobs": [job]}))
    return path


def generate_argv(tmp_path: Path, bundle: Path, *extra: str, scenarios=None) -> list[str]:
    scenarios = scenarios or tmp_path / "scenarios.jsonl"
    if not scenarios.exists():
        write_jsonl(scenarios, [scenario("s1")])
    return [
        "generate",
        "--root",
        str(ROOT),
        "--bundle",
        str(bundle),
        "--scenarios",
        str(scenarios),
        "--output",
        str(tmp_path / "clauses.jsonl"),
        *extra,
    ]


def test_generate_cli_without_adapter_runs_the_base_policy(tmp_path, monkeypatch) -> None:
    calls = {}

    def fake_load_policy(settings, adapter):
        calls["adapter"] = adapter
        return "model", "tokenizer"

    def fake_generate(model, tokenizer, jobs, *, policy_id, seed):
        calls.update(model=model, jobs=jobs, policy_id=policy_id, seed=seed)
        return []

    monkeypatch.setattr(policy, "load_policy", fake_load_policy)
    monkeypatch.setattr(policy, "generate", fake_generate)
    bundle = write_bundle(tmp_path / "bundle")
    scenarios = tmp_path / "scenarios.jsonl"
    write_jsonl(scenarios, [scenario("s1")])
    output = tmp_path / "clauses.jsonl"

    policy.main(
        [
            "generate",
            "--root",
            str(ROOT),
            "--policy-id",
            "base",
            "--bundle",
            str(bundle),
            "--adapter",
            "NONE",
            "--scenarios",
            str(scenarios),
            "--output",
            str(output),
            "--profiles",
            "protect",
        ]
    )

    assert calls["adapter"] is None
    assert calls["policy_id"] == "base"
    assert calls["seed"] is None
    assert [job["profile"] for job in calls["jobs"]] == ["protect"]
    assert calls["jobs"][0]["scenario_id"] == "s1"
    assert output.read_text() == ""


def test_generate_cli_with_adapter_records_the_given_policy_id(tmp_path, monkeypatch) -> None:
    calls = {}

    def fake_load_policy(settings, adapter):
        calls["adapter"] = adapter
        return "model", "tokenizer"

    def fake_generate(model, tokenizer, jobs, *, policy_id, seed):
        calls.update(policy_id=policy_id, seed=seed, profiles=[job["profile"] for job in jobs])
        return []

    monkeypatch.setattr(policy, "load_policy", fake_load_policy)
    monkeypatch.setattr(policy, "generate", fake_generate)
    bundle = write_bundle(tmp_path / "bundle")

    policy.main(
        generate_argv(
            tmp_path,
            bundle,
            "--policy-id",
            "run-x",
            "--adapter",
            str(tmp_path / "adapter"),
        )
    )

    assert calls["adapter"] == tmp_path / "adapter"
    assert calls["policy_id"] == "run-x"
    assert calls["seed"] == 17
    assert calls["profiles"] == ["protect", "close"]


def test_policy_id_is_required_and_never_guessed(tmp_path) -> None:
    bundle = write_bundle(tmp_path / "bundle")
    with pytest.raises(SystemExit):
        policy.build_parser().parse_args(generate_argv(tmp_path, bundle, "--adapter", "NONE"))


@pytest.mark.parametrize(
    ("policy_id", "adapter", "message"),
    [
        ("run-x", None, "needs --adapter"),
        ("base", "adapter-dir", "cannot take --adapter"),
    ],
)
def test_policy_id_must_match_the_adapter(tmp_path, policy_id, adapter, message) -> None:
    extra = ["--policy-id", policy_id, "--adapter", adapter or "NONE"]
    bundle = write_bundle(tmp_path / "bundle")
    with pytest.raises(ValueError, match=message):
        policy.main(generate_argv(tmp_path, bundle, *extra))


def test_trained_run_uses_the_variant_its_bundle_was_built_with(tmp_path, monkeypatch) -> None:
    from redline_align.v2 import dataset
    from redline_align.v2.config import load_v2_study

    seen = []

    def fake_prompt(scenario_, prompt_dir, profile_text):
        seen.append(profile_text)
        return [{"role": "user", "content": profile_text}]

    monkeypatch.setattr(dataset, "_policy_prompt", fake_prompt)
    monkeypatch.setattr(policy, "load_policy", lambda settings, adapter: ("m", "t"))
    monkeypatch.setattr(policy, "generate", lambda *args, **kwargs: [])
    bundle = write_bundle(tmp_path / "bundle", variant="sharpened")

    policy.main(
        generate_argv(
            tmp_path, bundle, "--policy-id", "run-x", "--adapter", str(tmp_path / "adapter")
        )
    )

    study = load_v2_study(ROOT / "configs/v2/study.yaml")
    assert seen == [
        study.profile_description("protect", "sharpened"),
        study.profile_description("close", "sharpened"),
    ]


def test_trained_run_refuses_a_conflicting_variant(tmp_path) -> None:
    bundle = write_bundle(tmp_path / "bundle", variant="sharpened")
    with pytest.raises(ValueError, match="differs from the bundle"):
        policy.main(
            generate_argv(
                tmp_path,
                bundle,
                "--policy-id",
                "run-x",
                "--adapter",
                str(tmp_path / "adapter"),
                "--variant",
                "base",
            )
        )


def test_base_generation_takes_the_variant_flag(tmp_path, monkeypatch) -> None:
    from redline_align.v2 import dataset

    seen = []
    monkeypatch.setattr(
        dataset, "_policy_prompt", lambda s, d, text: seen.append(text) or [{"role": "user"}]
    )
    monkeypatch.setattr(policy, "load_policy", lambda settings, adapter: ("m", "t"))
    monkeypatch.setattr(policy, "generate", lambda *args, **kwargs: [])
    bundle = write_bundle(tmp_path / "bundle", variant="sharpened")

    policy.main(generate_argv(tmp_path, bundle, "--policy-id", "base", "--variant", "sharpened"))
    assert len(seen) == 2
    policy.main(generate_argv(tmp_path, bundle, "--policy-id", "base"))
    assert len(seen) == 4


def test_rewards_cli_refuses_the_base_policy(tmp_path) -> None:
    with pytest.raises(ValueError, match="need an adapter"):
        policy.main(
            [
                "rewards",
                "--root",
                str(ROOT),
                "--policy-id",
                "base",
                "--bundle",
                str(tmp_path),
                "--adapter",
                "NONE",
                "--rows",
                str(tmp_path / "rows.jsonl"),
                "--output",
                str(tmp_path / "rewards.jsonl"),
            ]
        )
