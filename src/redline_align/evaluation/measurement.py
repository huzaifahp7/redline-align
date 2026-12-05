"""Descriptive comparisons of ordinal grades and direct, both-valid rankings."""

from collections import Counter
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from redline_align.data.preferences import weighted_score
from redline_align.schemas import ConstraintCheck, ProfileId, Provenance, Record, Text


class CandidateValidity(Record):
    """Represent the direct-ranking judge's validity assessment of a candidate."""

    constraint_checks: list[ConstraintCheck] = Field(min_length=2)
    factual_support: bool
    well_formed: bool

    @model_validator(mode="after")
    def unique_constraints(self):
        ids = [c.constraint_id for c in self.constraint_checks]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate constraint checks")
        return self

    @property
    def valid(self):
        return (
            self.factual_support
            and self.well_formed
            and all(c.status == "pass" for c in self.constraint_checks)
        )


class DirectRanking(Record):
    """Store a direct profile preference with order and repeat identity."""

    id: Text
    scenario_id: Text
    profile: ProfileId
    repeat: Literal[1, 2]
    order: Literal["original", "reversed"]
    candidates: dict[str, CandidateValidity]
    winner: Literal["A", "B", "TIE", "SKIP"]
    evidence: Text
    provenance: Provenance

    @model_validator(mode="after")
    def ranking_eligibility(self):
        if set(self.candidates) != {"A", "B"}:
            raise ValueError("Exactly candidates A and B are required")
        eligible = all(c.valid for c in self.candidates.values())
        if (self.winner == "SKIP") == eligible:
            raise ValueError("Rank only both-valid pairs; otherwise use SKIP")
        return self

    def canonical(self):
        """Map displayed labels back to frozen packet labels, including validity."""
        mapping = {"A": "B", "B": "A"} if self.order == "reversed" else {"A": "A", "B": "B"}
        return {
            "winner": mapping.get(self.winner, self.winner),
            "validity": {mapping[label]: check.valid for label, check in self.candidates.items()},
            "checks": {
                mapping[label]: check.model_dump() for label, check in self.candidates.items()
            },
        }


def stable_direction(values):
    """Return a direction only when the repeated observations agree."""

    if len(values) != 4 or "MISSING" in values:
        return "MISSING"
    return values[0] if len(set(values)) == 1 else "MIXED"


