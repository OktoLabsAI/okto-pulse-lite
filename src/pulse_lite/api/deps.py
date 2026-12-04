"""Shared FastAPI inbound dependencies (SaaS Refactor spec #04; R01B FR3).

``get_unit_of_work`` is the request-scoped persistence dependency for migrated
REST flows. The edition-owned ``UnitOfWorkFactory`` resolves both the realm and
the transaction lifecycle. The inbound adapter receives only the public UoW;
no database session, engine or repository implementation crosses this boundary.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import Depends, HTTPException, Request

from pulse_lite.api.auth_deps import require_agent_principal, require_code_traceability_principal, require_principal
from pulse_lite.inbound.rest_adapter import RESTAdapterContract
from core.domain.entities import Board
from core.domain.realm import LOCAL_REALM_ID
from core.ports.authentication import Principal
from core.ports.scheduler import SchedulerControl
from core.repositories import PulseUnitOfWork, UnitOfWorkFactory
from core.runtime_registry import resolve_unit_of_work_factory

# HTTP methods whose handlers mutate state.  Their unit of work acquires the
# SQLite write lock (``BEGIN IMMEDIATE``) before the handler's first read so
# two concurrent mutations of the same subject serialize instead of racing
# (read-stale -> write-stale+1).  Reads keep the deferred transaction.
WRITE_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def scheduler_control_from_request(request: Request) -> SchedulerControl | None:
    """Return the edition-owned scheduler port from the request composition."""
    composition = getattr(request.app.state, "runtime_composition", None)
    return (
        getattr(composition, "scheduler_control", None)
        if composition is not None
        else None
    )


async def get_unit_of_work(
    request: Request,
    principal: Principal = Depends(require_principal),
) -> AsyncIterator[PulseUnitOfWork]:
    """Yield one edition-owned UoW for the complete HTTP request."""
    # A request without a method (minimal test doubles) is never a write.
    request_method = str(getattr(request, "method", "") or "").upper()
    async with _request_unit_of_work(
        request, principal, write_intent=request_method in WRITE_HTTP_METHODS
    ) as uow:
        yield uow


async def get_read_unit_of_work(
    request: Request,
    principal: Principal = Depends(require_principal),
) -> AsyncIterator[PulseUnitOfWork]:
    """Yield a deferred UoW for commands that only read relational state.

    Runtime activation is an explicit POST with graph side effects, but no
    relational mutation. Its authorization reads must not reserve SQLite's
    writer slot for the duration of native graph work. Mutating routes retain
    ``get_unit_of_work`` and its pre-read write admission.
    """
    async with _request_unit_of_work(request, principal, write_intent=False) as uow:
        yield uow


async def get_code_traceability_unit_of_work(
    request: Request,
    board_id: str,
    principal: Principal = Depends(require_code_traceability_principal),
) -> AsyncIterator[PulseUnitOfWork]:
    """Check the agent's assigned board in the transaction used by the route."""
    async with _request_unit_of_work(
        request, principal, write_intent=request.method in WRITE_HTTP_METHODS,
        board_id=board_id,
    ) as uow:
        if principal.actor_kind == "agent" and not (
            await uow.services.agent_authentication.agent_has_board_access(principal.subject, board_id)
        ):
            raise HTTPException(status_code=404, detail={
                "code": "not_found",
                "message": "Board not found",
                "details": {},
                "remediation": [],
            })
        yield uow


async def get_agent_board_unit_of_work(
    request: Request,
    board_id: str,
    principal: Principal = Depends(require_agent_principal),
) -> AsyncIterator[PulseUnitOfWork]:
    """Bind an active agent and its Board assignment to the request transaction."""
    async with _request_unit_of_work(
        request, principal, write_intent=request.method in WRITE_HTTP_METHODS,
        board_id=board_id,
    ) as uow:
        await require_agent_board_access(uow, principal, board_id)
        yield uow


async def get_agent_unit_of_work(
    request: Request,
    principal: Principal = Depends(require_agent_principal),
) -> AsyncIterator[PulseUnitOfWork]:
    """Scope a request to the authenticated agent without resolving a Board."""
    async with _request_unit_of_work(
        request, principal, write_intent=request.method in WRITE_HTTP_METHODS,
    ) as uow:
        yield uow


async def require_agent_board_access(uow: PulseUnitOfWork, principal: Principal, board_id: str) -> Board:
    if not await uow.services.agent_authentication.agent_has_board_access(principal.subject, board_id):
        raise HTTPException(status_code=404, detail="Board not found")
    board = await uow.boards.get(board_id)
    if board is None or (board.realm_id or LOCAL_REALM_ID) != principal.realm_id:
        raise HTTPException(status_code=404, detail="Board not found")
    return board


@asynccontextmanager
async def _request_unit_of_work(
    request: Request,
    principal: Principal,
    *,
    write_intent: bool,
    board_id: str | None = None,
) -> AsyncIterator[PulseUnitOfWork]:
    factory = get_unit_of_work_factory(request)
    actor = RESTAdapterContract.actor_from_principal(principal, board_id=board_id)
    async with AsyncExitStack() as stack:
        try:
            realm_scope = factory.resolve_realm_scope()
            uow = await stack.enter_async_context(
                factory(realm_scope=realm_scope, actor=actor)
            )
        except RuntimeError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "persistence_provider_not_configured",
                    "message": str(exc),
                },
            ) from exc

        if write_intent:
            # Edition-owned concrete UoWs expose ``begin_write``; the public
            # port does not require it, so a foreign UoW simply keeps the
            # deferred transaction (duck-typed, never mandatory).
            begin_write = getattr(uow, "begin_write", None)
            if callable(begin_write):
                await begin_write()

        # Exceptions raised by the route are injected at this yield point.
        # Keep them outside the provider-opening translation above so a domain
        # RuntimeError cannot be mislabeled as missing persistence wiring.
        yield uow


def get_unit_of_work_factory(request: Request) -> UnitOfWorkFactory:
    """Resolve the public UoW factory for bounded transport-level retries."""

    composition = getattr(request.app.state, "runtime_composition", None)
    preferred = (
        getattr(composition, "uow_factory", None) if composition is not None else None
    )
    try:
        factory = resolve_unit_of_work_factory(preferred=preferred)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "persistence_provider_not_configured",
                "message": str(exc),
            },
        ) from exc
    realm_resolver = getattr(factory, "resolve_realm_scope", None)
    if not callable(realm_resolver):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "realm_provider_not_configured",
                "message": "The edition UoW factory cannot resolve a realm scope.",
            },
        )
    return factory
