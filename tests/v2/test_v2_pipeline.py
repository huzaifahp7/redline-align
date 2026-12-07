import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import decided_collection

from redline_align.artifacts import read_jsonl, write_json, write_jsonl
from redline_align.providers import RequestStore
from redline_align.schemas import Constraint, Provenance, Revision, Scenario
from redline_align.training.bundle import load_bundle
from redline_align.v2 import bundle as bundle_module
from redline_align.v2 import gates, pipeline, runs
from redline_align.v2.config import DIMENSIONS, SOURCES
from redline_align.v2.schemas import MenuCandidate, TrainingRow

ROOT = Path(__file__).resolve().parents[2]
FAMILIES = ("liability", "termination", "confidentiality", "payment")
TRAIN = ["t1", "t2"]
PILOT = [f"p{n}" for n in range(1, 9)]  # 4 for the pilot, 4 for the one repair (study fixture)
VALIDATION = [f"v{n}" for n in range(1, 9)]
TEST = ["x1", "x2"]
SECOND = "test/second-judge"
PROTECT_CLAUSE = "Protective clause"
CLOSE_CLAUSE = "Closing clause"
NEUTRAL_CLAUSE = "Neutral clause"
# Utility is sum(w * grade) / 2. Protective: 0.65 under protect, 0.375 under close; closing:
# 0.35 and 0.625. The neutral clause scores 0 under both, so it loses to both in both profiles.
SCORES = {
    PROTECT_CLAUSE: {
        "client_protection": 2,
        "commercial_alignment": 1,
        "negotiation_quality": 1,
        "counterparty_acceptability": 1,
        "deal_closing": 0,
    },
    CLOSE_CLAUSE: {
        "client_protection": 0,
        "commercial_alignment": 1,
        "negotiation_quality": 1,
        "counterparty_acceptability": 1,
        "deal_closing": 2,
    },
    NEUTRAL_CLAUSE: dict.fromkeys(DIMENSIONS, 0),
}
# With the second judge's closing deal-closing grade at 0, regime1 (min) loses the reversal
# under the close profile, while the median and regime 2 (max) keep it.
SECOND_CLOSE_DEAL_LOW = {**SCORES[CLOSE_CLAUSE], "deal_closing": 0}
KINDS = [
    ("protective", PROTECT_CLAUSE),
    ("protective", PROTECT_CLAUSE),
    ("speed_to_signature", CLOSE_CLAUSE),
    ("speed_to_signature", CLOSE_CLAUSE),
    ("compromise", NEUTRAL_CLAUSE),
]


