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
from core.application.use_cases.mcp_board_crud import (
    McpListByBoardUseCase, McpListCardsByStatusCommand, McpListCardsByStatusUseCase,
)
from core.application.use_cases.mcp_mockups_copy_lists import McpListKnowledgeCommand, McpListKnowledgeUseCase
from core.application.use_cases.mcp_spec_crud import (
    McpListApiContractsCommand, McpListApiContractsUseCase,
    McpListBusinessRulesCommand, McpListBusinessRulesUseCase,
    McpListIntegrationRequirementsCommand, McpListIntegrationRequirementsUseCase,
    McpListObservabilityRequirementsCommand, McpListObservabilityRequirementsUseCase,
    McpListTestScenariosCommand, McpListTestScenariosUseCase,
)
from core.application.use_cases.operational_rest import GetEffectiveResourcesCommand, GetEffectiveResourcesUseCase
from core.domain.delivery_inventory import delivery_digest
from core.mcp.entity_projection import (
    native_board_page_command, project_native_api_contracts, project_native_board_page,
    project_native_business_rules, project_native_card_list, project_native_test_scenarios,
)
from core.models.schemas import TopicResponse
from core.models.spec_coverage_query import Closed
from core.ports.application_persistence import PAGE_OFFSET_MAX, ApplicationFilter, PageRequest
from core.repositories import PulseUnitOfWork
from core.services.spec_entity_canonicalization import spec_child_id, spec_child_text
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api.pagination import board_scope, search_groups
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET, read_entity
from pulse_lite.inbound.lite_mcp_resources import knowledge_read_scope


BoardWorkType = Literal["story", "ideation", "refinement", "spec", "task", "test", "bug"]
_SURFACE_BY_TYPE = {
    "topic": "mcp_topic_list",
    "story": "story_list",
    "ideation": "ideation_list",
    "refinement": "refinement_board",
    "spec": "spec_list",
    **dict.fromkeys(CARD_TYPE_BY_TARGET, "card_list"),
}
_SPEC_CHILD_FIELDS = {
    "requirement": {
        "functional": "functional_requirements",
        "technical": "technical_requirements",
        "business_rule": "business_rules",
        "api_contract": "api_contracts",
        "integration": "integration_requirements",
        "observability": "observability_requirements",
    },
    "criterion": {"acceptance_criterion": "acceptance_criteria"},
    "scenario": {"test_scenario": "test_scenarios"},
    "decision": {"decision": "decisions"},
}


class LiteWorkListFilter(Closed):
    status: str | None = Field(default=None, min_length=1, max_length=255)
    query: str | None = Field(default=None, min_length=1, max_length=500)
    parent_id: str | None = Field(default=None, min_length=1, max_length=255)
    assignee_id: str | None = Field(default=None, min_length=1, max_length=255)
    include_archived: bool = False
    kind: Literal["functional", "technical", "business_rule", "api_contract", "integration", "observability"] | None = None
    parent_type: Literal["ideation", "refinement", "spec", "card"] | None = None
    resource_type: Literal["knowledge_base", "architecture", "mockup"] | None = None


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
    entity_type: BoardWorkType | Literal["topic"],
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
    if filter.kind is not None:
        raise ValueError("list_kind_filter_unsupported")
    if filter.parent_type is not None or filter.resource_type is not None:
        raise ValueError("list_resource_filter_unsupported")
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
    if entity_type == "topic" and (filter.query or filter.status):
        raise ValueError("list_topic_filter_unsupported")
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
        if entity_type == "topic":
            items.append(TopicResponse.model_validate(row).model_dump(mode="json"))
        elif projection == "full":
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


