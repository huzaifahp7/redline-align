"""Render fictional briefs from one validated set of actors, clocks, and terms.

These checks establish structural consistency. An independent scenario audit
checks coherence and feasibility after each brief is rendered.
"""

import json
from decimal import Decimal
from pathlib import Path
from string import Formatter
from typing import Literal

from pydantic import Field, model_validator

from redline_align.schemas import Constraint, IssueFamily, Record, Scenario, Text


class Party(Record):
    """Name one fictional participant and its role in the transaction."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: Text
    role: Literal["supplier", "customer"]


class Event(Record):
    """Define an event that can trigger a contractual duty or clock."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    description: Text


class Clock(Record):
    """Define a duration, time unit and triggering event."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    amount: int = Field(gt=0, strict=True)
    unit: Literal["calendar days", "business days", "hours", "business hours"]
    trigger: Text
    relation: Literal["before", "after"] = "after"


class Bound(Record):
    """Specify an allowed quantitative limit for a contractual term."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    unit: Text
    minimum: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)
    maximum: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def ordered(self) -> "Bound":
        if self.minimum is None and self.maximum is None:
            raise ValueError("A bound requires a minimum or maximum")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("A minimum cannot exceed its maximum")
        return self

    def render(self) -> str:
        if self.minimum is None:
            return f"no more than {self.maximum} {self.unit}"
        if self.maximum is None:
            return f"at least {self.minimum} {self.unit}"
        return f"between {self.minimum} and {self.maximum} {self.unit}, inclusive"


