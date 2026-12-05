import pytest

from redline_align.budget import BudgetExceeded, RequestBudget


def prices():
    return {"fixture/model": {"prompt": 1.0, "completion": 10.0}}


def payload():
    return {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 100,
    }


def test_budget_persists_unknown_costs_and_rejects_dispatch(tmp_path):
    path = tmp_path / "budget.sqlite3"
    budget = RequestBudget(path, limit_usd=0.004, max_attempts=10, prices=prices())
    budget.reserve("first", payload())
    budget.reconcile("first", None, status="timeout")
    reopened = RequestBudget(path, limit_usd=0.004, max_attempts=10, prices=prices())
    with pytest.raises(BudgetExceeded):
        reopened.reserve("second", payload())
    assert reopened.summary()["http_attempts"] == 1
    assert reopened.summary()["unsettled_attempts"] == 1


def test_budget_uses_actual_cost_and_never_exceeds_request_limit(tmp_path):
    budget = RequestBudget(
        tmp_path / "budget.sqlite3", limit_usd=0.01, max_attempts=1, prices=prices()
    )
    budget.reserve("first", payload())
    budget.reconcile("first", {"usage": {"cost": 0.0001}}, status="ok")
    assert budget.summary()["reported_cost_usd"] == 0.0001
    with pytest.raises(BudgetExceeded):
        budget.reserve("second", payload())
    with pytest.raises(BudgetExceeded):
        budget.reserve("first", payload())


def test_budget_limits_cannot_silently_change_on_resume(tmp_path):
    path = tmp_path / "budget.sqlite3"
    RequestBudget(path, limit_usd=1, max_attempts=10, prices=prices())
    with pytest.raises(ValueError, match="settings changed"):
        RequestBudget(path, limit_usd=2, max_attempts=10, prices=prices())


def test_concurrent_budget_reservations_do_not_overdispatch(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    budget = RequestBudget(
        tmp_path / "budget.sqlite3", limit_usd=1, max_attempts=1, prices=prices()
    )

    def reserve(i):
        try:
            budget.reserve(str(i), payload())
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(8))) == 1
    assert budget.summary()["http_attempts"] == 1