async def list_spec_children(
    *,
    board_id: str,
    entity_type: Literal["requirement", "criterion", "scenario", "decision"],
    actor: ActorContext,
    uow: PulseUnitOfWork,
    filter: LiteWorkListFilter,
    cursor: str | None = None,
    limit: int = 25,
    projection: Literal["summary", "full"] = "summary",
) -> dict:
    """Page a copy of one Spec's authored collections in their persisted order."""
    if filter.parent_id is None:
        raise ValueError("list_parent_required")
    if filter.assignee_id is not None:
        raise ValueError("list_assignee_filter_unsupported")
    if filter.kind is not None and entity_type != "requirement":
        raise ValueError("list_kind_filter_unsupported")
    if filter.parent_type is not None or filter.resource_type is not None:
        raise ValueError("list_resource_filter_unsupported")
    result = await read_entity(
        board_id=board_id, target_type="spec", target_id=filter.parent_id,
        actor=actor, uow=uow, profile="full",
    )
    spec = result["result"]
    items = []
    content = []
    needle = filter.query.casefold() if filter.query else None
    for kind, field in _SPEC_CHILD_FIELDS[entity_type].items():
        if filter.kind is not None and filter.kind != kind:
            continue
        for item in spec.get(field) or ():
            child_id = spec_child_id(item)
            if child_id is None:
                raise ValueError("list_child_missing_identity")
            if item.get("archived") and not filter.include_archived:
                continue
            if filter.status is not None and item.get("status") != filter.status:
                continue
            title = spec_child_text(item)
            if needle is not None and needle not in f"{item.get('title') or ''} {title}".casefold():
                continue
            resolved = {
                "id": child_id, "spec_id": filter.parent_id, "entity_type": entity_type, "kind": kind,
                "title": item.get("title") or title, "status": item.get("status"),
            }
            if projection == "full":
                resolved["detail"] = item
            items.append(resolved)
            content.append(item)

    identity = [actor.realm_id, actor.source, actor.actor_id, board_id, entity_type, projection, limit,
                filter.model_dump(mode="json")]
    query_hash = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    revision = sha256(json.dumps([result["revision"], content], sort_keys=True).encode()).hexdigest()
    page, next_cursor = _page_revisioned_collection(
        items, query_hash=query_hash, revision=revision, cursor=cursor, limit=limit,
    )
    return {"items": page, "total_hint": len(items), "next_cursor": next_cursor}


def _page_revisioned_collection(
    items: list[dict], *, query_hash: str, revision: str, cursor: str | None, limit: int, offset: int = 0,
    namespace: str = "spec-list-v1",
) -> tuple[list[dict], str | None]:
    if cursor is not None:
        match = re.fullmatch(rf"{re.escape(namespace)}:([0-9a-f]{{64}}):([0-9a-f]{{64}}):([1-9][0-9]{{0,18}})", cursor)
        if match is None or match[1] != query_hash:
            raise ValueError("list_cursor_invalid")
        if match[2] != revision:
            raise ValueError("list_cursor_stale")
        offset = int(match[3])
        if offset >= len(items):
            raise ValueError("list_cursor_invalid")
    page = items[offset:offset + limit]
    end = offset + len(page)
    next_cursor = f"{namespace}:{query_hash}:{revision}:{end}" if end < len(items) else None
    return page, next_cursor


def _native_board_list_window(
    arguments: dict, actor: ActorContext, *, default_limit: int, cursor_namespace: str,
) -> tuple[int, int, str]:
    limit = arguments.get("limit", default_limit)
    offset = arguments.get("offset", 0)
    identity = [actor.realm_id, actor.source, actor.actor_id, arguments.get("board_id"), limit, arguments.get("filter", {})]
    fingerprint = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    prefix = f"{cursor_namespace}:{fingerprint}:"
    cursor = arguments.get("cursor")
    if cursor is not None:
        if not cursor.startswith(prefix):
            raise ValueError("list_cursor_invalid")
        suffix = cursor.removeprefix(prefix)
        if not re.fullmatch(r"[1-9][0-9]{0,18}", suffix) or int(suffix) > PAGE_OFFSET_MAX:
            raise ValueError("list_cursor_invalid")
        offset = int(suffix)
    return limit, offset, prefix


