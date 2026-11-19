"""Read the current delivery scope through the local REST API."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from core.application.use_cases.base import EntityNotFoundError, PermissionDeniedError
from core.domain.scope_progress import ProgressItemStatus
from core.ports.authentication import Principal
from core.repositories import PulseUnitOfWork
from pulse_lite.api.auth_deps import require_principal
from pulse_lite.api.deps import get_read_unit_of_work
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import read_scope_progress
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


class ScopeProgressResponse(BaseModel):
    board_id: str
    spec_id: str
    card_id: str | None
    revision: int
    spec_revision: int
    lifecycle: str
    implementation: ScopeProgressMetric
    validation: ScopeProgressMetric
    blocking_count: int
    snapshot_id: str
    items: list[ScopeProgressItemView]
    next_cursor: str | None


@router.get("/{board_id}/specs/{spec_id}/scope-progress", response_model=ScopeProgressResponse)
async def get_scope_progress(
    board_id: str,
    spec_id: str,
    principal: Annotated[Principal, Depends(require_principal)],
    uow: Annotated[PulseUnitOfWork, Depends(get_read_unit_of_work)],
    card_id: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
    cursor: Annotated[str | None, Query(max_length=96)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    """Project the active criteria and scenarios at the current revisions."""
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    try:
        return await read_scope_progress(
            board_id=board_id, spec_id=spec_id, card_id=card_id, actor=actor,
            uow=uow, cursor=cursor, limit=limit,
        )
    except (EntityNotFoundError, PermissionDeniedError) as exc:
        raise RESTAdapterContract.http_error(exc) from exc
    except LiteToolError as exc:
        raise HTTPException(
            status_code=409 if exc.code == "CONFLICT" else 400,
            detail={"code": exc.reason, "message": str(exc)},
        ) from exc
