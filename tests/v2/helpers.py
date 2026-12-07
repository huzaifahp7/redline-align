"""Test-only placeholders for undecided [OPEN] values; shipped code never imports this."""

from redline_align.v2.config import V2Study


def decided(study: V2Study) -> V2Study:
    """Return a copy with placeholder answers for the [OPEN] items."""
    regimes = study.regimes.model_copy(update={"invalid_clauses": "exclude"})
    return V2Study.model_validate(study.model_copy(update={"regimes": regimes}).model_dump())


def decided_collection(collection: dict) -> dict:
    """Return a copy in which the undecided training judges have model ids and prices."""
    models = {"training_judge_b": "test/second-judge", "training_judge_c": "test/third-judge"}
    price = collection["price_limits"]["openai/gpt-6.1-sol"]
    return {
        **collection,
        "roles": {**collection["roles"], **models},
        "price_limits": {**collection["price_limits"], **dict.fromkeys(models.values(), price)},
    }


def with_regime(study: V2Study, name: str, **rules: str) -> V2Study:
    """Return a copy in which one regime's dimension or validity rules are replaced."""
    regime = getattr(study.regimes, name).model_copy(update=rules)
    regimes = study.regimes.model_copy(update={name: regime})
    return V2Study.model_validate(study.model_copy(update={"regimes": regimes}).model_dump())
