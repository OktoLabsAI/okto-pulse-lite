"""Endpoints for the currently authenticated user or agent.

Exposes effective permissions for frontend gating (`GET /me/permissions`).
Backend still enforces authorization — this endpoint only lets the frontend
reflect the same intent in UI (hide/disable buttons that would be rejected
anyway). Missing and inaccessible boards share the same 404 envelope.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from pulse_lite.api.auth_deps import get_realm_id, require_agent_principal, require_user
from pulse_lite.api.deps import get_agent_board_unit_of_work, get_agent_unit_of_work, get_unit_of_work
from core.application.use_cases.mcp_profile_activity import (
    McpGetUnseenSummaryCommand,
    McpGetUnseenSummaryUseCase,
    McpListMyMentionsCommand,
    McpListMyMentionsUseCase,
    McpMarkMentionsSeenCommand,
    McpMarkMentionsSeenUseCase,
    McpUpdateMyProfileCommand,
    McpUpdateMyProfileUseCase,
)
from core.application.use_cases.permission_presets import (
    GetMyPermissionsCommand,
    GetMyPermissionsUseCase,
)
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from core.application.use_cases.base import EntityNotFoundError
from core.ports.application_persistence import ApplicationRecord
from core.ports.authentication import Principal
from core.ports.permission_policy import permission_introduction_manifests
from core.repositories import PulseUnitOfWork

router = APIRouter()


class AgentProfileFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    objective: str | None


class AgentSelfProfileResponse(AgentProfileFields):
    is_active: bool
    created_at: datetime | None
    last_used_at: datetime | None


class AgentSelfProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(
        default=None, description="Omit or pass null to keep the current value. Pass an empty string to clear it.",
    )
    objective: str | None = Field(
        default=None, description="Omit or pass null to keep the current value. Pass an empty string to clear it.",
    )


class AgentSelfProfileUpdateResponse(BaseModel):
    success: Literal[True] = True
    profile: AgentProfileFields


async def _require_active_profile(uow: PulseUnitOfWork, principal: Principal) -> ApplicationRecord:
    agent = await uow.services.agents.get_agent(principal.subject)
    if agent is None or not agent.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return agent


@router.get(
    "/me/agent-profile", response_model=AgentSelfProfileResponse,
    responses={401: {"description": "An active local agent bearer key is required."}},
)
async def get_my_agent_profile(
    principal: Principal = Depends(require_agent_principal),
    uow: PulseUnitOfWork = Depends(get_agent_unit_of_work),
) -> AgentSelfProfileResponse:
    """Read the active local agent's own profile."""
    agent = await _require_active_profile(uow, principal)
    return AgentSelfProfileResponse.model_validate(agent)


@router.patch(
    "/me/agent-profile", response_model=AgentSelfProfileUpdateResponse,
    responses={401: {"description": "An active local agent bearer key is required."}},
)
async def update_my_agent_profile(
    payload: AgentSelfProfileUpdate,
    principal: Principal = Depends(require_agent_principal),
    uow: PulseUnitOfWork = Depends(get_agent_unit_of_work),
) -> AgentSelfProfileUpdateResponse:
    """Update the active local agent's own description or objective."""
    await _require_active_profile(uow, principal)
    result = await McpUpdateMyProfileUseCase().execute(
        McpUpdateMyProfileCommand(description=payload.description, objective=payload.objective),
        actor=RESTAdapterContract.actor_from_principal(principal), uow=uow,
    )
    return AgentSelfProfileUpdateResponse(profile=AgentProfileFields.model_validate(result.agent))


class AgentMentionsResponse(BaseModel):
    agent_name: str | None
    unseen_count: int
    filter: Literal["unseen_only", "all"]
    mentions: list[dict[str, Any]]


class MarkMentionsSeenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_ids: list[str] = Field(min_length=1)


class MarkMentionsSeenResponse(BaseModel):
    success: Literal[True] = True
    marked_count: int
    total_requested: int


