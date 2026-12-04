"""Board-scoped access to the native activity log for assigned agents."""

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from core.application.use_cases.base import PermissionDeniedError
from core.application.use_cases.mcp_profile_activity import (
    McpGetActivityLogCommand,
    McpGetActivityLogUseCase,
)
from core.ports.application_persistence import PAGE_LIMIT_MAX, PAGE_LIMIT_MIN, PAGE_OFFSET_MAX
from core.ports.authentication import Principal
from core.repositories import PulseUnitOfWork
from core.services.analytics_contract import decode_activity_cursor
from pulse_lite.api.auth_deps import require_agent_principal
from pulse_lite.api.deps import get_agent_board_unit_of_work
from pulse_lite.inbound.rest_adapter import RESTAdapterContract


router = APIRouter(tags=["boards"])


class BoardActivityRow(BaseModel):
    id: str
    action: str
    card_id: str | None
    created_at: str
    trigger: Any
    summary: str
    actor_type: str | None = None
    actor_id: str | None = None
    actor_name: str | None = None
    details: dict[str, Any] | None = None


class BoardActivityPage(BaseModel):
    items: list[BoardActivityRow]
    next_cursor: str | None


@router.get(
    "/boards/{board_id}/activity",
    response_model=list[BoardActivityRow] | BoardActivityPage,
    response_model_exclude_unset=True,
)
async def get_board_activity(
    board_id: str,
    principal: Annotated[Principal, Depends(require_agent_principal)],
    uow: Annotated[PulseUnitOfWork, Depends(get_agent_board_unit_of_work)],
    limit: Annotated[int, Query(ge=PAGE_LIMIT_MIN, description="Values above 200 are clamped.")] = 50,
    cursor: str = "",
    envelope: bool = False,
    offset: Annotated[int, Query(ge=0, le=PAGE_OFFSET_MAX)] = 0,
    action: str = "",
    card_id: str = "",
    include_details: bool = False,
) -> list[BoardActivityRow] | BoardActivityPage:
    """List Board activity with optional Card and action filters and keyset pagination."""
    cursor_pair = None
    if cursor:
        decoded = decode_activity_cursor(cursor, board_id=board_id, action=action, card_id=card_id)
        if not decoded.valid:
            raise HTTPException(400, detail={
                "error": "Invalid or incompatible cursor",
                "error_code": decoded.error_code or "invalid_cursor",
                "cursor_version": decoded.version,
            })
        cursor_pair = decoded.position

    # Assignment was verified in this UoW. The local Board activity capability
    # includes validation details and the native field-level sanitization.
    scoped_principal = replace(principal, claims={
        **principal.claims,
        "permissions": ("board.read", "board.activity_read", "card.validation.read"),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
    command = McpGetActivityLogCommand(
        board_id, limit=min(limit, PAGE_LIMIT_MAX), cursor_pair=cursor_pair,
        effective_offset=0 if cursor_pair else offset, action=action, card_id=card_id,
        include_details=include_details,
    )
    try:
        result = await McpGetActivityLogUseCase().execute(command, actor=actor, uow=uow)
    except PermissionDeniedError as exc:
        raise RESTAdapterContract.http_error(exc) from exc
    rows = [BoardActivityRow.model_validate(row) for row in result.rows]
    return BoardActivityPage(items=rows, next_cursor=result.next_cursor) if envelope else rows
