"""Search the native graph and entity resource projections over Lite MCP."""

import re
from collections.abc import Mapping
from contextlib import contextmanager

from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.code_traceability_kg_access import (
    EvaluateCodeTraceabilityKGReadAccessUseCase,
    require_code_traceability_safe_arbitrary_query,
)
from core.application.use_cases.operational_rest import GetEffectiveResourcesCommand, GetEffectiveResourcesUseCase
from core.composition import RuntimeProviderMissing
from core.domain.delivery_inventory import delivery_digest
from core.kg.blocking_io import run_blocking_graph_io
from core.kg.interfaces.graph_errors import GraphError, GraphQueryResourceLimit, GraphQueryTimeout, GraphUnavailable
from core.kg.interfaces.registry import get_kg_registry
from core.kg.query_response_budget import enforce_query_response_budget
from core.kg.tier_power import TierPowerError, execute_natural_query
from core.ports.kg_query_policy import KGQueryPolicy
from core.repositories import PulseUnitOfWork
from core.services.application_kg import query_global
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _load_target_entity, _target


_GRAPH_WINDOW = 100
_EXCERPT_LENGTH = 400
_TITLE_LENGTH = 160
_CURSOR = re.compile(r"knowledge-v1:([a-f0-9]{64}):([1-9][0-9]{0,8})")
_CARD_SCOPES = frozenset({"card", "task", "test", "bug"})
_RESOURCE_SCOPES = frozenset({"ideation", "refinement", "spec", *_CARD_SCOPES})
_RESOURCE_PERMISSIONS = {"knowledge_base": "knowledge", "architecture": "architecture", "mockup": "mockups"}


@contextmanager
def _knowledge_graph_errors():
    try:
        yield
    except GraphQueryTimeout as exc:
        raise LiteToolError("CONFLICT", "knowledge_search_timeout", "Knowledge retrieval reached its deadline.", retryable=True) from exc
    except GraphQueryResourceLimit as exc:
        raise LiteToolError("CONFLICT", "knowledge_search_budget", "Use a narrower Knowledge scope.") from exc
    except GraphUnavailable as exc:
        raise LiteToolError("CONFLICT", "knowledge_graph_unavailable", "The current Knowledge graph is unavailable.", retryable=True) from exc
    except (GraphError, RuntimeProviderMissing, TierPowerError) as exc:
        raise LiteToolError("STORE_INCOMPATIBLE", "knowledge_search_unavailable", "Knowledge retrieval is unavailable.") from exc


def _excerpt(content: str, terms: list[str]) -> str:
    text = " ".join(content.split())
    positions = [position for term in terms if (position := text.casefold().find(term)) >= 0]
    start = max(0, min(positions) - 60) if positions else 0
    return text[start:start + _EXCERPT_LENGTH]


def _hit(
    board_id: str, kind: str, identity: str, title: str, content: str, terms: list[str],
    *, revision: str, scope: dict | None = None,
) -> dict:
    return {
        "board_id": board_id, "title": title[:_TITLE_LENGTH], "excerpt": _excerpt(content, terms) or title[:_TITLE_LENGTH],
        "source_ref": {"type": kind, "id": identity}, "revision": revision,
        **({"scope_ref": scope} if scope else {}),
    }


def _graph_hit(board_id: str, row: dict, terms: list[str]) -> dict:
    title = str(row.get("title") or row.get("node_type") or "Knowledge").strip() or "Knowledge"
    content = str(row.get("content") or row.get("summary") or title)
    identity = str(row.get("node_id") or row["id"])
    return _hit(board_id, "kg_node", identity, title, content, terms, revision=_graph_revision(row))


def _graph_revision(row: dict) -> str:
    title = str(row.get("title") or row.get("node_type") or "Knowledge").strip() or "Knowledge"
    content = str(row.get("content") or row.get("summary") or title)
    fingerprint = delivery_digest([title, content, str(row.get("source_updated_at") or ""), row.get("source_artifact_ref")])
    return f"sha256:{fingerprint}"