async def list_granted_boards(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    limit, offset, prefix = _native_board_list_window(
        arguments, actor, default_limit=25, cursor_namespace="board-directory-v1",
    )
    await uow.begin_consistent_read()
    await require_all(actor, PermissionRequirement("agent.board_access.read"), uow=uow)
    total, items = await uow.board_overview.list_granted_boards(actor.actor_id, offset=offset, limit=limit)
    end = offset + len(items)
    return {
        "items": items, "total_hint": total, "next_cursor": f"{prefix}{end}" if items and end < total else None,
        "agent_id": actor.actor_id, "agent_name": actor.actor_name,
    }


async def list_native_cards(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id = arguments["board_id"]
    filters = arguments.get("filter", {})
    limit, offset, prefix = _native_board_list_window(arguments, actor, default_limit=50, cursor_namespace="card-list-v1")
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"), PermissionRequirement("card.entity.read"),
        uow=uow, board_id=board_id,
    )
    include_archived = filters.get("include_archived", False)
    command = McpListCardsByStatusCommand(
        board_id, status=filters.get("status", ""), spec_id=filters.get("parent_id", ""),
        priority=filters.get("priority", ""), assignee_id=filters.get("assignee_id", ""),
        include_archived=include_archived, offset=offset, limit=limit,
    )
    result = await McpListCardsByStatusUseCase().execute(command, actor=actor, uow=uow)
    payload = project_native_card_list(result.data, offset=offset, limit=limit, include_archived=include_archived)
    meta = json.loads(json.dumps(payload, default=str))
    items = meta.pop("cards")
    next_offset = offset + len(items)
    total = meta["filtered_count"]
    next_cursor = f"{prefix}{next_offset}" if items and next_offset < total else None
    return {"items": items, "total_hint": total, "next_cursor": next_cursor, "card_page": meta}


async def list_native_board_entities(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id, kind = arguments["board_id"], arguments["entity_type"]
    limit, offset, prefix = _native_board_list_window(
        arguments, actor, default_limit=100, cursor_namespace=f"board-list-v1:{kind}",
    )
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), PermissionRequirement(f"{kind}.entity.read"),
                      uow=uow, board_id=board_id)

    filters = dict(arguments.get("filter", {}))
    if "parent_id" in filters:
        parent_key = "topic_id" if kind == "story" else "ideation_id"
        filters[parent_key] = filters.pop("parent_id")
    command = native_board_page_command(board_id, kind, filters, offset=offset, limit=limit)
    page = await McpListByBoardUseCase().execute(command, actor=actor, uow=uow)
    payload = project_native_board_page(command, page.data)
    meta = json.loads(json.dumps(payload, default=str))
    items = meta.pop("items")
    next_offset = offset + len(items)
    total = meta["total"]
    next_cursor = f"{prefix}{next_offset}" if items and next_offset < total else None
    return {"items": items, "total_hint": total, "next_cursor": next_cursor, "board_page": meta}