class Judge:
    """Answer each request with a rule and count the calls that reach the model."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete_json(self, *, model, messages, request_id, parameters):
        self.calls.append(request_id)
        return {"content": self.answer(request_id, messages, model)}


def scenario_of(request_id):
    """Scenario of an assessment request; candidate ids are '<scenario>-c<n>'."""
    return request_id.removeprefix("assess/").split("-c")[0]


def marker_of(messages):
    """The clause kind named in a grading prompt."""
    return next(m for m in SCORES if m in messages[0]["content"])


def response(request_id, messages, scores):
    """A grading response with full constraint coverage and the given scores."""
    return {
        "constraint_checks": [
            {"constraint_id": cid, "status": "pass", "evidence": "clause"} for cid in ("c1", "c2")
        ],
        "factual_support": True,
        "well_formed": True,
        "scores": scores,
        "evidence": dict.fromkeys(DIMENSIONS, "evidence"),
    }


def grade_answer(request_id, messages, model):
    """Grade by clause kind; a listwise ranking follows the display order (position only)."""
    if request_id.startswith("rank-"):
        return {"ranking": list("ABCDE"), "evidence": "display order"}
    return response(request_id, messages, SCORES[marker_of(messages)])


def second_judge_low_on_close(request_id, messages, model):
    """The second training judge gives the closing clause no deal-closing credit."""
    if model == SECOND and marker_of(messages) == CLOSE_CLAUSE:
        return response(request_id, messages, SECOND_CLOSE_DEAL_LOW)
    return grade_answer(request_id, messages, model)


def ranked_letters(messages, protect_first: bool) -> list[str]:
    """Letters of the candidates in a ranking prompt, protective clauses first or closing first."""
    shown = re.findall(r'^([A-Z]): "(.*)"$', messages[0]["content"], flags=re.M)
    if protect_first:
        rank = {PROTECT_CLAUSE: 0, CLOSE_CLAUSE: 1, NEUTRAL_CLAUSE: 2}
    else:
        rank = {CLOSE_CLAUSE: 0, PROTECT_CLAUSE: 1, NEUTRAL_CLAUSE: 2}
    return [letter for letter, clause in sorted(shown, key=lambda i: rank[_kind(i[1])])]


def _kind(clause: str) -> str:
    """The clause kind named in a clause text."""
    return next(m for m in SCORES if m in clause)


def blind_rankings_in(scenarios):
    """Rankings that ignore the profile in these contexts (no reversal); profile-aware elsewhere."""

    def answer(request_id, messages, model):
        if not request_id.startswith("rank-"):
            return grade_answer(request_id, messages, model)
        blind = request_id.split("-")[1] in scenarios
        protect = blind or "downside protection" in messages[0]["content"]
        return {"ranking": ranked_letters(messages, protect), "evidence": "clause kind"}

    return answer


def flat_second_pass(request_id, messages, model):
    """Grades of the reproduction pass are flat, so no pilot label is reproduced."""
    if "pass-1" in request_id:
        return response(request_id, messages, dict.fromkeys(DIMENSIONS, 1))
    return grade_answer(request_id, messages, model)


def make_store(tmp_path, judge, collection):
    return RequestStore(
        tmp_path, judge, {"roles": collection["roles"]}, {"parameters": collection["parameters"]}
    )


def scenario(sid, family):
    return Scenario(
        id=sid,
        transaction_id=sid,
        duplicate_group=sid,
        issue_family=family,
        represented_party="supplier",
        original_clause=f"Original term for {sid}.",
        counterparty_edit="Counterparty asks for a higher cap.",
        deal_facts="Fixed-fee services contract.",
        history="Customer asked for a higher cap in the first turn.",
        negotiation_stage="second turn",
        hard_constraints=[
            Constraint(id="c1", text="Keep a cap."),
            Constraint(id="c2", text="Keep payment terms."),
        ],
    )


def menu_for(sid):
    return [
        MenuCandidate(
            id=f"{sid}-c{n}",
            scenario_id=sid,
            revision=Revision(replacement_clause=f"{clause} {sid}-{n}", rationale="why"),
            strategy=strategy,
            generator="candidate_generator_a",
            provenance=Provenance(model="m", request_id=f"{sid}-c{n}", prompt_hash="h", seed=1),
        )
        for n, (strategy, clause) in enumerate(KINDS, start=1)
    ]


def seed_run(output: Path) -> None:
    """Write scenarios, the frozen split and a five-candidate menu per scenario, without calls."""
    ids = TRAIN + PILOT + VALIDATION + TEST
    write_jsonl(
        output / "scenarios.jsonl",
        [scenario(sid, FAMILIES[n % len(FAMILIES)]) for n, sid in enumerate(ids)],
    )
    splits = {
        **dict.fromkeys(TRAIN, "train"),
        **dict.fromkeys(PILOT, "pilot"),
        **dict.fromkeys(VALIDATION, "validation"),
        **dict.fromkeys(TEST, "test"),
    }
    write_json(output / "splits.json", splits)
    write_jsonl(output / "menu.jsonl", [c for sid in ids for c in menu_for(sid)])


def run_pilots(root, output, study, collection, store) -> dict:
    """Run every source's pilot, then decide which sources the study trains."""
    for source in SOURCES:
        pipeline.pilot(root, output, study, collection, store, source, workers=2)
    return pipeline.decide_study(output, study, collection)