async def _resolve_granted_board(uow: PulseUnitOfWork, actor: ActorContext, board_id: str) -> ActorContext | None:
    grants = uow.services.agent_authentication
    resolved = await grants.resolve_agent_permission_context(actor.actor_id, board_id=board_id)
    if resolved is None:
        return None
    scoped = ActorContext(
        actor.actor_id, actor.source, actor_name=actor.actor_name, actor_kind=actor.actor_kind,
        board_id=board_id, realm_scope=actor.realm_scope, realm_id=actor.realm_id, permissions=resolved.permissions,
    )
    return scoped if await load_accessible_board(uow, board_id, scoped) else None


async def _global_hits(uow: PulseUnitOfWork, actor: ActorContext, query: str, terms: list[str]) -> list[dict]:
    permission = PermissionRequirement("kg.query.global")
    await require_all(actor, permission, uow=uow)
    grants = uow.services.agent_authentication
    boards = await grants.list_accessible_board_ids_for_agent(actor.actor_id)
    allowed = []
    for identity in sorted(set(boards)):
        scoped = await _resolve_granted_board(uow, actor, identity)
        if scoped and all(decide_authorization(scoped, requirement).allowed
                          for requirement in (PermissionRequirement("board.read"), permission)):
            allowed.append(identity)
    if not allowed:
        return []

    def retrieve():
        return query_global(query, user_boards=allowed, top_k=_GRAPH_WINDOW, min_similarity=0.3, graph_layer="canonical")

    rows = await run_blocking_graph_io(retrieve, task_name="lite.knowledge.global")
    allowed_boards = set(allowed)
    return [_graph_hit(row["board_id"], row, terms) for row in rows if row.get("board_id") in allowed_boards]


async def _require_graph_sources(uow: PulseUnitOfWork, actor: ActorContext, board_id: str) -> None:
    access = await EvaluateCodeTraceabilityKGReadAccessUseCase().execute(actor=actor, board_id=board_id, uow=uow)
    require_code_traceability_safe_arbitrary_query(access)


async def _run_board_query(board, query, *, task_name: str):
    policy = KGQueryPolicy.from_settings(board.settings)
    execution = get_kg_registry().graph_query_execution
    if execution is None:
        raise LiteToolError("STORE_INCOMPATIBLE", "knowledge_query_unavailable", "The graph search runtime is unavailable.")

    def retrieve():
        with execution.scope(board.id, timeout_ms=policy.effective_timeout(None), existing_only=True):
            return query()

    return await run_blocking_graph_io(retrieve, task_name=task_name)


async def _board_hits(uow: PulseUnitOfWork, actor: ActorContext, board, query: str, terms: list[str]) -> list[dict]:
    await require_all(actor, PermissionRequirement("kg.power.natural"), uow=uow, board_id=board.id)
    await _require_graph_sources(uow, actor, board.id)
    result = await _run_board_query(board, lambda: enforce_query_response_budget(execute_natural_query(
        board.id, query, limit=_GRAPH_WINDOW, graph_layer="canonical", include_source_details=True,
    )), task_name="lite.knowledge.board")
    return [_graph_hit(board.id, hit, terms) for hit in result["nodes"]]


def _resource_read_allowed(actor: ActorContext, kind: str, resource_type: str) -> bool:
    section = _RESOURCE_PERMISSIONS[resource_type]
    return (kind == "card" and resource_type == "knowledge_base") or decide_authorization(
        actor, PermissionRequirement(f"{kind}.{section}.read"),
    ).allowed


async def _effective_resource_rows(uow: PulseUnitOfWork, actor: ActorContext, target, resource_type: str):
    reader = GetEffectiveResourcesUseCase()
    cursor = None
    while True:
        page = (await reader.execute(GetEffectiveResourcesCommand(
            target.board.id, target.native_kind, target.entity.id, "full", cursor, resource_type=resource_type,
        ), actor=actor, uow=uow)).data
        for row in page["items"]:
            if row.get("representative_resource_id") and not row.get("stale") and not row.get("superseded"):
                yield row
        cursor = page["next_cursor"]
        if cursor is None:
            break


