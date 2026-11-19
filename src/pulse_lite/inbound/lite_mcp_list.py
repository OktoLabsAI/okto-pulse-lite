"""Scoped Lite work lists using the Core pagination catalog."""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import re
from typing import Literal

from pydantic import Field

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.entity_pagination import (
    ListEntityPageCommand, ListEntityUseCase, SURFACES,
)
from core.models.spec_coverage_query import Closed
from core.ports.application_persistence import PAGE_OFFSET_MAX, ApplicationFilter, PageRequest
from core.repositories import PulseUnitOfWork
from pulse_lite.api.pagination import board_scope, search_groups
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET, read_entity


BoardWorkType = Literal["story", "ideation", "refinement", "spec", "task", "test", "bug"]
_SURFACE_BY_TYPE = {
    "story": "story_list",
    "ideation": "ideation_list",
    "refinement": "refinement_board",
    "spec": "spec_list",
    **dict.fromkeys(CARD_TYPE_BY_TARGET, "card_list"),
}


class LiteWorkListFilter(Closed):
    status: str | None = Field(default=None, min_length=1, max_length=255)
    query: str | None = Field(default=None, min_length=1, max_length=500)
    parent_id: str | None = Field(default=None, min_length=1, max_length=255)
    assignee_id: str | None = Field(default=None, min_length=1, max_length=255)
    include_archived: bool = False


class LiteWorkListItem(Closed):
    id: str
    board_id: str
    entity_type: BoardWorkType
    title: str
    status: str
    assignee_id: str | None
    parent_id: str | None
    archived: bool
    updated_at: datetime


async def list_board_work(
    *,
    board_id: str,
    entity_type: BoardWorkType,
    actor: ActorContext,
    uow: PulseUnitOfWork,
    filter: LiteWorkListFilter | None = None,
    cursor: str | None = None,
    limit: int = 25,
    projection: Literal["summary", "full"] = "summary",
) -> dict:
    if projection not in {"summary", "full"}:
        raise ValueError("list_projection_unsupported")
    max_limit = 25 if projection == "full" else 100
    if type(limit) is not int or not 1 <= limit <= max_limit:
        raise ValueError("list_limit_invalid")
    filter = filter or LiteWorkListFilter()
    surface_name = _SURFACE_BY_TYPE.get(entity_type)
    if surface_name is None:
        raise ValueError("list_entity_type_unsupported")
    surface = SURFACES[surface_name]
    parent_field = {
        "story": "topic_id", "refinement": "ideation_id", "spec": "refinement_id", "card": "spec_id",
    }.get(surface.entity)
    if filter.parent_id and surface.entity != "refinement" and parent_field not in surface.filter_fields:
        raise ValueError("list_parent_filter_unsupported")
    if filter.assignee_id and "assignee_id" not in surface.filter_fields:
        raise ValueError("list_assignee_filter_unsupported")
    scope = board_scope(board_id, include_archived=filter.include_archived)
    if filter.parent_id and surface.entity == "refinement":
        surface_name = "refinement_list"
        scope += (ApplicationFilter("ideation_id", "eq", filter.parent_id),)
    filters = [
        ApplicationFilter(field, "eq", value)
        for field, value in (
            ("status", filter.status),
            ("card_type", CARD_TYPE_BY_TARGET.get(entity_type)),
            ("assignee_id", filter.assignee_id),
            (parent_field, filter.parent_id if surface.entity != "refinement" else None),
        )
        if field is not None and value is not None
    ]
    search_fields = ("title", "description")
    if entity_type == "story":
        search_fields += ("actor", "goal", "benefit")
    identity = [
        actor.realm_id, actor.source, actor.actor_id, board_id, entity_type, projection, limit,
        filter.model_dump(mode="json"),
    ]
    fingerprint = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    offset = 0
    if cursor is not None:
        match = re.fullmatch(r"list-v1:([0-9a-f]{64}):([1-9][0-9]{0,8})", cursor)
        if match is None or match[1] != fingerprint or int(match[2]) > PAGE_OFFSET_MAX:
            raise ValueError("list_cursor_invalid")
        offset = int(match[2])

    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"), PermissionRequirement(f"{surface.entity}.entity.read"),
        uow=uow, board_id=board_id,
    )
    page = (await ListEntityUseCase().execute(ListEntityPageCommand(PageRequest(
        surface=surface_name,
        scope=scope,
        offset=offset,
        limit=limit,
        filters=tuple(filters),
        any_groups=search_groups(filter.query, search_fields),
    )), uow=uow)).page

    items = []
    for record in page.items:
        row = record.values
        if row["board_id"] != board_id:
            raise ValueError("list_scope_mismatch")
        if projection == "full":
            item = await read_entity(
                board_id=board_id, target_type=entity_type, target_id=row["id"],
                actor=actor, uow=uow, profile="full",
            )
            items.append(item["result"])
        else:
            item = LiteWorkListItem(
                id=row["id"], board_id=row["board_id"], entity_type=entity_type,
                title=row["title"], status=row["status"], assignee_id=row["assignee_id"],
                parent_id=row.get(parent_field), archived=row["archived"], updated_at=row["updated_at"],
            )
            items.append(item.model_dump(mode="json"))
    next_offset = page.offset + len(items)
    next_cursor = None
    if items and next_offset < page.total_filtered and next_offset <= PAGE_OFFSET_MAX:
        next_cursor = f"list-v1:{fingerprint}:{next_offset}"
    return {"items": items, "next_cursor": next_cursor, "total_hint": page.total_filtered}
