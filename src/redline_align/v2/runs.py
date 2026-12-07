"""The training matrix, rate and beta selection, and one-step escalation (DESIGN section 7)."""

from redline_align.v2.config import REGIMES, V2Study
from redline_align.v2.schemas import RunSpec, Source

ESCALATION = "__esc_lr"


def run_matrix(
    study: V2Study, *, listwise_reference: bool = False, sources: list[Source] | None = None
) -> list[RunSpec]:
    """The 27 runs of DESIGN section 7 (31 with the listwise reference); run ids are unique.

    The conditional sweep is stage_one (learning rate x beta); the pooled sweep keeps the
    learning-rate grid only and is run at the beta selected for the conditional arm (beta None here;
    with_rates applies it) [GUESS].

    With sources, main runs are built only for the listed sources; the sources must include
    gates.required_source, which carries the rate selection, the shuffled and the no-reversal runs.
    """
    training = study.training
    required = study.gates.required_source
    if sources is not None and required not in sources:
        raise ValueError(f"sources must include the required source {required!r}")
    wanted: list[Source] = [
        source for source in (*REGIMES, "listwise") if sources is None or source in sources
    ]
    runs = stage_one(study) + [
        _run(required, "pooled", training.lr_selection_seed, "lr_selection", lr)
        for lr in training.lr_grid
    ]
    runs += [
        _run(source, arm, seed, "main")
        for source in REGIMES
        if source in wanted
        for arm in ("conditional", "pooled")
        for seed in training.seeds
    ]
    runs += [_run(required, "shuffled", seed, "shuffled_control") for seed in training.seeds]
    runs.append(_run(required, "conditional_no_reversal", training.seeds[0], "no_reversal_control"))
    if listwise_reference and "listwise" in wanted:
        runs += [
            _run("listwise", arm, seed, "main")
            for arm in ("conditional", "pooled")
            for seed in training.seeds
        ]
    return runs


def stage_one(study: V2Study) -> list[RunSpec]:
    """The conditional lr_selection runs over every (learning rate, beta) pair: the first stage.

    Each run carries its beta explicitly; the grid's first beta (the training.yaml value) keeps
    the id that a run without a beta suffix had before betas were swept.
    """
    default = study.training.beta_grid[0]
    return [
        _run(
            study.gates.required_source,
            "conditional",
            study.training.lr_selection_seed,
            "lr_selection",
            lr,
            beta,
            default_beta=default,
        )
        for lr in study.training.lr_grid
        for beta in study.training.beta_grid
    ]


def stage_one_ranking(metrics: dict[str, dict], study: V2Study) -> list[RunSpec]:
    """Stage-one runs ordered by reversal reward accuracy, then reward accuracy, rate, then beta.

    metrics maps run id to that run's validation_reward dict (reward_accuracy's output). A run
    with no reversal rows ranks after every run that has them.
    """
    runs = stage_one(study)
    missing = [run.run_id for run in runs if run.run_id not in metrics]
    if missing:
        raise ValueError(f"no validation reward for {missing}")

    def key(run: RunSpec) -> tuple[float, float, float, float]:
        reward = metrics[run.run_id]
        reversal = reward["reversal_accuracy"]
        return (
            -(reversal if reversal is not None else -1.0),
            -reward["accuracy"],
            run.learning_rate,
            -run.beta,
        )

    return sorted(runs, key=key)


def with_rates(
    runs: list[RunSpec], selected: dict[str, float], beta: float | None = None
) -> list[RunSpec]:
    """Fill the None learning rates and, given a selected beta, the None betas [GUESS].

    Controls reuse the conditional rate [GUESS]. Run ids keep their rate-free form: the selected
    beta is recorded on the run and in its bundle, as the rate is.
    """
    out = []
    for run in runs:
        update = {}
        if run.learning_rate is None:
            key = run.arm if run.arm in ("conditional", "pooled") else "conditional"
            if key not in selected:
                raise ValueError(f"no selected learning rate for arm {key!r}")
            update["learning_rate"] = selected[key]
        if beta is not None and run.beta is None:
            update["beta"] = beta
        out.append(run.model_copy(update=update) if update else run)
    return out


def escalated(run: RunSpec, study: V2Study) -> RunSpec | None:
    """The same run at the next grid rate under an __esc_lr id; None at the top of the grid."""
    if run.learning_rate is None:
        raise ValueError(f"run {run.run_id!r} has no learning rate to escalate")
    if ESCALATION in run.run_id:
        raise ValueError(f"run {run.run_id!r} is already an escalation")
    grid = study.training.lr_grid
    index = grid.index(run.learning_rate)
    if index + 1 == len(grid):
        return None
    lr = grid[index + 1]
    return run.model_copy(update={"run_id": f"{run.run_id}{ESCALATION}{lr:g}", "learning_rate": lr})


def resolve(run_id: str, study: V2Study, selected: dict[str, float] | None) -> RunSpec:
    """The matrix run (listwise reference included) with its rate, or its valid escalation."""
    base_id, marker, _ = run_id.partition(ESCALATION)
    matches = [run for run in run_matrix(study, listwise_reference=True) if run.run_id == base_id]
    if not matches:
        raise ValueError(f"unknown run id {base_id!r}")
    run = matches[0]
    if run.learning_rate is None:
        if selected is None:
            raise ValueError(f"run {base_id!r} needs selected learning rates")
        run = with_rates([run], selected)[0]
    if not marker:
        return run
    esc = escalated(run, study)
    if esc is None or esc.run_id != run_id:
        raise ValueError(f"{run_id!r} is not the valid escalation of {base_id!r}")
    return esc


def _run(
    source: Source,
    arm: str,
    seed: int,
    purpose: str,
    learning_rate: float | None = None,
    beta: float | None = None,
    *,
    default_beta: float | None = None,
) -> RunSpec:
    suffix = f"__lr{learning_rate:g}" if purpose == "lr_selection" else ""
    if beta is not None and beta != default_beta:
        suffix += f"__beta{beta:g}"
    return RunSpec(
        run_id=f"{source}__{arm}__seed{seed}{suffix}",
        source=source,
        arm=arm,
        seed=seed,
        learning_rate=learning_rate,
        purpose=purpose,
        beta=beta,
    )