def prepared_run(tmp_path, study, collection):
    """A run whose pilots are decided and whose regime3 train and validation splits are labelled."""
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(grade_answer), collection)
    run_pilots(ROOT, tmp_path, study, collection, store)
    for split in ("train", "validation"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", split, workers=2
        )
    return store


@pytest.fixture
def collection(collection_config):
    return decided_collection(collection_config)


@pytest.fixture
def study(decided_study):
    gates_ = decided_study.gates.model_copy(update={"pilot_contexts": 4})
    return decided_study.model_copy(update={"gates": gates_})


def test_fingerprint_is_written_once_and_refuses_a_changed_config(tmp_path, study, collection):
    pipeline.check_fingerprint(tmp_path, study, collection)
    # The budget is not part of the fingerprint, so raising it keeps the run directory.
    pipeline.check_fingerprint(tmp_path, study, {**collection, "budget_usd": 1.0})
    changed = study.model_copy(update={"split_seed": study.split_seed + 1})
    with pytest.raises(ValueError, match="use a new run directory"):
        pipeline.check_fingerprint(tmp_path, changed, collection)


def test_fingerprint_ignores_training_settings_but_tracks_regime_rules(tmp_path, study, collection):
    pipeline.check_fingerprint(tmp_path, study, collection)
    training = study.training.model_copy(update={"beta_grid": [0.2, 0.05, 0.02]})
    pipeline.check_fingerprint(
        tmp_path, study.model_copy(update={"training": training}), collection
    )
    rule = study.regimes.regime1_min.model_copy(update={"validity": "min"})
    regimes = study.regimes.model_copy(update={"regime1_min": rule})
    with pytest.raises(ValueError, match="use a new run directory"):
        pipeline.check_fingerprint(
            tmp_path, study.model_copy(update={"regimes": regimes}), collection
        )


def test_regime_pilot_trains_and_stays_frozen_on_rerun(tmp_path, study, collection):
    seed_run(tmp_path)
    judge = Judge(grade_answer)
    store = make_store(tmp_path, judge, collection)
    result = pipeline.pilot(ROOT, tmp_path, study, collection, store, "regime3_domain", workers=2)
    assert result["action"] == "train" and result["variant"] == "base"
    assert result["first"]["g1_pass"] and result["first"]["g2_pass"]
    # Four pilot contexts, each with two protective x two closing clauses: 16 reversals.
    assert result["first"]["n_reversals"] == 16 and result["repair"] is None
    assert len(result["first_context_ids"]) == 4
    assert set(result["first_context_ids"]) <= set(PILOT)

    calls = len(judge.calls)
    again = pipeline.pilot(ROOT, tmp_path, study, collection, store, "regime3_domain", workers=2)
    assert again == result and len(judge.calls) == calls


def test_failed_first_listwise_pilot_is_repaired_with_the_sharpened_variant(
    tmp_path, study, collection
):
    seed_run(tmp_path)
    first_ids = gates.select_pilot_contexts(
        pipeline.load_scenarios(tmp_path), pipeline.load_splits(tmp_path), 4, study.split_seed
    )
    store = make_store(tmp_path, Judge(blind_rankings_in(first_ids)), collection)

    result = pipeline.pilot(ROOT, tmp_path, study, collection, store, "listwise", workers=2)

    assert result["first"]["g1_pass"] and not result["first"]["g2_pass"]
    assert result["first"]["n_reversals"] == 0
    assert result["first_context_ids"] == first_ids
    assert result["repair"]["g2_pass"] and result["repair"]["n_reversals"] == 16
    assert len(result["repair_context_ids"]) == 4
    assert not set(result["repair_context_ids"]) & set(first_ids)
    assert result["action"] == "train" and result["variant"] == "sharpened"


