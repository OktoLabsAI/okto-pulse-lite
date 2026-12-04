"""Read and report scoped delivery progress through the local REST API."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field

from core.application.lite_scope_progress import ScopeProgressRequirements
from core.application.use_cases.base import EntityNotFoundError, PermissionDeniedError
from core.domain.scope_progress import ProgressItemStatus
from core.models.lite_scope_progress import LiteRequirementProgress
from core.ports.authentication import Principal
from core.repositories import PulseUnitOfWork
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.api.auth_deps import require_principal
from pulse_lite.api.deps import get_read_unit_of_work
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import read_board_scope_progress, read_scope_progress, report_progress
from pulse_lite.inbound.rest_adapter import RESTAdapterContract

router = APIRouter(prefix="/boards", tags=["delivery-progress"])


class ScopeProgressMetric(BaseModel):
    completed: int = Field(ge=0)
    total: int = Field(ge=0)
    percent: Annotated[int, Field(ge=0, le=100)] | Literal["unknown"]


class ScopeProgressItemView(BaseModel):
    kind: Literal["criterion", "scenario", "scope"]
    id: str
    label: str
    status: ProgressItemStatus
    blocking: bool
    reason: str | None
    reported_status: ProgressItemStatus | None = None
    reported_by: str | None = None
    reported_at: str | None = None
    summary: str | None = None
    verification_status: str | None = None
    verification_id: str | None = None


class ScopeProgressGateScope(BaseModel):
    type: Literal["spec", "task", "bug", "test"]
    id: str


class ScopeProgressGateView(BaseModel):
    id: str
    origin: Literal["lite_scope_progress"]
    enabled: bool
    severity: Literal["blocking", "advisory"]
    configuration: ScopeProgressRequirements
    scope: ScopeProgressGateScope
    revision: int
    evaluation_reason: str
    result: Literal["pass", "fail", "skipped"]


class ScopeProgressResponse(BaseModel):
    board_id: str
    spec_id: str
    card_id: str | None
    revision: int
    spec_revision: int
    lifecycle: str
    implementation: ScopeProgressMetric
    validation: ScopeProgressMetric
    verified: ScopeProgressMetric
    blocking_count: int | None
    completion_gate: ScopeProgressGateView | None
    snapshot_id: str
    projection_id: str | None = None
    projection_current: bool | None = None
    items: list[ScopeProgressItemView]
    card_implementation: dict[str, ScopeProgressMetric] | None = None
    card_verification: dict[str, ScopeProgressMetric] | None = None
    requirement_progress: LiteRequirementProgress | None = None
    latest_checkpoint: dict | None = None
    latest_completion_report: dict | None = None
    next_cursor: str | None


class BoardSpecProgressView(BaseModel):
    spec_id: str
    title: str
    spec_revision: int
    lifecycle: str
    implementation: ScopeProgressMetric
    validation: ScopeProgressMetric
    blocking_count: int
    pending_count: int


class BoardScopeProgressResponse(BaseModel):
    board_id: str
    revision: int
    snapshot_id: str
    implementation: ScopeProgressMetric
    validation: ScopeProgressMetric
    blocking_count: int
    total_specs: int
    specs: list[BoardSpecProgressView]
    next_cursor: str | None


def _progress_error(exc: EntityNotFoundError | PermissionDeniedError | LiteToolError) -> HTTPException:
    if isinstance(exc, LiteToolError):
        return HTTPException(
            status_code=409 if exc.code == "CONFLICT" else 400,
            detail={"code": exc.reason, "message": str(exc)},
        )
    return RESTAdapterContract.http_error(exc)


@router.get("/{board_id}/scope-progress", response_model=BoardScopeProgressResponse)
async def get_board_scope_progress(
    board_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    uow: Annotated[PulseUnitOfWork, Depends(get_read_unit_of_work)],
    cursor: Annotated[str | None, Query(max_length=96)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    """Count the current active Spec scopes and return one page of Spec summaries."""
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    try:
        return await read_board_scope_progress(
            board_id=board_id, actor=actor, uow=uow, cursor=cursor, limit=limit,
        )
    except (EntityNotFoundError, PermissionDeniedError, LiteToolError) as exc:
        raise _progress_error(exc) from exc


@router.get("/{board_id}/specs/{spec_id}/scope-progress", response_model=ScopeProgressResponse)
async def get_scope_progress(
    board_id: str,
    spec_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    uow: Annotated[PulseUnitOfWork, Depends(get_read_unit_of_work)],
    card_id: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
    cursor: Annotated[str | None, Query(max_length=96)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    include_card_implementation: bool = False,
    include_requirements: bool = False,
    item_kind: Literal["criterion", "scenario"] | None = None,
    summary_only: bool = False,
) -> dict:
    """Project the active criteria and scenarios at the current revisions."""
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    try:
        return await read_scope_progress(
            board_id=board_id, spec_id=spec_id, card_id=card_id, actor=actor,
            uow=uow, cursor=cursor, limit=limit, include_card_implementation=include_card_implementation,
            include_requirements=include_requirements, item_kind=item_kind, summary_only=summary_only,
        )
    except (EntityNotFoundError, PermissionDeniedError, LiteToolError) as exc:
        raise _progress_error(exc) from exc


@router.post("/{board_id}/cards/{card_id}/progress")
async def update_task_progress(
    board_id: str,
    card_id: str,
    body: dict,
    principal: Annotated[Principal, Depends(require_principal)],
    uow: Annotated[PulseUnitOfWork, Depends(get_read_unit_of_work)],
) -> dict:
    """Record the same checkpoint and criterion results exposed through MCP."""
    from pulse_lite.adapters.lite_mcp_host import _schema, _schema_issues

    arguments = {**body, "board_id": board_id, "card_id": card_id}
    invalid = next(Draft202012Validator(_schema("pulse_report_progress", "input")).iter_errors(arguments), None)
    if invalid is not None:
        raise HTTPException(status_code=422, detail={
            "message": "Correct the progress fields and retry.", "issues": _schema_issues(invalid),
        })
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    try:
        result = await report_progress(arguments, actor, uow)
        if not Draft202012Validator(_schema("pulse_report_progress", "output")).is_valid(result):
            raise RuntimeError("The progress report response did not match its contract.")
        await uow.commit()
        return result
    except LiteMutationConflict as exc:
        await uow.rollback()
        raise HTTPException(status_code=409, detail={
            "code": str(exc), "message": "Progress changed. Refresh this Task and review your update.",
        }) from exc
    except (EntityNotFoundError, PermissionDeniedError, LiteToolError) as exc:
        await uow.rollback()
        raise _progress_error(exc) from exc
