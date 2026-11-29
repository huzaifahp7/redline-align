"""Centralized templates keep profile exposure explicit and testable."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from redline_align.artifacts import canonical_json
from redline_align.schemas import Scenario


def render_prompt(directory: Path, name: str, **values: object) -> str:
    """Fail on missing template variables instead of silently dropping context."""
    env = Environment(
        loader=FileSystemLoader(directory), undefined=StrictUndefined, autoescape=False
    )
    env.filters["json"] = canonical_json
    return env.get_template(name).render(**values).strip()


def context_payload(scenario: Scenario) -> dict:
    """Expose substantive facts without IDs that could reveal a partition."""
    return scenario.model_dump(exclude={"id", "transaction_id", "duplicate_group"})