def test_judge_outage_blocks_the_pilot_then_heals(tmp_path, study, collection):
    seed_run(tmp_path)
    context = gates.select_pilot_contexts(
        pipeline.load_scenarios(tmp_path), pipeline.load_splits(tmp_path), 4, study.split_seed
    )[0]
    healed = False

    def answer(request_id, messages, model):
        # A raised error is not recorded by RequestStore, so a rerun calls the judge again.
        if not healed and request_id.startswith(f"assess/{context}-"):
            raise RuntimeError("judge unreachable")
        return grade_answer(request_id, messages, model)

    store = make_store(tmp_path, Judge(answer), collection)
    with pytest.raises(RuntimeError, match="judge unreachable"):
        pipeline.pilot(ROOT, tmp_path, study, collection, store, "regime3_domain", workers=2)
    assert not (tmp_path / "pilot" / "regime3_domain.json").exists()

    healed = True
    result = pipeline.pilot(ROOT, tmp_path, study, collection, store, "regime3_domain", workers=2)
    assert result["action"] == "train"


def test_position_only_judge_fails_g1_for_listwise(tmp_path, study, collection):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(grade_answer), collection)
    result = pipeline.pilot(ROOT, tmp_path, study, collection, store, "listwise", workers=2)
    # Forward and reversed display orders disagree on every pair, so no label is stable.
    assert result["first"]["g1_pass"] is False and result["first"]["n_reversals"] == 0
    assert result["action"] == "stop"

    decision = run_pilots(ROOT, tmp_path, study, collection, store)
    assert decision["dropped"] == ["listwise"]
    with pytest.raises(ValueError, match="dropped"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "listwise", "train", workers=2
        )


def test_a_dropped_regime_is_refused_while_the_study_continues(tmp_path, study, collection):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(second_judge_low_on_close), collection)

    decision = run_pilots(ROOT, tmp_path, study, collection, store)

    assert decision == {
        "train": ["regime2_max", "regime3_domain"],
        "dropped": ["regime1_min", "listwise"],
        "dropped_reasons": {"regime1_min": "pilot action stop", "listwise": "pilot action stop"},
    }
    stopped = json.loads((tmp_path / "pilot" / "regime1_min.json").read_text())
    assert stopped["action"] == "stop" and stopped["repair"] is None  # grades are not repaired
    with pytest.raises(ValueError, match="dropped"):
        pipeline.build_dataset(
            ROOT,
            tmp_path,
            study,
            collection,
            "regime1_min",
            sequence_length=lambda prompt, completion: 1,
            maximum=100,
        )
    table = pipeline.label_split(
        ROOT, tmp_path, study, collection, store, "regime3_domain", "train", workers=2
    )
    assert table["opposing"] == 8


def test_required_source_failing_stops_the_study(tmp_path, study, collection):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(flat_second_pass), collection)
    for source in SOURCES:
        pipeline.pilot(ROOT, tmp_path, study, collection, store, source, workers=2)

    with pytest.raises(gates.StudyStopped, match="regime3_domain"):
        pipeline.decide_study(tmp_path, study, collection)

    stored = json.loads((tmp_path / "pilot" / "study_action.json").read_text())
    assert stored["stopped"] is True and "regime3_domain" in stored["reason"]
    with pytest.raises(RuntimeError, match="stopped"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", "train", workers=2
        )


def test_label_split_refuses_before_the_study_action(tmp_path, study, collection):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(grade_answer), collection)
    with pytest.raises(RuntimeError, match="no study action"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", "train", workers=2
        )