def measurement_report(slots, pairs, assessments, rankings, study):
    """Report original labels with separate skipped and missing counts."""
    scores = {a.id: a for a in assessments}
    direct = {(a.scenario_id, a.profile, a.repeat, a.order): a for a in rankings}
    if len(scores) != len(assessments) or len(direct) != len(rankings):
        raise ValueError("Repeated assessment identities")
    paired = {p["scenario_id"]: p for p in pairs}
    cases, order_checks, repeat_checks = [], [], []
    for slot in slots:
        sid = slot["scenario_id"]
        case = {**slot, "rating_passes": [], "direct": {}}
        pair = paired.get(sid)
        for repeat in (1, 2):
            aa = (
                {
                    label: scores.get(f"{cid}-pass-{repeat}")
                    for label, cid in pair["candidate_ids"].items()
                }
                if pair
                else {}
            )
            complete = len(aa) == 2 and all(a is not None for a in aa.values())
            valid = complete and all(a.valid for a in aa.values())
            grades_equal = complete and aa["A"].scores == aa["B"].scores
            row = {
                "repeat": repeat,
                "complete": complete,
                "both_valid": valid,
                "identical_grades": grades_equal,
                "validity": {k: v.valid if v else None for k, v in aa.items()},
                "grades": {k: v.scores.model_dump() if v else None for k, v in aa.items()},
                "directions": {},
                "margins": {},
            }
            for profile, obj in study.profiles.items():
                delta = (
                    weighted_score(aa["A"], obj) - weighted_score(aa["B"], obj) if valid else None
                )
                row["directions"][profile] = (
                    "MISSING"
                    if not complete
                    else "SKIP"
                    if not valid
                    else "A"
                    if delta > 0
                    else "B"
                    if delta < 0
                    else "TIE"
                )
                row["margins"][profile] = {
                    "absolute_gap": str(abs(delta)) if delta is not None else None,
                    "strictly_above": {
                        str(m): valid and abs(delta) > Decimal(str(m))
                        for m in study.preferences.margin_options
                    },
                }
            case["rating_passes"].append(row)
        method_validity_difference = False
        profile_validity_difference = False
        for profile in study.profiles:
            cells = []
            for repeat in (1, 2):
                for order in ("original", "reversed"):
                    item = direct.get((sid, profile, repeat, order))
                    cell = {"repeat": repeat, "order": order, "winner": "MISSING", "validity": None}
                    if item:
                        cell.update(item.canonical(), assessment_id=item.id)
                        rate = case["rating_passes"][repeat - 1]
                        if rate["complete"] and cell["validity"] != rate["validity"]:
                            method_validity_difference = True
                    cells.append(cell)
            case["direct"][profile] = {
                "cells": cells,
                "stable_direction": stable_direction([c["winner"] for c in cells]),
            }
            for index_a, index_b, target in (
                (0, 1, order_checks),
                (2, 3, order_checks),
                (0, 2, repeat_checks),
                (1, 3, repeat_checks),
            ):
                a, b = cells[index_a], cells[index_b]
                if "MISSING" not in (a["winner"], b["winner"]):
                    target.append(
                        {
                            "scenario_id": sid,
                            "profile": profile,
                            "same_direction": a["winner"] == b["winner"],
                            "both_rankable": all(c["winner"] in {"A", "B", "TIE"} for c in (a, b)),
                            "same_validity": a["validity"] == b["validity"],
                        }
                    )
        for repeat in (1, 2):
            for order in ("original", "reversed"):
                aa = [direct.get((sid, profile, repeat, order)) for profile in study.profiles]
                if all(aa) and aa[0].canonical()["validity"] != aa[1].canonical()["validity"]:
                    profile_validity_difference = True
        directions = [case["direct"][p]["stable_direction"] for p in ("protect", "close")]
        case["stable_direct_reversal"] = set(directions) == {"A", "B"}
        case["stable_direct_preference_any_profile"] = any(d in {"A", "B"} for d in directions)
        case["both_valid_identical_grades_both_passes"] = all(
            r["both_valid"] and r["identical_grades"] for r in case["rating_passes"]
        )
        case["validity_differs_between_methods"] = method_validity_difference
        case["direct_validity_differs_between_profiles"] = profile_validity_difference
        cases.append(case)
    tied = [c for c in cases if c["both_valid_identical_grades_both_passes"]]

    def agreement(rows):
        rankable = [r for r in rows if r["both_rankable"]]
        return {
            "complete_comparisons": len(rows),
            "matching_outcomes_including_skip": sum(r["same_direction"] for r in rows),
            "matching_validity": sum(r["same_validity"] for r in rows),
            "both_rankable_comparisons": len(rankable),
            "matching_rankable_directions": sum(r["same_direction"] for r in rankable),
            "unit_warning": "Repeated comparisons are grouped within their source cases.",
        }

    return {
        "excluded_from_study": True,
        "planned_cases": len(slots),
        "complete_candidate_pairs": len(pairs),
        "assessments": len(assessments),
        "direct_judgments": len(rankings),
        "slot_dispositions": dict(Counter(s["disposition"] for s in slots)),
        "both_valid_rating_cases_both_passes": sum(
            all(r["both_valid"] for r in c["rating_passes"]) for c in cases
        ),
        "complete_direct_grid_cases": sum(
            all(x["winner"] != "MISSING" for p in c["direct"].values() for x in p["cells"])
            for c in cases
        ),
        "stable_direct_reversal_cases": sum(c["stable_direct_reversal"] for c in cases),
        "stable_direct_rankable_both_profiles_cases": sum(
            all(p["stable_direction"] in {"A", "B", "TIE"} for p in c["direct"].values())
            for c in cases
        ),
        "grade_tied_valid_cases_both_passes": len(tied),
        "grade_tied_cases_with_stable_direct_preference": sum(
            c["stable_direct_preference_any_profile"] for c in tied
        ),
        "grade_tied_cases_with_stable_direct_reversal": sum(
            c["stable_direct_reversal"] for c in tied
        ),
        "cases_with_method_validity_disagreement": sum(
            c["validity_differs_between_methods"] for c in cases
        ),
        "cases_with_direct_profile_validity_disagreement": sum(
            c["direct_validity_differs_between_profiles"] for c in cases
        ),
        "order_agreement": agreement(order_checks),
        "repeat_agreement": agreement(repeat_checks),
        "cases": cases,
    }
