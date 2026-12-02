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