def test_build_dataset_uses_only_train_and_validation_splits(tmp_path, study, collection):
    prepared_run(tmp_path, study, collection)
    summary = pipeline.build_dataset(
        ROOT,
        tmp_path,
        study,
        collection,
        "regime3_domain",
        sequence_length=lambda prompt, completion: 1,
        maximum=100,
    )
    train = read_jsonl(tmp_path / "rows" / "regime3_domain__train.jsonl", TrainingRow)
    validation = read_jsonl(tmp_path / "rows" / "regime3_domain__validation.jsonl", TrainingRow)
    assert {r.scenario_id for r in train} <= set(TRAIN) and any(r.is_reversal for r in train)
    assert {r.scenario_id for r in validation} <= set(VALIDATION)
    assert summary["n_train_rows"] == len(train)
    assert summary["n_validation_rows"] == len(validation)

    control = read_jsonl(
        tmp_path / "rows" / "regime3_domain__train__no_reversal.jsonl", TrainingRow
    )
    assert not any(r.is_reversal for r in control)
    assert summary["control_rows"] == len(control)
    assert summary["control_shortfall"] == len(train) - len(control)


def test_median_diagnostic_counts_the_labels_the_median_flips(tmp_path, study, collection):
    # The seeded run holds one grading pass; label with a single pass here.
    study = study.model_copy(update={"labels": study.labels.model_copy(update={"grade_passes": 1})})
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(second_judge_low_on_close), collection)

    result = pipeline.median_diagnostic(
        ROOT, tmp_path, study, collection, store, "regime1_min", workers=2
    )

    # Per train context: 8 labelled pairs x 2 profiles = 16 labels; the 4 protective-closing pairs
    # are labelled under close as the closing clause, the median's winner, so 4 flip per context.
    assert result["n_labels"] == 32 and result["n_flipped"] == 8
    assert result["n_unlabelled_under_median"] == 0 and result["flip_rate"] == 0.25
    assert result["n_labels_reversal"] == 0  # regime1 has no reversal pairs to restrict to
    stored = json.loads((tmp_path / "labels" / "regime1_min__median_diagnostic.json").read_text())
    assert stored == result


def test_export_bundles_before_and_after_the_stage_gate(tmp_path, study, collection, monkeypatch):
    monkeypatch.setattr(bundle_module, "validate_lengths", lambda rows, tokenizer, maximum: None)
    prepared_run(tmp_path, study, collection)
    pipeline.build_dataset(
        ROOT,
        tmp_path,
        study,
        collection,
        "regime3_domain",
        sequence_length=lambda prompt, completion: 1,
        maximum=100,
    )
    tokenizer = SimpleNamespace(
        backend_tokenizer=SimpleNamespace(to_str=lambda: '{"fake": true}'),
        chat_template="{{ messages }}",
    )

    def export(purpose):
        return pipeline.export_bundles(
            ROOT,
            tmp_path,
            study,
            collection,
            "regime3_domain",
            tokenizer=tokenizer,
            purpose=purpose,
        )

    # Before the stage gate only the nine stage-one conditional runs are exported.
    stage_one = export("lr_selection")
    assert stage_one == [run.run_id for run in runs.stage_one(study)]
    assert len(stage_one) == 9
    for run_id in stage_one:
        assert load_bundle(tmp_path / "bundles" / run_id)["jobs"][0]["run_id"] == run_id
    validation = tmp_path / "bundles" / stage_one[0] / f"{stage_one[0]}-validation.jsonl"
    rows = [json.loads(line) for line in validation.read_text().splitlines()]
    assert all("is_reversal" in row for row in rows)
    assert export("lr_selection") == []

    gate_run = runs.stage_one(study)[-1]
    write_json(
        tmp_path / "results" / "selected_lr.json",
        {
            "conditional": gate_run.learning_rate,
            "pooled": gate_run.learning_rate,
            "beta": gate_run.beta,
            "from_stage_gate": gate_run.run_id,
        },
    )
    assert export("main") == []

    gate = {
        "passed": True,
        "run_id": gate_run.run_id,
        "learning_rate": gate_run.learning_rate,
        "beta": gate_run.beta,
        "changed_vs_base": 0.5,
        "profile_diff": 0.5,
        "candidates": [],
        "missing_runs": [],
    }
    write_json(tmp_path / "stage_gate.json", gate)
    assert len(export("lr_selection")) == 3  # the pooled stage-one runs, now released
    main = export("main")
    assert len(main) == 4 and all(run_id.startswith("regime3_domain__") for run_id in main)
    for run_id in main:
        job = load_bundle(tmp_path / "bundles" / run_id)["jobs"][0]
        assert (job["learning_rate"], job["beta"]) == (gate_run.learning_rate, gate_run.beta)
    (control,) = export("no_reversal_control")
    assert control == f"regime3_domain__conditional_no_reversal__seed{study.training.seeds[0]}"
    job = load_bundle(tmp_path / "bundles" / control)["jobs"][0]
    assert (job["learning_rate"], job["beta"]) == (gate_run.learning_rate, gate_run.beta)