class NegotiableChoice(Record):
    """List permissible alternatives for the open commercial decision."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    description: Text
    options: list[Text] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def distinct(self) -> "NegotiableChoice":
        normalized = [" ".join(option.lower().split()) for option in self.options]
        if len(set(normalized)) != len(normalized):
            raise ValueError("Negotiable alternatives must be distinct")
        return self


class Rule(Record):
    """Bind a mandatory duty to the declared parties, events and limits."""

    id: Text
    obligors: list[Text] = Field(min_length=1)
    beneficiaries: list[Text] = Field(min_length=1)
    template: Text
    exception_to: list[Text] = Field(default_factory=list)


class ScenarioSpec(Record):
    """Validate a canonical scenario specification before rendering its brief."""

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    issue_family: IssueFamily
    parties: list[Party] = Field(min_length=2, max_length=2)
    represented_party: Text
    background: list[Text] = Field(min_length=1)
    original_clause: Text
    counterparty_edit: Text
    history: str
    negotiation_stage: Text
    events: list[Event] = Field(default_factory=list)
    clocks: list[Clock] = Field(default_factory=list)
    bounds: list[Bound] = Field(default_factory=list)
    choices: list[NegotiableChoice] = Field(min_length=1)
    rules: list[Rule] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def references_and_precedence(self) -> "ScenarioSpec":
        literals = [
            *[party.name for party in self.parties],
            *[event.description for event in self.events],
            *[bound.unit for bound in self.bounds],
            *[choice.description for choice in self.choices],
            *[option for choice in self.choices for option in choice.options],
        ]
        if any("{" in text or "}" in text for text in literals):
            raise ValueError(
                "Declarations and choice options must be literal, without placeholders"
            )
        objects = [*self.parties, *self.events, *self.clocks, *self.bounds, *self.choices]
        names = [item.id for item in objects]
        if len(set(names)) != len(names):
            raise ValueError("All actor/event/clock/bound/choice IDs must be unique")
        parties = {p.id for p in self.parties}
        if {p.role for p in self.parties} != {"supplier", "customer"}:
            raise ValueError("Declare one supplier and one customer")
        if self.represented_party not in parties:
            raise ValueError("Represented party must reference a declared actor")
        events = {event.id for event in self.events}
        if any(clock.trigger not in events for clock in self.clocks):
            raise ValueError("Every clock must reference a declared triggering event")
        rules = {rule.id: rule for rule in self.rules}
        if len(rules) != len(self.rules):
            raise ValueError("Rule IDs must be unique")
        for rule in self.rules:
            if not set(rule.obligors + rule.beneficiaries) <= parties:
                raise ValueError("Every rule needs declared duty holders and beneficiaries")
            if len(set(rule.exception_to)) != len(rule.exception_to):
                raise ValueError("Duplicate precedence references")
            if not set(rule.exception_to) <= set(rules):
                raise ValueError("Exception precedence must reference existing rules")
        visited, active = set(), set()

        def visit(rule_id: str) -> None:
            if rule_id in active:
                raise ValueError("Exception precedence cannot contain a cycle")
            if rule_id in visited:
                return
            active.add(rule_id)
            for parent in rules[rule_id].exception_to:
                visit(parent)
            active.remove(rule_id)
            visited.add(rule_id)

        for rule_id in rules:
            visit(rule_id)
        templates = [
            *self.background,
            self.original_clause,
            self.counterparty_edit,
            self.history,
            *[rule.template for rule in self.rules],
        ]
        for template in templates:
            for _, field, format_spec, conversion in Formatter().parse(template):
                if field is not None and (
                    field not in names or format_spec or conversion is not None
                ):
                    raise ValueError("Templates allow only declared plain placeholder names")
        return self

    def render(self, scenario_id: str) -> Scenario:
        """Substitute canonical definitions without generating new binding facts."""
        values = {party.id: party.name for party in self.parties}
        values.update({event.id: event.description for event in self.events})
        values.update({bound.id: bound.render() for bound in self.bounds})
        values.update(
            {
                clock.id: f"{clock.amount} {clock.unit} {clock.relation} {values[clock.trigger]}"
                for clock in self.clocks
            }
        )
        values.update({choice.id: " or ".join(choice.options) for choice in self.choices})

        def fill(template: str) -> str:
            return template.format_map(values)

        rules = []
        for rule in self.rules:
            holders = ", ".join(values[p] for p in rule.obligors)
            beneficiaries = ", ".join(values[p] for p in rule.beneficiaries)
            precedence = (
                f" Within its stated scope this rule overrides {', '.join(rule.exception_to)}."
                if rule.exception_to
                else ""
            )
            rules.append(
                Constraint(
                    id=rule.id,
                    text=(
                        f"Duty holder(s): {holders}. Beneficiary/beneficiaries: {beneficiaries}. "
                        f"{fill(rule.template)}{precedence}"
                    ),
                )
            )
        facts = [
            "Fictional transaction. "
            + "; ".join(f"{p.name} is the {p.role}" for p in self.parties)
            + ".",
            *[fill(text) for text in self.background],
            "The hard constraints are mandatory. The starting clause and counterparty edit "
            "are negotiable proposals.",
            "Open commercial choices, subject to every hard constraint: "
            + "; ".join(f"{c.description}: {values[c.id]}" for c in self.choices)
            + ". A revision may select one allowed alternative; there is no preferred answer.",
        ]
        return Scenario(
            id=scenario_id,
            transaction_id=scenario_id,
            duplicate_group=scenario_id,
            issue_family=self.issue_family,
            represented_party=values[self.represented_party],
            original_clause=fill(self.original_clause),
            counterparty_edit=fill(self.counterparty_edit),
            deal_facts=" ".join(facts),
            history=fill(self.history),
            negotiation_stage=self.negotiation_stage,
            hard_constraints=rules,
        )


def load_specifications(path: Path) -> list[ScenarioSpec]:
    """Read an explicit specification list and reject duplicate scenario identifiers."""
    data = json.loads(path.read_text())
    if not isinstance(data, list):
        raise ValueError("Scenario specification file must contain a JSON list")
    specs = [ScenarioSpec.model_validate(item) for item in data]
    if len({spec.id for spec in specs}) != len(specs):
        raise ValueError("Scenario specification IDs must be unique")
    return specs
