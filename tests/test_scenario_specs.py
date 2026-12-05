import copy
import json

import pytest
from pydantic import ValidationError

from redline_align.data.scenario_specs import ScenarioSpec, load_specifications


@pytest.fixture
def specification(root):
    return json.loads((root / "data/fixtures/scenario_specs.json").read_text())[1]


def test_structured_briefs_share_values_and_preserve_actor_roles(root):
    specs = load_specifications(root / "data/fixtures/scenario_specs.json")
    assert len(specs) == 12
    assert {s.issue_family for s in specs} == {
        "liability",
        "termination",
        "confidentiality",
        "payment",
    }
    original = specs[1]
    rendered = original.render("pilot-test-liability-02")
    assert rendered.represented_party == "Cedar Design Cooperative"
    assert "30 calendar days after Supplier receives" in rendered.hard_constraints[2].text
    modified = original.model_dump(mode="json")
    modified["clocks"][0]["amount"] = 45
    updated = ScenarioSpec.model_validate(modified).render(rendered.id)
    assert "45 calendar days after Supplier receives" in updated.hard_constraints[2].text
    assert "30 calendar days after Supplier receives" not in updated.hard_constraints[2].text
    assert rendered.hard_constraints[0].text.startswith("Duty holder(s): LedgerBridge Software.")


def test_clock_direction_is_explicit_and_legacy_rendering_is_unchanged(specification):
    original = ScenarioSpec.model_validate(specification)
    legacy = original.render("legacy-clock")
    explicit = copy.deepcopy(specification)
    for clock in explicit["clocks"]:
        clock["relation"] = "after"
    assert ScenarioSpec.model_validate(explicit).render("legacy-clock") == legacy
    explicit["clocks"][0]["relation"] = "before"
    before = ScenarioSpec.model_validate(explicit).render("before-clock")
    assert "30 calendar days before Supplier receives" in before.hard_constraints[2].text
    assert "30 calendar days after Supplier receives" not in before.hard_constraints[2].text
    explicit["clocks"][0]["relation"] = "around"
    with pytest.raises(ValidationError):
        ScenarioSpec.model_validate(explicit)


@pytest.mark.parametrize(
    "defect", ["actor", "trigger", "placeholder", "attribute", "bound", "cycle"]
)
def test_spec_rejects_broken_references_and_inconsistent_bounds(specification, defect):
    spec = copy.deepcopy(specification)
    if defect == "actor":
        spec["rules"][0]["obligors"] = ["unknown"]
    elif defect == "trigger":
        spec["clocks"][0]["trigger"] = "missing_event"
    elif defect == "placeholder":
        spec["rules"][0]["template"] += " {missing_cap}"
    elif defect == "attribute":
        spec["rules"][0]["template"] += " {supplier.__class__}"
    elif defect == "bound":
        spec["bounds"][0]["minimum"] = 30000
    else:
        spec["rules"][0]["exception_to"] = ["HC-02"]
        spec["rules"][1]["exception_to"] = ["HC-01"]
    with pytest.raises(ValidationError):
        ScenarioSpec.model_validate(spec)


def test_spec_preserves_explicit_exception_scope_and_nested_upper_bounds(specification):
    spec = copy.deepcopy(specification)
    spec["rules"][1]["exception_to"] = ["HC-01"]
    spec["bounds"].extend(
        [
            {"id": "outer_deadline", "maximum": 45, "unit": "days"},
            {"id": "inner_deadline", "maximum": 30, "unit": "days"},
        ]
    )
    rendered = ScenarioSpec.model_validate(spec).render("pilot-test-case")
    assert "Within its stated scope this rule overrides HC-01." in rendered.hard_constraints[1].text


def test_spec_rejects_duplicates_in_declared_choices(specification):
    spec = copy.deepcopy(specification)
    spec["choices"][0]["options"] = ["USD 5000", " usd  5000 "]
    with pytest.raises(ValidationError):
        ScenarioSpec.model_validate(spec)


def test_choice_options_cannot_leak_unexpanded_placeholders(specification):
    specification["choices"][0]["options"][0] = "payment within {undeclared_clock}"
    with pytest.raises(ValidationError, match="literal"):
        ScenarioSpec.model_validate(specification)
