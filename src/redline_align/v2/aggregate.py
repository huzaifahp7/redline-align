"""Combine the judges per candidate under a regime's min/max/mean/median rules (DESIGN 6, 11)."""

from collections import defaultdict
from statistics import mean, median

from redline_align.v2.config import DIMENSIONS, V2Study
from redline_align.v2.schemas import Aggregated, JudgeAssessment

_COMBINE = {"min": min, "max": max, "mean": mean, "median": median}
_VALIDITY = {
    "min": all,
    "max": any,
    # [GUESS] median validity is a strict majority: with an even number of judges a tie is invalid
    "median": lambda flags: sum(flags) * 2 > len(flags),
}


def _grade(assessment, dimension: str) -> float:
    """One judge's grade; legal correctness is client protection times that judge's validity."""
    value = getattr(assessment.scores, dimension)
    if dimension == "client_protection":
        return value if assessment.valid else 0
    return value


def combine(
    assessments: list[JudgeAssessment],
    study: V2Study,
    regime: str,
    judges: list[str],
    candidate_ids: list[str],
    scenario_of: dict[str, str],
    pass_index: int = 0,
    *,
    rule: dict[str, str] | None = None,
) -> tuple[list[Aggregated], list[str]]:
    """Return (aggregated, incomplete ids); a candidate lacking any required judge is incomplete."""
    rule = study.resolved_regime(regime) if rule is None else rule
    if not judges:
        raise ValueError("combine() needs at least one judge")
    known = set(candidate_ids)
    seen = {(ja.assessment.candidate_id, ja.judge, ja.pass_index) for ja in assessments}
    if len(seen) != len(assessments):
        raise ValueError("Duplicate (candidate, judge, pass) assessment")
    for ja in assessments:
        if ja.judge not in judges:
            raise ValueError(f"Assessment from judge {ja.judge!r}, which is not a required judge")
        if ja.assessment.candidate_id not in known:
            raise ValueError(f"Assessment for {ja.assessment.candidate_id!r}, not a candidate")

    at_pass: dict[str, dict[str, JudgeAssessment]] = defaultdict(dict)
    for ja in assessments:
        if ja.pass_index == pass_index:
            at_pass[ja.assessment.candidate_id][ja.judge] = ja.assessment

    aggregated, incomplete = [], []
    for cid in sorted(known):
        found = at_pass.get(cid, {})
        if any(judge not in found for judge in judges):
            incomplete.append(cid)
            continue
        chosen = [found[judge] for judge in judges]
        valid = _VALIDITY[rule["validity"]]([a.valid for a in chosen])
        scores = {d: float(_COMBINE[rule[d]]([_grade(a, d) for a in chosen])) for d in DIMENSIONS}
        aggregated.append(
            Aggregated(
                candidate_id=cid,
                scenario_id=scenario_of[cid],
                regime=regime,
                pass_index=pass_index,
                valid=valid,
                scores=scores,
            )
        )
    return aggregated, incomplete