def _resource_text(row: dict) -> str:
    body = row.get("body")
    if isinstance(body, Mapping):
        return "\n".join(value for key in (
            "description", "content", "global_description", "html_content", "mermaid_code",
        ) if isinstance(value := body.get(key), str))
    return body if isinstance(body, str) else ""


def _resource_revision(row: dict, content: str) -> str:
    return row.get("resource_version") or f"sha256:{delivery_digest([row.get('title'), content, row.get('provenance')])}"


async def _resource_hits(
    uow: PulseUnitOfWork, actor: ActorContext, board, scope: dict, terms: list[str],
) -> list[dict]:
    target = await _target(board.id, scope["type"], scope["id"], actor, uow, board=board)
    kind = target.native_kind
    scope_ref = {"type": target.kind, "id": target.entity.id}
    allowed = [
        resource_type for resource_type in _RESOURCE_PERMISSIONS
        if _resource_read_allowed(actor, kind, resource_type)
    ]
    if not allowed:
        raise PermissionDeniedError("Resource search requires read access to a resource kind.")
    ranked = []
    for resource_type in allowed:
        async for row in _effective_resource_rows(uow, actor, target, resource_type):
            title, identity = row.get("title"), row["representative_resource_id"]
            if not title:
                continue
            content = _resource_text(row)
            headline = title.casefold()
            available = f"{headline}\n{content.casefold()}"
            if not all(term in available for term in terms):
                continue
            revision = _resource_revision(row, content)
            hit = _hit(board.id, resource_type, identity, title, content, terms, revision=revision, scope=scope_ref)
            ranked.append((-sum(term in headline for term in terms), headline, resource_type, identity, hit))
    ranked.sort(key=lambda item: item[:4])
    return [item[4] for item in ranked]


async def search_knowledge(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    query = arguments["query"].strip()
    terms = list(dict.fromkeys(query.casefold().split()))
    scope = arguments.get("scope")
    cursor = arguments.get("cursor")
    match = _CURSOR.fullmatch(cursor) if cursor is not None else None
    if cursor is not None and match is None:
        raise LiteToolError("VALIDATION_ERROR", "knowledge_cursor_invalid", "The Knowledge cursor is invalid.")
    await uow.begin_consistent_read()
    board_id = arguments.get("board_id") or actor.board_id
    if scope and scope["type"] in _RESOURCE_SCOPES and board_id is None:
        kind = "card" if scope["type"] in _CARD_SCOPES else scope["type"]
        entity = await _load_target_entity(uow, kind, scope["id"])
        if entity is None or (scoped := await _resolve_granted_board(uow, actor, entity.board_id)) is None:
            raise EntityNotFoundError(kind, scope["id"])
        actor, board_id = scoped, entity.board_id

    with _knowledge_graph_errors():
        if board_id is None:
            hits = await _global_hits(uow, actor, query, terms)
        else:
            board = await _accessible_board(board_id, actor, uow)
            if scope and scope["type"] in _RESOURCE_SCOPES:
                hits = await _resource_hits(uow, actor, board, scope, terms)
            else:
                if scope and scope["id"] != board_id:
                    raise EntityNotFoundError("board", scope["id"])
                hits = await _board_hits(uow, actor, board, query, terms)
    limit = arguments.get("limit", 25)
    fingerprint = delivery_digest([actor.realm_id, actor.actor_id, board_id, query, scope, limit, hits])
    offset = int(match[2]) if match else 0
    if match and (match[1] != fingerprint or offset >= len(hits)):
        raise LiteToolError("CONFLICT", "knowledge_cursor_stale", "The Knowledge results changed. Read the first page again.", retryable=True)
    end = offset + limit
    return {"hits": hits[offset:end], "next_cursor": f"knowledge-v1:{fingerprint}:{end}" if end < len(hits) else None}
