"""Durable request reservations, including ambiguous and retried provider calls."""

import math
import sqlite3
from pathlib import Path

from redline_align.artifacts import canonical_json


class BudgetExceeded(RuntimeError):
    """The next call would exceed the run's monetary or request allowance."""


class RequestBudget:
    """Reserve each request's maximum cost before sending it.

    The token bound uses UTF-8 payload bytes plus framing slack, and output-token
    limits plus slack. Provider price ceilings must also be applied by the client.
    Unknown charges retain the reservation. Provider billing determines the actual cost.
    """

    def __init__(self, path: Path, *, limit_usd: float, max_attempts: int, prices: dict):
        if not math.isfinite(limit_usd) or limit_usd <= 0 or max_attempts < 1:
            raise ValueError("Budget and attempt limit must be positive")
        for price in prices.values():
            if set(price) != {"prompt", "completion"} or any(
                not math.isfinite(float(p)) or p < 0 for p in price.values()
            ):
                raise ValueError("Provide finite nonnegative prompt/completion price ceilings")
        self.path, self.prices = path, prices
        self.limit_usd, self.max_attempts = limit_usd, max_attempts
        path.parent.mkdir(parents=True, exist_ok=True)
        settings = canonical_json({"limit": limit_usd, "attempts": max_attempts, "prices": prices})
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS attempts "
                "(id TEXT PRIMARY KEY, reserved REAL, actual REAL, status TEXT)"
            )
            db.execute("INSERT OR IGNORE INTO settings VALUES (1, ?)", (settings,))
            if db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0] != settings:
                raise ValueError("Budget settings changed; resume with the original configuration")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=30)

    def max_price(self, model: str) -> dict:
        if model not in self.prices:
            raise ValueError(f"No price ceiling declared for {model}")
        return {**self.prices[model], "request": 0}

    def reserve(self, attempt_id: str, payload: dict) -> None:
        """Reserve a unique attempt atomically."""
        price = self.max_price(payload["model"])
        max_tokens = payload.get("max_tokens")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("Budgeted requests require an explicit positive max_tokens")
        input_bound = len(canonical_json(payload["messages"]).encode("utf-8")) + 2048
        amount = (input_bound * price["prompt"] + (max_tokens + 64) * price["completion"]) / 1e6
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM attempts WHERE id=?", (attempt_id,)).fetchone():
                raise BudgetExceeded(
                    "Attempt already reserved; reconcile interrupted request first"
                )
            # Keep the reservation when the provider has not reported the actual cost.
            count, charged = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(COALESCE(actual, reserved)), 0) FROM attempts"
            ).fetchone()
            if count >= self.max_attempts or charged + amount > self.limit_usd:
                raise BudgetExceeded("Pilot request or cost allowance reached before dispatch")
            db.execute("INSERT INTO attempts VALUES (?, ?, NULL, 'reserved')", (attempt_id, amount))

    def reconcile(self, attempt_id: str, raw: dict | None, *, status: str) -> None:
        """Use provider-reported cost when available, otherwise keep the reservation."""
        usage = raw.get("usage") if isinstance(raw, dict) else None
        value = usage.get("cost") if isinstance(usage, dict) else None
        actual = None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if math.isfinite(value) and value >= 0:
                actual = float(value)
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE attempts SET actual=?, status=? WHERE id=?", (actual, status, attempt_id)
            )
            if cursor.rowcount != 1:
                raise ValueError("Attempt has no budget reservation")

    def summary(self) -> dict:
        with self._connect() as db:
            rows = db.execute("SELECT reserved, actual, status FROM attempts").fetchall()
        return {
            "limit_usd": self.limit_usd,
            "max_http_attempts": self.max_attempts,
            "http_attempts": len(rows),
            "reported_cost_usd": sum(r[1] for r in rows if r[1] is not None),
            "unsettled_reservations_usd": sum(r[0] for r in rows if r[1] is None),
            "accounted_cost_usd": sum(r[1] if r[1] is not None else r[0] for r in rows),
            "unsettled_attempts": sum(r[1] is None for r in rows),
        }
