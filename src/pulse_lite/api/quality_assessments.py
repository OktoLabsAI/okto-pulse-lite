"""REST surface for governed SK-A quality assessments."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, Literal, TypeVar

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    Request,
    status,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from pulse_lite.adapters.sqlalchemy_database import get_session_factory
from pulse_lite.adapters.sqlalchemy_quality_assessment import (
    CommunitySqlAlchemyQualityAssessmentPreflightReader,
)
from pulse_lite.api.auth_deps import require_user
from pulse_lite.api.deps import get_unit_of_work_factory
from pulse_lite.api.validation_observability import (
    observe_external_validation_write,
)
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from pulse_lite.inbound.ideation_evaluation import IdeationEvaluationScope, record_ideation_evaluation
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from core.domain.delivery_inventory import delivery_digest
from core.inbound.quality_assessment_error import (
    project_quality_assessment_error,
)
from core.application.use_cases.quality_assessment import (
    GetRequirementLintPreflightCommand,
    GetRequirementLintPreflightUseCase,
    GetCurrentQualityAssessmentCommand,
    GetQualityAssessmentReceiptCommand,
    ListQualityAssessmentsCommand,
    ListQualityFindingsCommand,
    ListQualityReceiptFindingsCommand,
    QualityAssessmentReadUseCases,
    RecordAmbiguityAssessmentCommand,
    RecordAmbiguityAssessmentUseCase,
    RecordRequirementLintCommand,
    RecordRequirementLintUseCase,
)
from core.domain.quality_assessment import (
    AssessmentKind,
    AssessmentReceiptState,
    AssessmentStaleReason,
    AssessmentSubjectType,
    FindingAnchorType,
    FindingLifecycle,
    FindingSeverity,
    MAX_PROPOSED_QUESTIONS_PER_ASSESSMENT_V1,
    QUALITY_PAGE_LIMIT_MAX,
    QualityAssessmentContractError,
)
from core.domain.realm import RealmScope
from core.models.quality_assessment import (
    QualityFindingInput,
    QualityProposedQuestionInput,
    decode_quality_cursor,
    project_current_quality_assessment,
    project_quality_finding,
    project_quality_keyset_page,
    project_quality_receipt_currentness,
    project_quality_receipt_view,
)
from core.models.validation_cycle import (
    project_requirement_lint_preflight,
)
from core.models.schemas import PageEnvelope
from core.ports.quality_assessment import (
    AssessmentAuthorityConflict,
    AssessmentHeadRevisionConflict,
    AssessmentIdempotencyConflict,
    AssessmentInputDigestConflict,
    AssessmentReadAccessDenied,
    AssessmentSubjectEditionConflict,
    AssessmentSubjectLifecycleConflict,
    AssessmentSubjectNotFound,
    AssessmentSubjectStatusConflict,
    AssessmentSubjectVersionConflict,
    QualityAssessmentPersistenceError,
    RequirementLintSubjectNotApproved,
)
from core.services.quality_assessment import (
    QualityAssessmentError,
    QualityAssessmentErrorCategory,
    QualityAssessmentValidationError,
)

router = APIRouter()

_REST_PAGE_LIMITS = frozenset({25, 50, 100})


class AmbiguityAssessmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0, le=5)
    summary: str = Field(min_length=1)
    scope: IdeationEvaluationScope | None = None
    findings: list[QualityFindingInput] = Field(default_factory=list)
    proposed_questions: list[QualityProposedQuestionInput] = Field(
        default_factory=list,
        json_schema_extra={"maxItems": MAX_PROPOSED_QUESTIONS_PER_ASSESSMENT_V1},
    )


class RecordAmbiguityAssessmentRequest(BaseModel):
    """Canonical nested assessment plus a narrow legacy normalization."""

    model_config = ConfigDict(extra="forbid")

    assessment_kind: Literal["ambiguity"]
    idempotency_key: str = Field(min_length=1)
    expected_subject_version: int = Field(ge=1)
    expected_subject_edition: int = Field(ge=1)
    expected_head_revision: int = Field(ge=0)
    assessment: AmbiguityAssessmentInput

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_flattened(cls, value: Any) -> Any:
        if not isinstance(value, dict) or "assessment" in value:
            return value
        if "score" not in value:
            return value
        normalized = dict(value)
        normalized["assessment"] = {
            "score": normalized.pop("score"),
            "scope": normalized.pop("scope", None),
            "summary": normalized.pop(
                "summary", "Ambiguity assessment recorded."
            ),
            "findings": normalized.pop("findings", []),
            "proposed_questions": normalized.pop("proposed_questions", []),
        }
        return normalized


class RecordAmbiguityAssessmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_id: str
    subject_edition: int
    status: Literal["accepted"]


class RequirementLintAssessmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0)
    summary: str = Field(min_length=1)
    findings: list[QualityFindingInput] = Field(default_factory=list)
    evaluated_rule_count: int | None = Field(default=None, ge=1, strict=True)


class RecordRequirementLintRequest(BaseModel):
    """Evidence produced by an external agent; Community never runs lint."""

    model_config = ConfigDict(extra="forbid")

    assessment_kind: Literal["requirement_lint"]
    idempotency_key: str = Field(min_length=1)
    expected_subject_version: int = Field(ge=1)
    expected_subject_edition: int = Field(ge=1)
    expected_head_revision: int = Field(ge=0)
    ruleset_digest: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    assessment: RequirementLintAssessmentInput


class RecordRequirementLintResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_id: str
    subject_edition: int
    status: Literal["accepted"]
    idempotent_replay: bool


class QualityCurrentnessResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current: bool
    state: Literal["current", "previous"]
    stale_reasons: list[AssessmentStaleReason]


class QualityAssessmentListItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt: dict[str, Any]
    is_head: bool
    state: AssessmentReceiptState
    currentness: QualityCurrentnessResponse


class QualityGatePreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicable: bool
    enabled: bool
    allowed: bool
    reason_code: Literal[
        "not_applicable",
        "ambiguity_gate_disabled",
        "ambiguity_gate_skipped",
        "ambiguity_assessment_stale",
        "ambiguity_score_exceeds_threshold",
        "ambiguity_gate_ready",
    ]
    threshold: int | float | None
    score: int | float
    skipped: bool


class CurrentQualityAssessmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt: dict[str, Any]
    edition: int | None
    lifecycle_state: Literal["current", "previous"]
    head_revision: int
    currentness: Literal["current", "previous"]
    stale_reasons: list[AssessmentStaleReason]
    gate_preview: QualityGatePreviewResponse


class QualityAssessmentReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt: dict[str, Any]
    currentness: Literal["current", "previous"]
    stale_reasons: list[AssessmentStaleReason]


class QualityEvidenceRefResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_type: str
    source_id: str
    source_version: int
    content_hash: str


class QualityFindingAnchorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    board_id: str
    subject_type: AssessmentSubjectType
    subject_id: str
    subject_version: int
    input_digest: str
    anchor_type: FindingAnchorType
    anchor_ref: str | None
    excerpt_hash: str | None


class QualityFindingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    receipt_id: str
    assessment_kind: AssessmentKind
    finding_key: str
    category_code: str
    taxonomy_version: str
    severity: FindingSeverity
    confidence: float
    deterministic: bool
    blocking_eligible: bool
    title: str
    detail: str
    anchor: QualityFindingAnchorResponse
    evidence_refs: list[QualityEvidenceRefResponse]
    lifecycle: FindingLifecycle
    created_at: str
    remediation: str | None
    rule_code: str | None


_QualityItem = TypeVar("_QualityItem")


class QualityKeysetPage(PageEnvelope[_QualityItem], Generic[_QualityItem]):
    next_cursor: str | None
    has_more: bool
    ordering: Literal["created_at_desc_id_desc"]


def _preflight_reader() -> CommunitySqlAlchemyQualityAssessmentPreflightReader:
    return CommunitySqlAlchemyQualityAssessmentPreflightReader(
        get_session_factory()
    )


def _quality_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, QualityAssessmentError):
        status_code = {
            QualityAssessmentErrorCategory.INVALID_ARGUMENT: (
                status.HTTP_400_BAD_REQUEST
            ),
            QualityAssessmentErrorCategory.UNPROCESSABLE: (
                status.HTTP_422_UNPROCESSABLE_CONTENT
            ),
            QualityAssessmentErrorCategory.FORBIDDEN: status.HTTP_403_FORBIDDEN,
            QualityAssessmentErrorCategory.NOT_FOUND: status.HTTP_404_NOT_FOUND,
            QualityAssessmentErrorCategory.CONFLICT: status.HTTP_409_CONFLICT,
            QualityAssessmentErrorCategory.INTERNAL: (
                status.HTTP_500_INTERNAL_SERVER_ERROR
            ),
        }[exc.category]
        return HTTPException(
            status_code=status_code,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, AssessmentSubjectNotFound):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, AssessmentReadAccessDenied):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, RequirementLintSubjectNotApproved):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, QualityAssessmentContractError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(
        exc,
        (
            AssessmentHeadRevisionConflict,
            AssessmentIdempotencyConflict,
            AssessmentInputDigestConflict,
            AssessmentSubjectEditionConflict,
            AssessmentSubjectLifecycleConflict,
            AssessmentSubjectStatusConflict,
            AssessmentSubjectVersionConflict,
        ),
    ):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, AssessmentAuthorityConflict):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, QualityAssessmentPersistenceError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=project_quality_assessment_error(exc),
        )
    if isinstance(exc, (TypeError, ValueError)):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=project_quality_assessment_error(exc),
        )
    raise exc


def _pagination_error(message: str, *, keyset: bool) -> HTTPException:
    details = {"maximum_limit": QUALITY_PAGE_LIMIT_MAX} if keyset else {"allowed_limits": sorted(_REST_PAGE_LIMITS)}
    return _quality_http_error(
        QualityAssessmentValidationError(
            "invalid_pagination", message, details=details,
            category=QualityAssessmentErrorCategory.INVALID_ARGUMENT,
        )
    )


def _validate_rest_page(offset: int, limit: int, *, keyset: bool = False) -> None:
    valid_limit = 1 <= limit <= QUALITY_PAGE_LIMIT_MAX if keyset else limit in _REST_PAGE_LIMITS
    if offset < 0 or not valid_limit:
        allowed = f"1 through {QUALITY_PAGE_LIMIT_MAX}" if keyset else "25, 50, or 100"
        raise _pagination_error(f"offset must be non-negative and limit must be {allowed}", keyset=keyset)


def _validate_page_query(request: Request, *, keyset: bool) -> None:
    """Reject malformed pagination before FastAPI emits an untyped 422."""

    values = {"offset": 0, "limit": 25}
    for field in values:
        raw = request.query_params.get(field)
        if raw is None:
            continue
        try:
            values[field] = int(raw)
        except (TypeError, ValueError) as exc:
            raise _pagination_error(f"quality_assessment_page_{field}_invalid", keyset=keyset) from exc
    _validate_rest_page(values["offset"], values["limit"], keyset=keyset)


def _validate_rest_page_query(request: Request) -> None:
    _validate_page_query(request, keyset=False)


def _validate_subject_page_query(request: Request) -> None:
    _validate_page_query(request, keyset="cursor" in request.query_params)


def _validate_question_budget(
    data: RecordAmbiguityAssessmentRequest,
) -> None:
    actual = len(data.assessment.proposed_questions)
    if actual > MAX_PROPOSED_QUESTIONS_PER_ASSESSMENT_V1:
        raise _quality_http_error(
            QualityAssessmentValidationError(
                "question_budget_exceeded",
                "an assessment may propose at most five questions",
                details={
                    "maximum": MAX_PROPOSED_QUESTIONS_PER_ASSESSMENT_V1,
                    "actual": actual,
                },
            )
        )


def _subject_kind_supported(
    subject_type: AssessmentSubjectType,
    assessment_kind: AssessmentKind,
) -> bool:
    if subject_type in {
        AssessmentSubjectType.IDEATION,
        AssessmentSubjectType.REFINEMENT,
    }:
        return assessment_kind is AssessmentKind.AMBIGUITY
    return assessment_kind in {
        AssessmentKind.SPEC_VALIDATION,
        AssessmentKind.REQUIREMENT_LINT,
    }


def _assessment_kind_query_guard(
    subject_type: AssessmentSubjectType,
    *,
    required: bool,
) -> Callable[[Request], None]:
    """Build a raw-query guard so FastAPI cannot emit an untyped 422."""

    def validate(request: Request) -> None:
        raw_kind = request.query_params.get("assessment_kind")
        if raw_kind is None and not required:
            return
        try:
            assessment_kind = AssessmentKind(raw_kind)
        except (TypeError, ValueError) as exc:
            raise _quality_http_error(
                QualityAssessmentValidationError(
                    "assessment_subject_kind_unsupported",
                    "assessment_kind must match the supported subject matrix",
                    category=QualityAssessmentErrorCategory.INVALID_ARGUMENT,
                )
            ) from exc
        if not _subject_kind_supported(subject_type, assessment_kind):
            raise _quality_http_error(
                QualityAssessmentValidationError(
                    "assessment_subject_kind_unsupported",
                    "assessment_kind must match the supported subject matrix",
                    category=QualityAssessmentErrorCategory.INVALID_ARGUMENT,
                )
            )

    mode = "required" if required else "optional"
    validate.__name__ = (
        f"validate_{subject_type.value}_{mode}_quality_kind"
    )
    return validate


async def _subject_board_id(
    *,
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader,
    subject_type: AssessmentSubjectType,
    subject_id: str,
) -> str:
    try:
        return await reader.resolve_subject_board_id(
            subject_type=subject_type,
            subject_id=subject_id,
            realm_scope=RealmScope.local(),
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc


async def _record_ambiguity(
    *,
    request: Request,
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader,
    user_id: str,
    subject_type: AssessmentSubjectType,
    subject_id: str,
    data: RecordAmbiguityAssessmentRequest,
) -> RecordAmbiguityAssessmentResponse:
    _validate_question_budget(data)
    board_id = await _subject_board_id(
        reader=reader,
        subject_type=subject_type,
        subject_id=subject_id,
    )
    actor = RESTAdapterContract.actor(user_id, board_id=board_id)
    try:
        with observe_external_validation_write(
            assessment_kind="ambiguity",
            subject_type=subject_type.value,
        ):
            command = RecordAmbiguityAssessmentCommand(
                board_id=board_id,
                subject_type=subject_type,
                subject_id=subject_id,
                idempotency_key=data.idempotency_key,
                expected_subject_version=data.expected_subject_version,
                expected_subject_edition=data.expected_subject_edition,
                expected_head_revision=data.expected_head_revision,
                score=data.assessment.score,
                summary=data.assessment.summary,
                findings=tuple(item.to_domain() for item in data.assessment.findings),
                proposed_questions=tuple(item.to_domain() for item in data.assessment.proposed_questions),
            )
            factory = get_unit_of_work_factory(request)
            if subject_type is AssessmentSubjectType.IDEATION:
                async with factory(realm_scope=actor.require_realm_scope(), actor=actor) as uow:
                    await uow.begin_write()
                    scope = data.assessment.scope
                    if scope is None:
                        result = await record_ideation_evaluation(command, {}, actor=actor, uow=uow)
                    else:
                        receipt_key = dict(
                            actor=actor, board_id=board_id, operation="ideation_evaluation",
                            request_id=data.idempotency_key,
                            request_digest=delivery_digest([subject_id, data.model_dump(mode="json")]),
                        )
                        replay = await uow.lite_progress.recall(**receipt_key)
                        if replay is not None:
                            # Native preflight rechecks current authority on exact retries.
                            await record_ideation_evaluation(command, scope.model_dump(), actor=actor, uow=uow)
                            return RecordAmbiguityAssessmentResponse.model_validate(replay)
                        result = await record_ideation_evaluation(
                            command, scope.model_dump(), actor=actor, uow=uow, expect_new=True,
                        )
                        response = RecordAmbiguityAssessmentResponse(
                            result_id=result.receipt_id, subject_edition=result.subject_edition, status="accepted",
                        )
                        uow.lite_progress.remember(**receipt_key, response=response.model_dump(mode="json"))
                    await uow.commit()
            else:
                if data.assessment.scope is not None:
                    raise QualityAssessmentValidationError("ideation_evaluation_scope_unsupported")
                result = await RecordAmbiguityAssessmentUseCase(
                    preflight_reader=reader, uow_factory=factory,
                ).execute(command, actor=actor)
    except LiteMutationConflict as exc:
        raise _quality_http_error(AssessmentIdempotencyConflict("assessment_idempotency_conflict")) from exc
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    return RecordAmbiguityAssessmentResponse(
        result_id=result.receipt_id,
        subject_edition=result.subject_edition,
        status="accepted",
    )


@router.post(
    "/ideations/{ideation_id}/quality-assessments",
    response_model=RecordAmbiguityAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_ideation_ambiguity_assessment(
    ideation_id: str,
    data: RecordAmbiguityAssessmentRequest,
    request: Request,
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> RecordAmbiguityAssessmentResponse:
    return await _record_ambiguity(
        request=request,
        reader=reader,
        user_id=user_id,
        subject_type=AssessmentSubjectType.IDEATION,
        subject_id=ideation_id,
        data=data,
    )


@router.post(
    "/refinements/{refinement_id}/quality-assessments",
    response_model=RecordAmbiguityAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_refinement_ambiguity_assessment(
    refinement_id: str,
    data: RecordAmbiguityAssessmentRequest,
    request: Request,
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> RecordAmbiguityAssessmentResponse:
    return await _record_ambiguity(
        request=request,
        reader=reader,
        user_id=user_id,
        subject_type=AssessmentSubjectType.REFINEMENT,
        subject_id=refinement_id,
        data=data,
    )


@router.get("/specs/{spec_id}/requirement-lint/preflight")
async def get_requirement_lint_preflight(
    spec_id: str,
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> dict[str, Any]:
    try:
        result = await GetRequirementLintPreflightUseCase(
            preflight_reader=reader
        ).execute(
            GetRequirementLintPreflightCommand(spec_id=spec_id),
            actor=RESTAdapterContract.actor(user_id),
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    return project_requirement_lint_preflight(result)


@router.get("/specs/{spec_id}/quality-assessments/preflight")
async def get_spec_quality_assessment_preflight(
    spec_id: str,
    assessment_kind: AssessmentKind = Query(...),
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> dict[str, Any]:
    if assessment_kind is not AssessmentKind.REQUIREMENT_LINT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "assessment_preflight_kind_unsupported",
                "retryable": False,
            },
        )
    return await get_requirement_lint_preflight(
        spec_id=spec_id,
        user_id=user_id,
        reader=reader,
    )


@router.post(
    "/specs/{spec_id}/requirement-lint",
    response_model=RecordRequirementLintResponse,
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/specs/{spec_id}/quality-assessments",
    response_model=RecordRequirementLintResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_requirement_lint(
    spec_id: str,
    data: RecordRequirementLintRequest,
    request: Request,
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> RecordRequirementLintResponse:
    board_id = await _subject_board_id(
        reader=reader,
        subject_type=AssessmentSubjectType.SPEC,
        subject_id=spec_id,
    )
    try:
        with observe_external_validation_write(
            assessment_kind="requirement_lint",
            subject_type="spec",
        ):
            result = await RecordRequirementLintUseCase(
                preflight_reader=reader,
                uow_factory=get_unit_of_work_factory(request),
            ).execute(
                RecordRequirementLintCommand(
                    board_id=board_id,
                    spec_id=spec_id,
                    idempotency_key=data.idempotency_key,
                    expected_subject_version=data.expected_subject_version,
                    expected_subject_edition=data.expected_subject_edition,
                    expected_head_revision=data.expected_head_revision,
                    ruleset_digest=data.ruleset_digest,
                    score=data.assessment.score,
                    summary=data.assessment.summary,
                    findings=tuple(
                        item.to_domain() for item in data.assessment.findings
                    ),
                    evaluated_rule_count=data.assessment.evaluated_rule_count,
                ),
                actor=RESTAdapterContract.actor(user_id, board_id=board_id),
            )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    if result.subject_edition is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error_code": "requirement_lint_edition_missing"},
        )
    return RecordRequirementLintResponse(
        result_id=result.receipt_id,
        subject_edition=result.subject_edition,
        status="accepted",
        idempotent_replay=result.replayed,
    )


async def _read_runtime(
    *,
    request: Request,
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader,
) -> QualityAssessmentReadUseCases:
    return QualityAssessmentReadUseCases(
        preflight_reader=reader,
        uow_factory=get_unit_of_work_factory(request),
    )


async def _list_assessments(
    *,
    request: Request,
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader,
    user_id: str,
    subject_type: AssessmentSubjectType,
    subject_id: str,
    offset: int,
    limit: int,
    cursor: str | None,
    assessment_kind: AssessmentKind | None,
    state_filter: AssessmentReceiptState | None,
) -> QualityKeysetPage[QualityAssessmentListItemResponse] | PageEnvelope[QualityAssessmentListItemResponse]:
    board_id = await _subject_board_id(
        reader=reader,
        subject_type=subject_type,
        subject_id=subject_id,
    )
    actor = RESTAdapterContract.actor(user_id, board_id=board_id)
    try:
        page = await (
            await _read_runtime(request=request, reader=reader)
        ).list_assessments(
            ListQualityAssessmentsCommand(
                board_id=board_id,
                subject_type=subject_type,
                subject_id=subject_id,
                offset=offset,
                limit=limit,
                assessment_kind=assessment_kind,
                state=state_filter,
                cursor=decode_quality_cursor(cursor) if cursor else None,
            ),
            actor=actor,
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    if cursor is not None:
        return QualityKeysetPage[QualityAssessmentListItemResponse].model_validate(
            project_quality_keyset_page(
                page, projector=project_quality_receipt_view,
                created_at=lambda item: item.receipt.created_at, item_id=lambda item: item.receipt.id,
            )
        )
    return PageEnvelope[QualityAssessmentListItemResponse](
        items=[project_quality_receipt_view(item) for item in page.items],
        total_filtered=page.total_filtered,
        total_overall=page.total_overall,
        offset=page.offset,
        limit=page.limit,
    )


async def _list_findings(
    *,
    request: Request,
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader,
    user_id: str,
    subject_type: AssessmentSubjectType,
    subject_id: str,
    offset: int,
    limit: int,
    cursor: str | None,
    receipt_id: str | None,
    assessment_kind: AssessmentKind | None,
    category_code: str | None,
    severity: FindingSeverity | None,
) -> QualityKeysetPage[QualityFindingResponse] | PageEnvelope[QualityFindingResponse]:
    board_id = await _subject_board_id(
        reader=reader,
        subject_type=subject_type,
        subject_id=subject_id,
    )
    actor = RESTAdapterContract.actor(user_id, board_id=board_id)
    try:
        page = await (
            await _read_runtime(request=request, reader=reader)
        ).list_findings(
            ListQualityFindingsCommand(
                board_id=board_id,
                subject_type=subject_type,
                subject_id=subject_id,
                offset=offset,
                limit=limit,
                receipt_id=receipt_id,
                assessment_kind=assessment_kind,
                category_code=category_code,
                severity=severity,
                cursor=decode_quality_cursor(cursor) if cursor else None,
            ),
            actor=actor,
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    if cursor is not None:
        return QualityKeysetPage[QualityFindingResponse].model_validate(
            project_quality_keyset_page(
                page, projector=project_quality_finding,
                created_at=lambda item: item.created_at, item_id=lambda item: item.id,
            )
        )
    return PageEnvelope[QualityFindingResponse](
        items=[project_quality_finding(item) for item in page.items],
        total_filtered=page.total_filtered,
        total_overall=page.total_overall,
        offset=page.offset,
        limit=page.limit,
    )


def _subject_routes(subject_type: AssessmentSubjectType) -> APIRouter:
    """Build identical closed read contracts for the three subject literals."""

    subject_router = APIRouter()
    plural = f"{subject_type.value}s"
    subject_id_name = f"{subject_type.value}_id"
    validate_optional_kind = _assessment_kind_query_guard(
        subject_type,
        required=False,
    )
    validate_current_kind = _assessment_kind_query_guard(
        subject_type,
        required=True,
    )

    async def list_assessments(
        request: Request,
        subject_id: str = Path(..., alias=subject_id_name),
        offset: int = Query(0, ge=0),
        limit: int = Query(25),
        cursor: str | None = Query(None, description="Send an empty cursor for the first keyset page."),
        assessment_kind: AssessmentKind | None = Query(None),
        state_filter: AssessmentReceiptState | None = Query(None, alias="state"),
        user_id: str = Depends(require_user),
        reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
            _preflight_reader
        ),
    ) -> QualityKeysetPage[QualityAssessmentListItemResponse] | PageEnvelope[QualityAssessmentListItemResponse]:
        return await _list_assessments(
            request=request,
            reader=reader,
            user_id=user_id,
            subject_type=subject_type,
            subject_id=subject_id,
            offset=offset,
            limit=limit,
            cursor=cursor,
            assessment_kind=assessment_kind,
            state_filter=state_filter,
        )

    async def list_findings(
        request: Request,
        subject_id: str = Path(..., alias=subject_id_name),
        offset: int = Query(0, ge=0),
        limit: int = Query(25),
        cursor: str | None = Query(None, description="Send an empty cursor for the first keyset page."),
        receipt_id: str | None = Query(None),
        assessment_kind: AssessmentKind | None = Query(None),
        category_code: str | None = Query(None),
        severity: FindingSeverity | None = Query(None),
        user_id: str = Depends(require_user),
        reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
            _preflight_reader
        ),
    ) -> QualityKeysetPage[QualityFindingResponse] | PageEnvelope[QualityFindingResponse]:
        return await _list_findings(
            request=request,
            reader=reader,
            user_id=user_id,
            subject_type=subject_type,
            subject_id=subject_id,
            offset=offset,
            limit=limit,
            cursor=cursor,
            receipt_id=receipt_id,
            assessment_kind=assessment_kind,
            category_code=category_code,
            severity=severity,
        )

    async def get_current(
        request: Request,
        subject_id: str = Path(..., alias=subject_id_name),
        assessment_kind: AssessmentKind = Query(...),
        user_id: str = Depends(require_user),
        reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
            _preflight_reader
        ),
    ) -> CurrentQualityAssessmentResponse:
        board_id = await _subject_board_id(
            reader=reader,
            subject_type=subject_type,
            subject_id=subject_id,
        )
        actor = RESTAdapterContract.actor(user_id, board_id=board_id)
        try:
            current = await (
                await _read_runtime(request=request, reader=reader)
            ).get_current(
                GetCurrentQualityAssessmentCommand(
                    board_id=board_id,
                    subject_type=subject_type,
                    subject_id=subject_id,
                    assessment_kind=assessment_kind,
                ),
                actor=actor,
            )
        except Exception as exc:
            raise _quality_http_error(exc) from exc
        return project_current_quality_assessment(current)

    list_assessments.__name__ = f"list_{subject_type.value}_quality_assessments"
    list_findings.__name__ = f"list_{subject_type.value}_quality_findings"
    get_current.__name__ = f"get_current_{subject_type.value}_quality_assessment"
    subject_router.add_api_route(
        f"/{plural}/{{{subject_id_name}}}/quality-assessments",
        list_assessments,
        methods=["GET"],
        dependencies=[
            Depends(_validate_subject_page_query),
            Depends(validate_optional_kind),
        ],
    )
    subject_router.add_api_route(
        f"/{plural}/{{{subject_id_name}}}/quality-findings",
        list_findings,
        methods=["GET"],
        dependencies=[
            Depends(_validate_subject_page_query),
            Depends(validate_optional_kind),
        ],
    )
    subject_router.add_api_route(
        f"/{plural}/{{{subject_id_name}}}/quality-assessments/current",
        get_current,
        methods=["GET"],
        response_model=CurrentQualityAssessmentResponse,
        dependencies=[Depends(validate_current_kind)],
    )
    return subject_router


for _subject_type in AssessmentSubjectType:
    router.include_router(_subject_routes(_subject_type))


@router.get(
    "/quality-assessment-receipts/{receipt_id}",
    response_model=QualityAssessmentReceiptResponse,
)
async def get_quality_assessment_receipt(
    receipt_id: str,
    request: Request,
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> QualityAssessmentReceiptResponse:
    actor = RESTAdapterContract.actor(user_id)
    try:
        result = await (
            await _read_runtime(request=request, reader=reader)
        ).get_receipt(
            GetQualityAssessmentReceiptCommand(receipt_id=receipt_id),
            actor=actor,
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    return project_quality_receipt_currentness(
        result.receipt,
        result.currentness,
    )


@router.get(
    "/quality-assessment-receipts/{receipt_id}/findings",
    response_model=PageEnvelope[QualityFindingResponse],
    dependencies=[Depends(_validate_rest_page_query)],
)
async def list_quality_assessment_receipt_findings(
    receipt_id: str,
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(25),
    category_code: str | None = Query(None),
    severity: FindingSeverity | None = Query(None),
    user_id: str = Depends(require_user),
    reader: CommunitySqlAlchemyQualityAssessmentPreflightReader = Depends(
        _preflight_reader
    ),
) -> PageEnvelope[QualityFindingResponse]:
    _validate_rest_page(offset, limit)
    actor = RESTAdapterContract.actor(user_id)
    try:
        page = await (
            await _read_runtime(request=request, reader=reader)
        ).list_receipt_findings(
            ListQualityReceiptFindingsCommand(
                offset=offset,
                limit=limit,
                receipt_id=receipt_id,
                category_code=category_code,
                severity=severity,
            ),
            actor=actor,
        )
    except Exception as exc:
        raise _quality_http_error(exc) from exc
    return PageEnvelope[QualityFindingResponse](
        items=[project_quality_finding(item) for item in page.items],
        total_filtered=page.total_filtered,
        total_overall=page.total_overall,
        offset=page.offset,
        limit=page.limit,
    )


__all__ = [
    "RecordAmbiguityAssessmentRequest",
    "RecordAmbiguityAssessmentResponse",
    "RecordRequirementLintRequest",
    "RecordRequirementLintResponse",
    "router",
]
