"""Persist the Ideation evaluation and its existing projections together."""

from pydantic import BaseModel, ConfigDict, Field

from core.application.use_cases.base import ActorContext
from core.application.use_cases.ideations_crud import EvaluateComplexityCommand, EvaluateComplexityUseCase
from core.application.use_cases.quality_assessment import (
    RecordAmbiguityAssessmentCommand, RecordAmbiguityAssessmentUseCase, SubmitQualityAssessmentResult,
)
from core.services.quality_assessment import QualityAssessmentConflictError
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork


class IdeationEvaluationScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domains: int = Field(strict=True, ge=1, le=5)
    domains_justification: str = Field(pattern=r"\S")
    dependencies: int = Field(strict=True, ge=1, le=5)
    dependencies_justification: str = Field(pattern=r"\S")


async def record_ideation_evaluation(
    command: RecordAmbiguityAssessmentCommand,
    scope: dict,
    *,
    actor: ActorContext,
    uow: CommunityUnitOfWork,
    expect_new: bool = False,
) -> SubmitQualityAssessmentResult:
    """Record one assessment and update the complexity projection atomically."""
    result = await RecordAmbiguityAssessmentUseCase(
        preflight_reader=uow.quality_assessment_preflight(),
    ).execute(command, actor=actor, uow=uow)
    if result.replayed:
        if expect_new:
            raise QualityAssessmentConflictError("assessment_idempotency_conflict", retryable=False)
        return result
    await EvaluateComplexityUseCase().execute(
        EvaluateComplexityCommand(command.subject_id, {
            **scope,
            "ambiguity": command.score,
            "ambiguity_justification": command.summary,
        }),
        actor=actor, uow=uow, commit_changes=False,
    )
    return result