def write_gate_pass(output: Path, run) -> None:
    """A passed stage gate whose run is this stage-one run (rate and beta as the gate records)."""
    write_json(
        output / "stage_gate.json",
        {
            "passed": True,
            "run_id": run.run_id,
            "learning_rate": run.learning_rate,
            "beta": run.beta,
            "changed_vs_base": 0.5,
            "profile_diff": 0.5,
            "candidates": [],
            "missing_runs": [],
        },
    )


def test_select_lr_refuses_before_the_stage_gate_passes(tmp_path, study, collection):
    with pytest.raises(RuntimeError, match="stage_gate.json must exist"):
        pipeline.select_lr(tmp_path, study, collection, tmp_path / "results_runs")
    failed = {"passed": False, "run_id": None, "learning_rate": None, "beta": None}
    write_json(tmp_path / "stage_gate.json", failed)
    with pytest.raises(RuntimeError, match="stage_gate.json must exist"):
        pipeline.select_lr(tmp_path, study, collection, tmp_path / "results_runs")
    assert not (tmp_path / "results" / "selected_lr.json").exists()


def test_select_lr_gives_both_arms_the_gate_rate_and_beta_and_freezes_it(
    tmp_path, study, collection
):
    gate_run = runs.stage_one(study)[-1]
    write_gate_pass(tmp_path, gate_run)
    expected = {
        "conditional": gate_run.learning_rate,
        "pooled": gate_run.learning_rate,
        "beta": gate_run.beta,
        "from_stage_gate": gate_run.run_id,
    }
    results = tmp_path / "results_runs"
    assert pipeline.select_lr(tmp_path, study, collection, results) == expected
    assert pipeline.select_lr(tmp_path, study, collection, results) == expected
    assert json.loads((tmp_path / "results" / "selected_lr.json").read_text()) == expected

    write_json(tmp_path / "results" / "selected_lr.json", {"conditional": 1e-6})
    with pytest.raises(ValueError, match="different selection"):
        pipeline.select_lr(tmp_path, study, collection, results)


def test_select_lr_ignores_any_pooled_sweep_losses(tmp_path, study, collection):
    gate_run = runs.stage_one(study)[0]
    write_gate_pass(tmp_path, gate_run)
    pooled = [
        r for r in runs.run_matrix(study) if r.purpose == "lr_selection" and r.arm == "pooled"
    ]
    # A pooled sweep loss that would pick another rate is present and must not be read.
    write_json(
        tmp_path / "results_runs" / pooled[-1].run_id / "result.json", {"validation_loss": 0}
    )

    selected = pipeline.select_lr(tmp_path, study, collection, tmp_path / "results_runs")
    assert selected["pooled"] == gate_run.learning_rate


def test_label_split_accepts_only_the_three_splits(tmp_path, study, collection):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(grade_answer), collection)
    with pytest.raises(ValueError, match="split must be train, validation or test"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", "pilot", workers=2
        )