class UnseenMentionsSummary(BaseModel):
    board_id: str
    unseen_mentions: int
    total_mentions: int
    seen_count: int
    recent_activity_24h: int


@router.get("/boards/{board_id}/me/mentions", response_model=AgentMentionsResponse)
async def list_my_mentions(
    board_id: str,
    include_seen: bool = False,
    principal: Principal = Depends(require_agent_principal),
    uow: PulseUnitOfWork = Depends(get_agent_board_unit_of_work),
) -> AgentMentionsResponse:
    """Read the authenticated agent's mentions in comments and Q&A."""
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    result = await McpListMyMentionsUseCase().execute(
        McpListMyMentionsCommand(board_id, include_seen=include_seen), actor=actor, uow=uow,
    )
    return AgentMentionsResponse(
        agent_name=actor.actor_name, unseen_count=result.unseen_count,
        filter="all" if result.show_all else "unseen_only", mentions=result.mentions,
    )


@router.post("/boards/{board_id}/me/mentions/seen", response_model=MarkMentionsSeenResponse)
async def mark_my_mentions_seen(
    board_id: str,
    payload: MarkMentionsSeenRequest,
    principal: Principal = Depends(require_agent_principal),
    uow: PulseUnitOfWork = Depends(get_agent_board_unit_of_work),
) -> MarkMentionsSeenResponse:
    """Mark the authenticated agent's selected mentions as seen."""
    item_ids = [item.strip() for item in payload.item_ids if item.strip()]
    if not item_ids:
        raise HTTPException(status_code=422, detail="No item_ids provided")
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    result = await McpMarkMentionsSeenUseCase().execute(
        McpMarkMentionsSeenCommand(board_id, item_ids), actor=actor, uow=uow,
    )
    return MarkMentionsSeenResponse(
        marked_count=result.marked_count, total_requested=result.total_requested,
    )


@router.get("/boards/{board_id}/me/mentions/summary", response_model=UnseenMentionsSummary)
async def get_my_unseen_mentions(
    board_id: str,
    principal: Principal = Depends(require_agent_principal),
    uow: PulseUnitOfWork = Depends(get_agent_board_unit_of_work),
) -> UnseenMentionsSummary:
    """Read unseen mention counts and recent Board activity for the agent."""
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    result = await McpGetUnseenSummaryUseCase().execute(
        McpGetUnseenSummaryCommand(board_id), actor=actor, uow=uow,
    )
    return UnseenMentionsSummary.model_validate(result.payload)


class PermissionsResponse(BaseModel):
    board_id: str
    preset_name: str | None
    flags: dict
    introduced_historical_authorities: dict[str, str] = Field(default_factory=dict)
    owner_review_required: bool = False
    review_reason: str | None = None

    model_config = {"from_attributes": True}


@router.get("/me/permissions", response_model=PermissionsResponse)
async def get_my_permissions(
    board_id: str = Query(..., description="Board to resolve permissions against"),
    user_id: str = Depends(require_user),
    realm_id: str | None = Depends(get_realm_id),
    uow: PulseUnitOfWork = Depends(get_unit_of_work),
) -> PermissionsResponse:
    """Return the authenticated operator's capabilities on an accessible board."""
    try:
        result = await GetMyPermissionsUseCase().execute(
            GetMyPermissionsCommand(board_id=board_id),
            actor=RESTAdapterContract.actor(
                user_id,
                realm_id=realm_id,
                board_id=board_id,
            ),
            uow=uow,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Board not found",
        ) from exc
    permissions = result.permissions
    introduced_historical_authorities = {
        leaf: authority
        for manifest in permission_introduction_manifests()
        for leaf, authority in manifest.historical_authorities
    }
    return PermissionsResponse(
        board_id=permissions.board_id,
        preset_name=permissions.preset_name,
        flags=permissions.flags,
        introduced_historical_authorities=introduced_historical_authorities,
        owner_review_required=permissions.owner_review_required,
        review_reason=permissions.review_reason,
    )