async def list_native_spec_children(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id = arguments["board_id"]
    entity_type = arguments["entity_type"]
    filters = arguments["filter"]
    spec_id = filters["parent_id"]
    kind = filters["kind"] if entity_type == "requirement" else "test_scenario"
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    permissions = [PermissionRequirement("board.read"), PermissionRequirement("spec.entity.read")]
    if kind in {"integration", "observability"}:
        permissions.append(PermissionRequirement(f"spec.{kind}_requirements.read"))
    await require_all(actor, *permissions, uow=uow, board_id=board_id)

    scope = {"actor": actor, "uow": uow}
    metadata = None
    if kind == "test_scenario":
        scenario_list = await McpListTestScenariosUseCase().execute(McpListTestScenariosCommand(spec_id), **scope)
        metadata = project_native_test_scenarios(
            spec_id, scenario_list.all_scenarios, scenario_list.criteria, status=filters.get("status", ""),
            scenario_type=filters.get("scenario_type"), linked=filters.get("linked", ""), limit=None,
        )
        rows = metadata.pop("scenarios")
    else:
        include_inactive = filters.get("include_inactive", False)
        if kind == "business_rule":
            result = await McpListBusinessRulesUseCase().execute(McpListBusinessRulesCommand(spec_id, include_inactive), **scope)
            rows = project_native_business_rules(spec_id, result.rules, result.frs)["business_rules"]
        elif kind == "api_contract":
            result = await McpListApiContractsUseCase().execute(McpListApiContractsCommand(spec_id, include_inactive), **scope)
            rows = project_native_api_contracts(spec_id, result.contracts, result.existing_rules, result.frs, result.trs)["api_contracts"]
        elif kind == "integration":
            result = await McpListIntegrationRequirementsUseCase().execute(
                McpListIntegrationRequirementsCommand(spec_id, board_id, include_inactive), **scope,
            )
            rows = result.requirements
        else:
            result = await McpListObservabilityRequirementsUseCase().execute(
                McpListObservabilityRequirementsCommand(spec_id, board_id, include_inactive), **scope,
            )
            rows = result.requirements

    limit = arguments.get("limit", 50 if metadata is not None else 25)
    cursor = arguments.get("cursor")
    identity = [actor.realm_id, actor.source, actor.actor_id, board_id, entity_type, "native", limit, filters]
    query_hash = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    # Normalize legacy values with the same JSON fallback the native tools use.
    rows, metadata = json.loads(json.dumps([rows, metadata], default=str))
    revision = sha256(json.dumps([rows, metadata], sort_keys=True).encode()).hexdigest()
    offset = arguments.get("offset", 0)
    page, next_cursor = _page_revisioned_collection(
        rows, query_hash=query_hash, revision=revision, cursor=cursor, limit=limit, offset=offset,
    )
    items = []
    for row in page:
        child_id = spec_child_id(row)
        if child_id is None:
            raise LiteToolError("STORE_INCOMPATIBLE", "list_child_missing_identity", "The Spec collection contains a record without a stable ID.")
        items.append({
            "id": child_id, "spec_id": spec_id, "entity_type": entity_type, "kind": kind,
            "title": row.get("title") or spec_child_text(row), "status": row.get("status"), "detail": row,
        })
    payload = {"items": items, "total_hint": len(rows), "next_cursor": next_cursor}
    if metadata is not None:
        metadata["limit"] = limit
        metadata["offset"] = int(cursor.rsplit(":", 1)[1]) if cursor is not None else offset
        payload["scenario_coverage"] = metadata
    return payload


async def list_native_knowledge(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id, filters = arguments["board_id"], arguments["filter"]
    entity_type, entity_id = filters["parent_type"], filters["parent_id"]
    limit = arguments.get("limit", 25)
    mime_type = filters.get("mime_type")
    command = McpListKnowledgeCommand(board_id, entity_type, entity_id, {"mime_type": mime_type})
    async with knowledge_read_scope(board_id, entity_type, actor, uow):
        result = await McpListKnowledgeUseCase().execute(command, actor=actor, uow=uow)
    # Match the native transport conversion for values carried by older records.
    rows = json.loads(json.dumps(result.payload["knowledge_bases"], default=str))
    identity = [actor.realm_id, actor.source, actor.actor_id, board_id, entity_type, entity_id, mime_type or None, limit]
    page, next_cursor = _page_revisioned_collection(
        rows, query_hash=delivery_digest(identity), revision=delivery_digest(rows), cursor=arguments.get("cursor"),
        limit=limit, offset=arguments.get("offset", 0), namespace="knowledge-list-v1",
    )
    return {
        "items": page, "total_hint": result.payload["count"], "next_cursor": next_cursor,
        "knowledge_page": {"entity_type": result.payload["entity_type"], "entity_id": result.payload["entity_id"]},
    }


async def list_effective_resources(
    *,
    board_id: str,
    actor: ActorContext,
    uow: PulseUnitOfWork,
    filter: LiteWorkListFilter,
    cursor: str | None,
    limit: int | None,
    projection: Literal["summary", "full"],
) -> dict:
    if filter.parent_id is None or filter.parent_type is None:
        raise ValueError("list_resource_scope_required")
    if filter.status or filter.query or filter.assignee_id or filter.kind or filter.include_archived:
        raise ValueError("list_resource_filter_unsupported")
    await uow.begin_consistent_read()
    if await load_accessible_board(uow, board_id, actor) is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(
        actor, PermissionRequirement("board.read"),
        PermissionRequirement(f"{filter.parent_type}.entity.read"), uow=uow, board_id=board_id,
    )
    command = GetEffectiveResourcesCommand(
        board_id, filter.parent_type, filter.parent_id, projection, cursor, limit,
        filter.resource_type or "knowledge_base",
    )
    result = await GetEffectiveResourcesUseCase().execute(command, actor=actor, uow=uow)
    page = result.data
    fields = (
        "resource_type", "canonical_unique_resource_id", "versioned_projection_id", "root_id",
        "resource_version", "representative_resource_id", "title", "attachment_kind", "inherited",
        "provenance", "stale", "superseded", "relevance_links", "body", "body_ref", "body_omitted_reason",
    )
    return {
        "items": [{key: item[key] for key in fields if key in item} for item in page["items"]],
        "next_cursor": page["next_cursor"],
        "total_hint": page["total_count"],
    }