def test_test_split_labels_and_grades_wait_for_the_stage_gate(tmp_path, study, collection):
    prepared_run(tmp_path, study, collection)
    judge = Judge(grade_answer)
    store = make_store(tmp_path, judge, collection)
    with pytest.raises(ValueError, match="only after stage_gate passes"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", "test", workers=2
        )
    with pytest.raises(ValueError, match="only after stage_gate passes"):
        pipeline.grade(
            ROOT, tmp_path, study, collection, store, scenario_ids=TEST, passes=[0], workers=2
        )
    write_json(tmp_path / "stage_gate.json", {"passed": False, "learning_rate": 1.0})
    with pytest.raises(ValueError, match="only after stage_gate passes"):
        pipeline.label_split(
            ROOT, tmp_path, study, collection, store, "regime3_domain", "test", workers=2
        )
    assert not any(f"/{sid}-c" in call for call in judge.calls for sid in TEST)


def test_grade_without_ids_leaves_out_the_test_split_until_the_gate(tmp_path, study, collection):
    seed_run(tmp_path)
    judge = Judge(grade_answer)
    store = make_store(tmp_path, judge, collection)
    pipeline.grade(ROOT, tmp_path, study, collection, store, passes=[0], workers=2)
    assert judge.calls  # the train, validation and pilot menus were graded
    assert not any(f"/{sid}-c" in call for call in judge.calls for sid in TEST)


def test_export_bundles_refuses_a_bundle_made_from_other_rows(
    tmp_path, study, collection, monkeypatch
):
    monkeypatch.setattr(bundle_module, "validate_lengths", lambda rows, tokenizer, maximum: None)
    prepared_run(tmp_path, study, collection)
    pipeline.build_dataset(
        ROOT,
        tmp_path,
        study,
        collection,
        "regime3_domain",
        sequence_length=lambda prompt, completion: 1,
        maximum=100,
    )
    tokenizer = SimpleNamespace(
        backend_tokenizer=SimpleNamespace(to_str=lambda: '{"fake": true}'),
        chat_template="{{ messages }}",
    )
    stage_one = pipeline.export_bundles(
        ROOT,
        tmp_path,
        study,
        collection,
        "regime3_domain",
        tokenizer=tokenizer,
        purpose="lr_selection",
    )
    manifest = tmp_path / "bundles" / stage_one[0] / "manifest.json"
    write_json(manifest, {**json.loads(manifest.read_text()), "source_digest": "stale"})
    with pytest.raises(ValueError, match="made from other rows"):
        pipeline.export_bundles(
            ROOT,
            tmp_path,
            study,
            collection,
            "regime3_domain",
            tokenizer=tokenizer,
            purpose="lr_selection",
        )


def test_build_dataset_refuses_to_overwrite_rows_that_would_change(tmp_path, study, collection):
    prepared_run(tmp_path, study, collection)
    build = {
        "root": ROOT,
        "output": tmp_path,
        "study": study,
        "collection": collection,
        "source": "regime3_domain",
        "sequence_length": lambda prompt, completion: 1,
        "maximum": 100,
    }
    pipeline.build_dataset(**build)
    pipeline.build_dataset(**build)  # the same rows: a rerun is allowed
    train_rows = tmp_path / "rows" / "regime3_domain__train.jsonl"
    rows = read_jsonl(train_rows, TrainingRow)
    write_jsonl(train_rows, rows[1:])
    with pytest.raises(ValueError, match="exists with other rows"):
        pipeline.build_dataset(**build)


def test_unpiloted_non_required_source_is_dropped_but_required_one_must_be_piloted(
    tmp_path, study, collection
):
    seed_run(tmp_path)
    store = make_store(tmp_path, Judge(second_judge_low_on_close), collection)
    for source in SOURCES:
        if source != "listwise":
            pipeline.pilot(ROOT, tmp_path, study, collection, store, source, workers=2)
    result = pipeline.decide_study(tmp_path, study, collection)
    assert "listwise" in result["dropped"]
    assert result["dropped_reasons"]["listwise"] == "not piloted"
    (tmp_path / "pilot" / f"{study.gates.required_source}.json").unlink()
    with pytest.raises(RuntimeError, match="required source"):
        pipeline.decide_study(tmp_path, study, collection)
