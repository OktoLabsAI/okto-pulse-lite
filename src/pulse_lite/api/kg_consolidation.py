"""Board-scoped access to the original agent consolidation session workflow."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict

from core.application.use_cases import (
    BeginConsolidationCommand,
    BeginConsolidationUseCase,
    ProposeReconciliationCommand,
    ProposeReconciliationUseCase,
)
from core.application.use_cases.base import ActorContext, PermissionDeniedError
from core.application.use_cases.code_traceability_kg_access import (
    EvaluateCodeTraceabilityKGReadAccessUseCase,
    require_code_traceability_safe_arbitrary_query,
)
from core.domain.code_traceability_kg import CODE_TRACEABILITY_KG_READ_PERMISSIONS
from core.kg.consolidation_transaction import commit_consolidation_transaction, record_consolidation_hold
from core.kg.primitives import (
    KGPrimitiveError,
    abort_consolidation,
    add_edge_candidate,
    add_node_candidate,
    get_similar_nodes,
)
from core.kg.schemas import (
    AbortConsolidationRequest,
    AbortConsolidationResponse,
    AddEdgeCandidateRequest,
    AddEdgeCandidateResponse,
    AddNodeCandidateRequest,
    AddNodeCandidateResponse,
    BeginConsolidationRequest,
    BeginConsolidationResponse,
    CommitConsolidationRequest,
    CommitConsolidationResponse,
    EdgeCandidate,
    GetSimilarNodesRequest,
    GetSimilarNodesResponse,
    NodeCandidate,
    ProposeReconciliationRequest,
    ProposeReconciliationResponse,
    PublicEdgeCandidate,
    ReconciliationHint,
)
from core.ports.authentication import Principal
from core.repositories import UnitOfWorkFactory
from core.services.application_kg import GuardedWriteError, require_open_consolidation_session
from pulse_lite.api.auth_deps import require_agent_principal
from pulse_lite.api.deps import _request_unit_of_work, get_unit_of_work_factory, require_agent_board_access
from pulse_lite.inbound.rest_adapter import RESTAdapterContract


class _ConsolidationRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validate(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # Candidate bodies can contain substantial artifact content.
                errors = [
                    {key: error[key] for key in ("loc", "type", "msg")}
                    for error in exc.errors()
                ]
                return await request_validation_exception_handler(request, RequestValidationError(errors))

        return validate


router = APIRouter(
    prefix="/kg/boards/{board_id}/consolidation/sessions",
    tags=["knowledge-graph"],
    route_class=_ConsolidationRoute,
)


class _RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BeginSessionBody(_RequestBody):
    artifact_type: str
    artifact_id: str
    raw_content: str
    deterministic_candidates: list[NodeCandidate] | None = None


class AddNodeBody(_RequestBody):
    candidate: NodeCandidate


class AddEdgeBody(_RequestBody):
    candidate: PublicEdgeCandidate


class CommitSessionBody(_RequestBody):
    summary_text: str | None = None
    agent_overrides: dict[str, ReconciliationHint] | None = None


class AbortSessionBody(_RequestBody):
    reason: str | None = None


async def require_consolidation_actor(
    request: Request,
    board_id: str,
    principal: Principal = Depends(require_agent_principal),
) -> ActorContext:
    # Release the authorization read before the native coordinator acquires
    # the graph writer and opens its relational acknowledgment transaction.
    async with _request_unit_of_work(request, principal, write_intent=False, board_id=board_id) as uow:
        await require_agent_board_access(uow, principal, board_id)
    scoped_principal = replace(principal, claims={
        **principal.claims,
        "permissions": CODE_TRACEABILITY_KG_READ_PERMISSIONS,
    })
    return RESTAdapterContract.actor_from_principal(scoped_principal, board_id=board_id)


SessionActor = Annotated[ActorContext, Depends(require_consolidation_actor)]
SessionUnitOfWorkFactory = Annotated[UnitOfWorkFactory, Depends(get_unit_of_work_factory)]


@contextmanager
def _session_errors(*, session_id: str | None = None):
    try:
        yield
    except KGPrimitiveError as exc:
        if exc.code in {"session_not_found", "session_ownership_mismatch"}:
            raise HTTPException(status_code=404, detail="Consolidation session not found") from exc
        raise HTTPException(status_code=409, detail={
            "code": exc.code, "message": exc.message, "session_id": exc.session_id,
            "retryable": exc.retryable, "details": exc.details,
        }) from exc
    except GuardedWriteError as exc:
        raise HTTPException(status_code=409, detail={
            "code": exc.code, "message": exc.message, "session_id": session_id,
            "retryable": exc.retryable, "details": exc.details,
        }) from exc
    except PermissionDeniedError as exc:
        raise RESTAdapterContract.http_error(exc) from exc


async def _require_board_session(
    board_id: str, session_id: str, actor: ActorContext, *, committing: bool = False,
) -> None:
    await require_open_consolidation_session(
        session_id, actor.actor_id, board_id=board_id, allow_pending_commit=committing,
    )


async def _require_graph_read(actor: ActorContext, board_id: str) -> None:
    access = await EvaluateCodeTraceabilityKGReadAccessUseCase().execute(actor=actor, board_id=board_id)
    require_code_traceability_safe_arbitrary_query(access)


@router.post("", response_model=BeginConsolidationResponse, status_code=201)
async def begin_session(
    board_id: str, payload: BeginSessionBody, actor: SessionActor, factory: SessionUnitOfWorkFactory,
) -> BeginConsolidationResponse:
    """Open a consolidation session owned by the authenticated agent."""
    request = BeginConsolidationRequest(
        board_id=board_id, artifact_type=payload.artifact_type, artifact_id=payload.artifact_id,
        raw_content=payload.raw_content, deterministic_candidates=payload.deterministic_candidates or [],
    )
    with _session_errors():
        async with factory(actor=actor) as uow:
            result = await BeginConsolidationUseCase().execute(
                BeginConsolidationCommand(request), actor=actor, uow=uow,
            )
        return result.resp


@router.post("/{session_id}/nodes", response_model=AddNodeCandidateResponse)
async def add_session_node(
    board_id: str, session_id: str, payload: AddNodeBody, actor: SessionActor,
) -> AddNodeCandidateResponse:
    """Add a node candidate to the owned session."""
    with _session_errors():
        await _require_board_session(board_id, session_id, actor)
        return await add_node_candidate(
            AddNodeCandidateRequest(session_id=session_id, candidate=payload.candidate), agent_id=actor.actor_id,
        )


@router.post("/{session_id}/edges", response_model=AddEdgeCandidateResponse)
async def add_session_edge(
    board_id: str, session_id: str, payload: AddEdgeBody, actor: SessionActor,
) -> AddEdgeCandidateResponse:
    """Add a public cognitive edge candidate to the owned session."""
    with _session_errors():
        await _require_board_session(board_id, session_id, actor)
        return await add_edge_candidate(
            AddEdgeCandidateRequest(
                session_id=session_id, candidate=EdgeCandidate.model_validate(payload.candidate.model_dump()),
            ),
            agent_id=actor.actor_id,
        )


@router.get("/{session_id}/nodes/{candidate_id}/similar", response_model=GetSimilarNodesResponse)
async def get_session_similar_nodes(
    board_id: str, session_id: str, candidate_id: str, actor: SessionActor,
    top_k: Annotated[int, Query(ge=1, le=50)] = 5,
    min_similarity: Annotated[float, Query(ge=0, le=1)] = 0.3,
) -> GetSimilarNodesResponse:
    """Find persisted graph nodes similar to a candidate in the owned session."""
    with _session_errors():
        await _require_board_session(board_id, session_id, actor)
        await _require_graph_read(actor, board_id)
        return await get_similar_nodes(
            GetSimilarNodesRequest(session_id=session_id, candidate_id=candidate_id,
                                   top_k=top_k, min_similarity=min_similarity),
            agent_id=actor.actor_id,
        )


@router.post("/{session_id}/reconciliation", response_model=ProposeReconciliationResponse)
async def reconcile_session(
    board_id: str, session_id: str, actor: SessionActor, factory: SessionUnitOfWorkFactory,
) -> ProposeReconciliationResponse:
    """Compute and record deterministic reconciliation hints for the session."""
    with _session_errors():
        await _require_board_session(board_id, session_id, actor)
        await _require_graph_read(actor, board_id)
        async with factory(actor=actor) as uow:
            result = await ProposeReconciliationUseCase().execute(
                ProposeReconciliationCommand(ProposeReconciliationRequest(session_id=session_id)), actor=actor, uow=uow,
            )
        return result.resp


@router.post("/{session_id}/commit", response_model=CommitConsolidationResponse)
async def commit_session(
    board_id: str, session_id: str, actor: SessionActor, factory: SessionUnitOfWorkFactory,
    payload: CommitSessionBody | None = None,
) -> CommitConsolidationResponse:
    """Commit the session through the native graph and relational writer fence."""
    body = payload or CommitSessionBody()
    request = CommitConsolidationRequest(
        session_id=session_id, summary_text=body.summary_text or None, agent_overrides=body.agent_overrides or {},
    )
    with _session_errors(session_id=session_id):
        await _require_board_session(board_id, session_id, actor, committing=True)
        await _require_graph_read(actor, board_id)
        try:
            return await commit_consolidation_transaction(
                request, board_id=board_id, actor=actor, unit_of_work_factory=lambda: factory,
            )
        except KGPrimitiveError as exc:
            record_consolidation_hold(board_id=board_id, actor_id=actor.actor_id, error=exc)
            raise


@router.post("/{session_id}/abort", response_model=AbortConsolidationResponse)
async def abort_session(
    board_id: str, session_id: str, actor: SessionActor, payload: AbortSessionBody | None = None,
) -> AbortConsolidationResponse:
    """Abort an open session without applying its candidates."""
    reason = payload.reason if payload is not None else None
    with _session_errors():
        await _require_board_session(board_id, session_id, actor)
        return await abort_consolidation(
            AbortConsolidationRequest(session_id=session_id, reason=reason or None),
            agent_id=actor.actor_id,
        )
