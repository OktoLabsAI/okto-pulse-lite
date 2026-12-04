"""Assigned-agent REST destinations for native Knowledge Graph workflows."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from functools import partial
import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from core.application.use_cases.base import PermissionDeniedError
from core.application.use_cases.code_traceability_kg_access import (
    require_code_traceability_safe_arbitrary_query,
)
from core.application.use_cases.cognitive_readiness import (
    EvaluateCognitiveReadinessCommand,
    EvaluateCognitiveReadinessUseCase,
)
from core.domain.code_traceability_kg import CODE_TRACEABILITY_KG_READ_PERMISSIONS
from core.kg.blocking_io import run_blocking_graph_io
from core.kg.cognitive_pending_list import CognitivePendingListError, list_cognitive_pending_page
from core.kg.cognitive_pending_update import CognitivePendingUpdateError, update_agent_cognitive_pending_item
from core.kg.cognitive_readiness import CognitiveReadinessError, completion_would_block_done
from core.kg.graph_export import GraphExportError, export_board_jsonld
from core.kg.interfaces.graph_errors import GraphError, GraphQueryTimeout
from core.kg.interfaces.reflective_query import Adequacy, CriticAction
from core.kg.kg_service import KGToolError, get_kg_service, normalize_graph_layer
from core.kg.query_contract import (
    GraphLayer,
    parse_related_context_rel_types,
    validate_related_context_artifact_ref,
)
from core.kg.query_response_budget import KGNaturalQueryBoundaryGuard, round_kg_numbers
from core.kg.rebuild_audit import CognitiveItemListSurface, CognitiveItemStatus, CognitiveUnsafePayloadSurface
from core.kg.reflective_query import (
    ReflectiveQueryInputError, execute_reflective_query, run_budgeted_query, validate_reflective_query,
)
from core.kg.tier_power import TierPowerError, execute_cypher_read_only, execute_natural_query
from core.kg.tool_schemas import ContextHop, GlobalQueryResponse, GlobalResult, RelatedContextResponse
from core.mcp.kg_power_tools import schedule_cypher_hits
from core.mcp.kg_query_safety import KGCypherResponseSanitizer, annotate_truncation, resolve_cypher_max_rows
from core.ports.authentication import Principal
from core.ports.kg_query_policy import KGQueryPolicy
from pulse_lite.api import kg_routes as kg
from pulse_lite.api.auth_deps import require_agent_principal
from pulse_lite.api.deps import _request_unit_of_work, require_agent_board_access
from pulse_lite.api.kg_cognitive_pending import CognitivePendingCounts, CognitivePendingItem
from pulse_lite.inbound.rest_adapter import RESTAdapterContract


router = APIRouter(prefix="/kg", tags=["knowledge-graph"])
_BOARD = "/boards/{board_id}"
AgentPrincipal = Annotated[Principal, Depends(require_agent_principal)]


class NaturalQueryBody(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    nl_query: str
    limit: int = 20
    min_confidence: float = 0.5
    since: str = ""
    until: str = ""
    graph_layer: str = "canonical"
    timeout_ms: int | None = None


class CypherQueryBody(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    cypher: str
    params: dict[str, Any] | None = None
    max_rows: int = 0
    timeout_ms: int | None = None
    include_working: bool = False


class GlobalQueryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    board_id: str = ""
    nl_query: str = ""
    top_k: int = 10
    graph_layer: str = "canonical"


class ReflectiveQueryBody(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    nl_query: str
    limit: int = Field(20, ge=1, le=100, strict=True)
    min_confidence: float = Field(0.5, ge=0, le=1)
    graph_layer: str = "canonical"
    max_iterations: int = Field(3, ge=1, le=8, strict=True)
    deadline_ms: int | None = Field(None, ge=50, le=30_000, strict=True)
    budget_units: int = Field(10, ge=1, le=10_000, strict=True)


class ReflectiveQueryIteration(BaseModel):
    iteration: int
    query_hash: str
    adequacy: Adequacy
    action: CriticAction
    rationale: str
    rows_count: int
    result_digest: str
    retrieval_mode: str
    graph_version: str
    fixed_hops: int
    cost_units: int
    elapsed_ms: float
    critic_cache_hit: bool


class ReflectiveQueryBudget(BaseModel):
    used_units: int
    limit_units: int
    elapsed_ms: float
    deadline_ms: int


class ReflectiveQueryProvider(BaseModel):
    identity: str
    version: str


class ReflectiveQueryRetrieval(ReflectiveQueryProvider):
    graph_version: str


class ReflectiveQueryResponse(BaseModel):
    nodes: list[dict[str, Any]]
    total_matches: int
    accepted: bool
    final_adequacy: Adequacy
    terminal_reason: str
    stopped_reason: str
    iterations: list[ReflectiveQueryIteration]
    budget: ReflectiveQueryBudget
    critic: ReflectiveQueryProvider
    retrieval: ReflectiveQueryRetrieval
    applied_graph_layer: GraphLayer


class GraphExportPage(BaseModel):
    context: dict[str, str] = Field(alias="@context")
    board: str = Field(alias="pulse:board")
    graph: list[dict[str, Any]] = Field(alias="@graph")
    nodes_exported: int
    edges_exported: int
    next_cursor: str | None
    last_page: bool


class GraphExportResponse(JSONResponse):
    media_type = "application/ld+json"

    def render(self, content: Any) -> bytes:
        return json.dumps(content, sort_keys=True, default=str).encode("utf-8")


class CognitivePendingUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    consolidation_session_id: str | None = None
    reason: str | None = None
    summary_text: str | None = None
    outcome_type: str | None = None
    evidence_refs: list[str] | None = None
    generated_candidate_decision_ids: list[str] | None = None
    promoted_formal_decision_ids: list[str] | None = None


class UpdatedCognitivePendingItem(BaseModel):
    item_id: str
    source_ref: str
    artifact_type: str
    status: CognitiveItemStatus
    updated_at: str
    updated_by_agent_id: str
    consolidation_session_id: str | None
    reason_code: str | None
    outcome_type: str | None
    evidence_refs: list[str]
    generated_candidate_decision_ids: list[str]
    promoted_formal_decision_ids: list[str]


class CognitivePendingPageResponse(BaseModel):
    board_id: str
    selected_kg_generation_id: str | None
    counts: CognitivePendingCounts
    items: list[CognitivePendingItem]


class CognitivePendingUpdateResponse(BaseModel):
    board_id: str
    kg_generation_id: str
    updated: Literal[True]
    item: UpdatedCognitivePendingItem
    counts: CognitivePendingCounts


class CognitiveReadinessResponse(BaseModel):
    artifact_id: str
    ready: bool
    blocking: bool
    tier: str
    readiness_signal: str | None
    reason_code: str | None
    revisit_at: str | None
    detail: str
    readiness_effect: str
    precedence_explanation: dict[str, Any]
    would_block_done: bool
    enforcement_active: bool


async def _authorize_graph_read(
    request: Request, principal: Principal, board_id: str, operation: str,
) -> bool:
    scoped_principal = replace(principal, claims={
        **principal.claims,
        "permissions": ("board.read", operation, *CODE_TRACEABILITY_KG_READ_PERMISSIONS),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
    async with _request_unit_of_work(request, scoped_principal, write_intent=False, board_id=board_id) as uow:
        await require_agent_board_access(uow, principal, board_id)
        await kg._require_kg_operation(
            actor, operation=operation, uow=uow, board_id=board_id, require_board_read=True,
        )
        access = await kg._code_traceability_kg_read_access(actor=actor, board_id=board_id, uow=uow)
        return access.allowed


async def _board_query_policy(
    request: Request, principal: Principal, board_id: str, operation: str,
) -> KGQueryPolicy:
    scoped = replace(principal, claims={
        **principal.claims,
        "permissions": ("board.read", operation, *CODE_TRACEABILITY_KG_READ_PERMISSIONS),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped, board_id=board_id)
    async with _request_unit_of_work(request, scoped, write_intent=False, board_id=board_id) as uow:
        board = await require_agent_board_access(uow, principal, board_id)
        await kg._require_kg_operation(
            actor, operation=operation, uow=uow, board_id=board_id, require_board_read=True,
        )
        access = await kg._code_traceability_kg_read_access(actor=actor, board_id=board_id, uow=uow)
        try:
            require_code_traceability_safe_arbitrary_query(access)
        except PermissionDeniedError as exc:
            raise RESTAdapterContract.http_error(exc) from exc
        return KGQueryPolicy.from_settings(board.settings)


def _native_query_problem(exc: GraphError | TierPowerError | ValueError) -> JSONResponse:
    if isinstance(exc, GraphQueryTimeout):
        return kg._problem(504, "timeout", "Query exceeded its native execution deadline", "timeout")
    if isinstance(exc, GraphError):
        return kg._graph_problem(exc)
    if isinstance(exc, TierPowerError):
        code = exc.code
        status = 400 if code in {"invalid_param", "invalid_cypher", "unsafe_cypher"} else 503
        return kg._problem(status, code, exc.message, code)
    return kg._problem(400, "invalid_param", str(exc), "invalid_param")


@router.post(f"{_BOARD}/query/natural", response_model=dict[str, Any])
async def query_natural(board_id: str, body: NaturalQueryBody, request: Request, principal: AgentPrincipal):
    """Run the native deterministic language search for an assigned Board."""
    try:
        policy = await _board_query_policy(request, principal, board_id, "kg.power.natural")
        rejection = KGNaturalQueryBoundaryGuard().check(body.nl_query)
        if rejection is not None:
            raise HTTPException(422, detail={
                "code": rejection["error"], "message": rejection["detail"],
                **{key: value for key, value in rejection["rejection"].items() if key != "reason"},
            })
        result = await run_budgeted_query(
            board_id, policy.effective_timeout(body.timeout_ms),
            partial(
                execute_natural_query, board_id, body.nl_query, limit=body.limit,
                min_confidence=body.min_confidence, since=body.since or None,
                until=body.until or None, graph_layer=body.graph_layer,
            ),
        )
        return Response(json.dumps(round_kg_numbers(result), default=str), media_type="application/json")
    except (GraphError, TierPowerError, ValueError) as exc:
        return _native_query_problem(exc)


@router.post(f"{_BOARD}/query/cypher", response_model=dict[str, Any])
async def query_agent_cypher(board_id: str, body: CypherQueryBody, request: Request, principal: AgentPrincipal):
    """Run a native read-only Cypher query with the agent result projection."""
    try:
        policy = await _board_query_policy(request, principal, board_id, "kg.power.cypher")
        timeout_ms = policy.effective_timeout(body.timeout_ms)
        row_limit, error = resolve_cypher_max_rows(body.max_rows)
        if error is not None:
            raise HTTPException(422, detail={
                "code": error["error"], "message": error["detail"],
                "requested_max_rows": error["requested_max_rows"], "hard_cap": error["hard_cap"],
            })
        result = await run_budgeted_query(
            board_id, timeout_ms,
            partial(
                execute_cypher_read_only, board_id, body.cypher, body.params,
                max_rows=row_limit, timeout_ms=timeout_ms, include_working=body.include_working,
            ),
        )
        schedule_cypher_hits(board_id, result)
        safe = annotate_truncation(KGCypherResponseSanitizer().sanitize(result), row_limit)
        return Response(json.dumps(round_kg_numbers(safe), default=str), media_type="application/json")
    except (GraphError, TierPowerError, ValueError) as exc:
        return _native_query_problem(exc)


@router.post("/query/global", response_model=GlobalQueryResponse)
async def query_agent_global(body: GlobalQueryBody, request: Request, principal: AgentPrincipal):
    """Search discovery digests within explicitly assigned Boards."""
    async with _request_unit_of_work(request, principal, write_intent=False) as uow:
        if body.board_id:
            board = await require_agent_board_access(uow, principal, body.board_id)
            allowed = {board.id}
        else:
            assignments = await uow.services.agent_authentication.list_accessible_board_ids_for_agent(
                principal.subject,
            )
            allowed = set()
            for identity in assignments:
                board = await uow.boards.get(identity)
                if board is not None and (board.realm_id or principal.realm_id) == principal.realm_id:
                    allowed.add(identity)
    try:
        layer = normalize_graph_layer(body.graph_layer)
        rows = await run_blocking_graph_io(
            partial(
                get_kg_service().query_global, body.nl_query, user_boards=sorted(allowed),
                top_k=body.top_k, graph_layer=layer,
            ),
            task_name="lite.kg.query.global",
        )
    except KGToolError as exc:
        return kg._handle_kg_error(exc)
    except GraphError as exc:
        return _native_query_problem(exc)
    results = [GlobalResult(**row) for row in rows if row.get("board_id") in allowed]
    return GlobalQueryResponse(results=results, count=len(results), applied_graph_layer=layer)


@router.get(f"{_BOARD}/export/jsonld", response_model=GraphExportPage, response_class=GraphExportResponse)
async def export_jsonld(
    board_id: str, request: Request, principal: AgentPrincipal,
    cursor: str = "", page_size: int = 200,
):
    """Export one read-only JSON-LD page of the assigned Board with native provenance."""
    include_code = await _authorize_graph_read(request, principal, board_id, "kg.query.global")
    read = partial(
        export_board_jsonld, board_id, cursor=cursor or None,
        page_size=max(1, min(page_size, 1000)), include_code_traceability=include_code,
    )
    try:
        return await asyncio.wait_for(
            run_blocking_graph_io(read, task_name=f"community.kg.export:{board_id}"),
            timeout=60,
        )
    except GraphExportError as error:
        raise HTTPException(503, detail={
            "code": error.code, "message": "Board graph could not be exported",
        }) from error
    except TimeoutError as error:
        raise HTTPException(504, detail={
            "code": "kg_export_timeout", "message": "Board graph export exceeded its deadline",
        }) from error


@router.get(f"{_BOARD}/related-context", response_model=RelatedContextResponse)
async def get_related_context(
    board_id: str, request: Request, principal: AgentPrincipal, artifact_id: str,
    min_confidence: float = 0.5, max_rows: int = 100, rel_types: str = "",
    direction: str = "both", max_depth: int = 2, graph_layer: str = "canonical",
):
    """Read the native bounded graph neighborhood of a Spec or Card reference."""
    include_code = await _authorize_graph_read(request, principal, board_id, "kg.query.related_context")
    try:
        layer = normalize_graph_layer(graph_layer)
        ref_error = validate_related_context_artifact_ref(artifact_id)
        if ref_error:
            raise HTTPException(422, detail={
                "code": "invalid_artifact_ref", "message": ref_error,
                "supported": ["spec:<uuid>", "card:<uuid>"],
                "examples": ["spec:11111111-1111-1111-1111-111111111111"],
            })
        read = partial(
            get_kg_service().get_related_context,
            board_id, artifact_id, min_confidence=min_confidence, max_rows=max_rows,
            rel_types=parse_related_context_rel_types(rel_types), direction=direction,
            max_depth=max_depth, graph_layer=layer, include_code_traceability=include_code,
        )
        rows = await run_blocking_graph_io(read, task_name=f"community.kg.related-context:{board_id}")
        return RelatedContextResponse(
            context=[ContextHop(**row) for row in rows], count=len(rows), applied_graph_layer=layer,
        )
    except ValueError as error:
        raise HTTPException(422, detail={"code": "invalid_argument", "message": str(error)}) from error
    except KGToolError as error:
        return kg._handle_kg_error(error)
    except GraphError as error:
        return kg._graph_problem(error)


@router.post(f"{_BOARD}/query/reflective", response_model=ReflectiveQueryResponse)
async def query_reflective(
    board_id: str, body: ReflectiveQueryBody, request: Request, principal: AgentPrincipal,
):
    """Run the native bounded retrieval and critic loop for an assigned Board."""
    scoped_principal = replace(principal, claims={
        **principal.claims,
        "permissions": ("board.read", "kg.power.natural", *CODE_TRACEABILITY_KG_READ_PERMISSIONS),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
    try:
        async with _request_unit_of_work(request, scoped_principal, write_intent=False, board_id=board_id) as uow:
            board = await require_agent_board_access(uow, principal, board_id)
            await kg._require_kg_operation(
                actor, operation="kg.power.natural", uow=uow, board_id=board_id, require_board_read=True,
            )
            access = await kg._code_traceability_kg_read_access(actor=actor, board_id=board_id, uow=uow)
            require_code_traceability_safe_arbitrary_query(access)
            arguments = validate_reflective_query(board_id, **body.model_dump())
            policy = KGQueryPolicy.from_settings(board.settings)
            accessible_boards = await uow.services.agent_authentication.list_accessible_board_ids_for_agent(
                principal.subject,
            )
        return await execute_reflective_query(
            board_id, arguments, policy, agent_id=principal.subject, accessible_boards=accessible_boards,
        )
    except PermissionDeniedError as exc:
        raise RESTAdapterContract.http_error(exc) from exc
    except ReflectiveQueryInputError as exc:
        raise HTTPException(422, detail={"code": exc.code, "message": str(exc), **exc.details}) from exc
    except KGToolError as exc:
        raise HTTPException(422, detail={"code": exc.code, "message": exc.message, "details": exc.details}) from exc
    except GraphQueryTimeout as exc:
        raise HTTPException(504, detail={"code": "timeout", "message": "Reflective query exceeded its deadline"}) from exc
    except GraphError as exc:
        return kg._graph_problem(exc)
    except TierPowerError as exc:
        raise HTTPException(503, detail={"code": exc.code, "message": exc.message, "details": exc.details}) from exc
    except (RuntimeError, TypeError, ValueError) as exc:
        raise HTTPException(503, detail={
            "code": "reflective_provider_unavailable",
            "message": "Reflective KG providers are unavailable or invalid",
        }) from exc


@router.get(f"{_BOARD}/cognitive-readiness/evaluate", response_model=CognitiveReadinessResponse)
async def evaluate_cognitive_readiness(
    board_id: str, request: Request, principal: AgentPrincipal,
    source_ref: str, kg_generation_id: str | None = None,
) -> CognitiveReadinessResponse:
    """Evaluate one artifact against the assigned Board's native readiness state."""
    scoped_principal = replace(principal, claims={
        **principal.claims, "permissions": ("board.read", "kg.operations.cognitive.read"),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
    try:
        async with _request_unit_of_work(request, scoped_principal, write_intent=False, board_id=board_id) as uow:
            await require_agent_board_access(uow, principal, board_id)
            result = await EvaluateCognitiveReadinessUseCase().execute(
                EvaluateCognitiveReadinessCommand(
                    board_id,
                    source_ref=source_ref,
                    kg_generation_id=kg_generation_id or None,
                    has_reusable_cognition=source_ref.split(":", 1)[0].lower() not in ("task", "test"),
                ),
                actor=actor,
                uow=uow,
            )
    except PermissionDeniedError as exc:
        raise RESTAdapterContract.http_error(exc) from exc
    except CognitiveReadinessError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.to_dict()) from exc

    verdict = result.verdict
    return CognitiveReadinessResponse(
        **verdict.to_api(),
        would_block_done=completion_would_block_done(verdict, result.enforcement_active),
        enforcement_active=result.enforcement_active,
    )


_LIST_ERROR_STATUS = {
    "invalid_status": 400, "generation_not_found": 404, "cognitive_pending_unavailable": 503,
}


@router.get(f"{_BOARD}/cognitive-pending/items", response_model=CognitivePendingPageResponse)
async def get_cognitive_pending_page(
    board_id: str, request: Request, principal: AgentPrincipal,
    kg_generation_id: str | None = None, status: str | None = None,
    limit: int = 100, offset: int = 0, status_filter: str | None = None,
):
    """Read the assigned Board's pending ledger with counts for the returned page."""
    operation = "kg.operations.cognitive.read"
    scoped_principal = replace(principal, claims={
        **principal.claims, "permissions": ("board.read", operation),
    })
    actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
    async with _request_unit_of_work(request, scoped_principal, write_intent=False, board_id=board_id) as uow:
        await require_agent_board_access(uow, principal, board_id)
        await kg._require_kg_operation(
            actor, operation=operation, uow=uow, board_id=board_id, require_board_read=True,
        )
    try:
        return await run_blocking_graph_io(
            partial(
                list_cognitive_pending_page,
                board_id=board_id, surface=CognitiveItemListSurface.REST,
                kg_generation_id=kg_generation_id, status=status, limit=limit, offset=offset,
                status_filter=status_filter,
            ),
            task_name=f"lite.kg.cognitive_pending.read:{board_id}",
        )
    except CognitivePendingListError as exc:
        raise HTTPException(
            status_code=_LIST_ERROR_STATUS.get(exc.code, 422),
            detail={"code": exc.code, "message": str(exc), **exc.details},
        ) from exc


_UPDATE_ERROR_STATUS = {"item_not_found": 404, "human_only_reason_code": 403, "store_error": 503}


@router.patch(
    f"{_BOARD}/cognitive-pending/generations/{{kg_generation_id}}/items/{{item_id}}",
    response_model=CognitivePendingUpdateResponse,
)
async def update_cognitive_pending_item(
    board_id: str, kg_generation_id: str, item_id: str,
    body: CognitivePendingUpdateBody, request: Request, principal: AgentPrincipal,
):
    """Update one pending item and return the generation's counts."""
    async with _request_unit_of_work(request, principal, write_intent=False, board_id=board_id) as uow:
        await require_agent_board_access(uow, principal, board_id)
        scoped_principal = replace(principal, claims={**principal.claims, "permissions": ("kg.session.commit",)})
        actor = RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)
        await kg._require_kg_operation(actor, operation="kg.session.commit", uow=uow, board_id=board_id)
    try:
        return update_agent_cognitive_pending_item(
            board_id=board_id, kg_generation_id=kg_generation_id, item_id=item_id,
            agent_id=principal.subject, surface=CognitiveUnsafePayloadSurface.REST_UPDATE, **body.model_dump(),
        )
    except CognitivePendingUpdateError as exc:
        raise HTTPException(_UPDATE_ERROR_STATUS.get(exc.code, 422), detail={
            "code": exc.code, "message": str(exc), **exc.details,
        }) from exc
    except RuntimeError as exc:
        raise HTTPException(503, detail={
            "code": "cognitive_pending_unavailable", "message": "Cognitive pending ledger unavailable",
        }) from exc
