"""Record versioned Knowledge proposals with checked, board-local citations."""

from core.application.kg_runtime_access import require_global_discovery_runtime
from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.code_traceability_kg_access import EvaluateCodeTraceabilityKGReadAccessUseCase
from core.domain.delivery_inventory import delivery_digest
from core.kg.blocking_io import run_blocking_graph_io
from core.kg.schema_contract import NODE_TYPES
from core.kg.tier_power import read_graph_source_details
from pulse_lite.adapters.sqlalchemy_lite_knowledge import InvalidKnowledgeProposalRecord
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_knowledge import (
    _RESOURCE_PERMISSIONS, _RESOURCE_SCOPES, _effective_resource_rows, _graph_revision,
    _knowledge_graph_errors, _resource_read_allowed, _resource_revision,
    _resource_text, _run_board_query,
)
from pulse_lite.inbound.lite_mcp_progress import _accessible_board, _target
from pulse_lite.inbound.lite_mcp_read import read_entity


_PROPOSE = PermissionRequirement("kg.session.propose")
_GLOBAL_READ = PermissionRequirement("kg.query.global")


def _stale_source() -> LiteToolError:
    return LiteToolError("CONFLICT", "knowledge_source_changed", "Refresh the cited source revision and retry.", retryable=True)


async def _graph_citations(uow: CommunityUnitOfWork, actor: ActorContext, board, sources: list[dict]) -> dict:
    if not sources:
        return {}
    access = await EvaluateCodeTraceabilityKGReadAccessUseCase().execute(actor=actor, board_id=board.id, uow=uow)
    identities = list(dict.fromkeys(source["id"] for source in sources))
    details = await _run_board_query(board, lambda: read_graph_source_details(
        board.id, dict.fromkeys(NODE_TYPES, identities), graph_layer="canonical", include_code_traceability=access.allowed,
    ), task_name="lite.knowledge.citations")
    revisions = {}
    for (kind, identity), row in details.items():
        if identity in revisions:
            raise LiteToolError("CONFLICT", "knowledge_source_ambiguous", "The cited graph ID identifies multiple sources.")
        revisions[identity] = _graph_revision({"node_type": kind, **row})
    for identity in identities:
        if identity not in revisions:
            raise EntityNotFoundError("kg_node", identity)

    outdated = {
        source["id"]: source["revision"]
        for source in sources if "revision" in source and source["revision"] != revisions[source["id"]]
    }
    if not outdated:
        return revisions
    if not decide_authorization(actor, _GLOBAL_READ).allowed:
        raise _stale_source()
    runtime = require_global_discovery_runtime()
    # A global hit carries the digest's revision. Validate the digest in its
    # current Board link, then pin the canonical node already read above.
    result = await run_blocking_graph_io(lambda: runtime.execute(
        "MATCH (b:Board)-[:CONTAINS_DECISION]->(d:DecisionDigest) "
        "WHERE b.board_id = $board_id AND d.board_id = $board_id "
        "AND d.original_node_id IN $ids AND d.graph_layer = 'canonical' "
        "AND d.embedding IS NOT NULL AND (d.source_revoked IS NULL OR d.source_revoked = false) "
        "RETURN d.original_node_id, d.title, d.one_line_summary, d.node_type",
        {"board_id": board.id, "ids": sorted(outdated)},
    ), task_name="lite.knowledge.digest_citations")
    confirmed = {
        identity for identity, title, summary, kind in result.rows
        if outdated.get(identity) == _graph_revision({"title": title, "summary": summary, "node_type": kind})
    }
    if confirmed != outdated.keys():
        raise _stale_source()
    return revisions


