"""Qualitative dimensions of the unified Spec planning review."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class SpecDimensionJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    score: Annotated[int, Field(ge=0, le=100)]
    justification: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=600)]


class SpecQualitativeAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confidence: SpecDimensionJudgment
    clarity: SpecDimensionJudgment
    assertiveness: SpecDimensionJudgment
    decidability: SpecDimensionJudgment
    completeness: SpecDimensionJudgment
    ambiguity: SpecDimensionJudgment


def spec_qualitative_thresholds(settings: dict, *, planning_threshold: int | None) -> dict[str, int]:
    board_completeness = settings.get("min_spec_planning_completeness", settings.get("validation_threshold_global", 70))
    return {
        "confidence": int(settings.get("min_spec_confidence", 70)),
        "clarity": int(settings.get("min_spec_clarity", 80)),
        "assertiveness": int(settings.get("min_spec_assertiveness", 80)),
        "decidability": int(settings.get("min_spec_decidability", 80)),
        "completeness": int(planning_threshold if planning_threshold is not None else board_completeness),
        "ambiguity": int(settings.get("max_spec_ambiguity", 30)),
    }


def failing_spec_dimensions(assessment: dict, thresholds: dict[str, int]) -> list[str]:
    return [
        metric for metric, limit in thresholds.items()
        if (assessment[metric]["score"] > limit if metric == "ambiguity" else assessment[metric]["score"] < limit)
    ]


_REMEDIATION = {
    "confidence": "Check the sections, links and scenarios cited in the justification. Obtain the missing evidence or record what remains unverified before reassessing.",
    "clarity": "Rewrite the cited passage so the actor, trigger, expected result and applicable exceptions are explicit.",
    "assertiveness": "Give the cited outcome a measurable pass condition. Add the applicable units, limit or tolerance to its acceptance criterion and verify it in a scenario.",
    "decidability": "Record the missing decision or the constraints and decision rule an implementer can apply. Ask a focused question if a product choice remains open.",
    "completeness": "Trace the uncovered behavior to its requirement, responsible Task and verification scenario. Repair the missing path and cover the relevant failure cases.",
    "ambiguity": "Compare the competing readings in the justification. Clarify the intended behavior in the cited items and update their criteria and scenarios to verify that interpretation.",
}


def describe_spec_qualitative_review(
    assessment: dict | None, thresholds: dict[str, int], *, current: bool,
) -> dict:
    failing = failing_spec_dimensions(assessment, thresholds) if current and assessment else []
    results = []
    if current and assessment:
        for dimension, threshold in thresholds.items():
            judgment = assessment[dimension]
            failed = dimension in failing
            comparison = "maximum" if dimension == "ambiguity" else "minimum"
            score = judgment["score"]
            relationship = (
                ("exceeds" if comparison == "maximum" else "falls below") if failed else "meets"
            )
            results.append({
                "dimension": dimension,
                "outcome": "fail" if failed else "pass",
                "score": score,
                "threshold": threshold,
                "comparison": comparison,
                "reason": f"The score of {score}/100 {relationship} the {comparison} of {threshold}.",
                "justification": judgment["justification"],
                "remediation": _REMEDIATION[dimension] if failed else None,
            })
    return {
        "dimensions": assessment, "thresholds": thresholds, "current": current, "failing_dimensions": failing,
        "outcome": ("fail" if failing else "pass") if results else ("stale" if assessment else "pending"),
        "dimension_results": results,
    }