async def _resolve_citation(
    source: dict, scope: dict, graph: dict, board, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict:
    kind, identity = source["type"], source["id"]
    if kind == "kg_node":
        revision = graph[identity]
        citation = {"type": kind, "id": identity, "revision": revision}
        if "revision" in source and source["revision"] != revision:
            citation["digest_revision"] = source["revision"]
        return citation
    if kind in _RESOURCE_PERMISSIONS or kind == "decision":
        owner = source.get("scope_ref", scope)
        if owner["type"] not in _RESOURCE_SCOPES or (kind == "decision" and owner["type"] != "spec"):
            raise LiteToolError("VALIDATION_ERROR", "knowledge_source_scope_required", "Supply the entity scope for this source.")
        context = await _target(board.id, owner["type"], owner["id"], actor, uow, board=board)
        if kind == "decision":
            row = next((item for item in context.entity.decisions or () if item.get("id") == identity), None)
            if row is None:
                raise EntityNotFoundError(kind, identity)
            revision = f"sha256:{delivery_digest(row)}"
        else:
            if not _resource_read_allowed(actor, context.native_kind, kind):
                raise PermissionDeniedError("The cited resource is unavailable to this credential.")
            async for row in _effective_resource_rows(uow, actor, context, kind):
                if row["representative_resource_id"] == identity:
                    revision = _resource_revision(row, _resource_text(row))
                    break
            else:
                raise EntityNotFoundError(kind, identity)
        return {
            "type": kind, "id": identity, "revision": revision,
            "scope_ref": {"type": context.kind, "id": context.entity.id},
        }

    target = await _target(board.id, kind, identity, actor, uow, board=board)
    result = await read_entity(
        board_id=board.id, target_type=target.kind, target_id=identity, actor=actor, uow=uow,
    )
    return {"type": target.kind, "id": identity, "revision": result["revision"]}


async def _resolve_citations(sources: list[dict], scope: dict, board, actor: ActorContext, uow: CommunityUnitOfWork) -> list[dict]:
    citations = []
    seen = set()
    with _knowledge_graph_errors():
        graph = await _graph_citations(uow, actor, board, [source for source in sources if source["type"] == "kg_node"])
        for source in sources:
            citation = await _resolve_citation(source, scope, graph, board, actor, uow)
            if source["type"] != "kg_node" and "revision" in source and source["revision"] != citation["revision"]:
                raise _stale_source()
            identity = (citation["type"], citation["id"])
            if identity in seen:
                raise LiteToolError("VALIDATION_ERROR", "duplicate_knowledge_source", "Cite each source once.")
            seen.add(identity)
            citations.append(citation)
    return citations


async def propose_knowledge(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_write()
    board_id = arguments["board_id"]
    board = await _accessible_board(board_id, actor, uow)
    await require_all(actor, _PROPOSE, uow=uow, board_id=board_id)
    key = {
        "board_id": board_id, "actor": actor, "operation": "pulse_knowledge_propose",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay

    scope = arguments["scope_ref"]
    target = await _target(board_id, scope["type"], scope["id"], actor, uow, board=board)
    canonical_scope = {"type": target.kind, "id": target.entity.id}
    citations = await _resolve_citations(arguments["source_refs"], canonical_scope, board, actor, uow)

    proposal = arguments["proposal"]
    supersedes = proposal.get("supersedes", [])
    if any(sum(citation["id"] == identity for citation in citations) != 1 for identity in supersedes):
        raise LiteToolError("VALIDATION_ERROR", "knowledge_replacement_uncited", "Each replacement must identify one cited source.")
    row = uow.lite_knowledge.propose(board_id=board_id, actor_id=actor.actor_id, plan={
        "title": proposal["title"].strip(), "body": proposal["body"], "scope_ref": canonical_scope,
        "source_refs": citations, "supersedes": supersedes, "revision": 1,
    })
    result = {"proposal": row, "revision": row["revision"], "status": row["status"]}
    uow.lite_progress.remember(**key, response=result)
    return result


async def read_knowledge_proposal(
    *, board_id: str, target_id: str, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict:
    await uow.begin_consistent_read()
    board = await _accessible_board(board_id, actor, uow)
    await require_all(actor, _PROPOSE, uow=uow, board_id=board_id)
    try:
        proposal = await uow.lite_knowledge.get(board_id=board_id, proposal_id=target_id)
    except InvalidKnowledgeProposalRecord as exc:
        raise LiteToolError("STORE_INCOMPATIBLE", "knowledge_proposal_integrity", "The stored Knowledge proposal failed its integrity check.") from exc
    if proposal is None:
        raise EntityNotFoundError("knowledge_proposal", target_id)
    if proposal["created_by"] != actor.actor_id:
        scope = proposal["scope_ref"]
        await read_entity(board_id=board.id, target_type=scope["type"], target_id=scope["id"], actor=actor, uow=uow)
        sources = [{key: value for key, value in source.items() if key in {"type", "id", "scope_ref"}}
                   for source in proposal["source_refs"]]
        await _resolve_citations(sources, scope, board, actor, uow)
    return {
        "result": proposal, "revision": proposal["revision"],
        "provenance": [{"type": "knowledge_proposal", "id": target_id}],
    }
