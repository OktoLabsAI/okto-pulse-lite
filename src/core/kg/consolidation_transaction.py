"""Shared guarded commit and compensation for agent consolidation sessions."""

from __future__ import annotations

import asyncio
import logging
import random
from contextlib import ExitStack, asynccontextmanager
from functools import partial
from typing import Callable

from core.application.use_cases.base import ActorContext
from core.kg.blocking_io import run_blocking_graph_io
from core.kg.guarded_write import GuardedWriteError, guarded_board_write
from core.kg.primitives import (
    KGPrimitiveError,
    abort_deferred_consolidation,
    finalize_deferred_consolidation,
    run_cancellation_atomic,
)
from core.kg.rebuild_audit import record_cognitive_working_only_hold
from core.kg.schemas import CommitConsolidationRequest, CommitConsolidationResponse
from core.repositories.interfaces.unit_of_work import UnitOfWorkFactory


logger = logging.getLogger("okto_pulse.mcp.kg_tools")


@asynccontextmanager
async def _acquire_consolidation_writer(
    board_id: str, *, owner_id: str, mutation_ref: str, deadline: float | None = None,
):
    """Retry acquisition only; never replay graph mutation or settlement.

    The retry budget is absolute and local to acquisition. Parent request
    cancellation remains authoritative, including during backoff. Once entered,
    the existing guarded boundary owns durability, rollback and release.
    """
    loop = asyncio.get_running_loop()
    deadline = min(deadline if deadline is not None else float("inf"), loop.time() + 0.775)
    for attempt in range(4):
        if loop.time() >= deadline:
            raise GuardedWriteError(
                "lock_contention",
                "The writer acquisition deadline expired. Retry after the current writer finishes.",
                retryable=True,
                details={"board_id": board_id, "attempts": attempt},
            )
        stack = ExitStack()
        try:
            lease = stack.enter_context(guarded_board_write(
                board_id, operation="mcp_commit_consolidation",
                owner_id=owner_id, mutation_ref=mutation_ref,
            ))
        except GuardedWriteError as exc:
            stack.close()
            if exc.code != "lock_contention" or not exc.retryable:
                raise
            delay = (0.1 * 2**attempt) + random.uniform(0, 0.025)
            if attempt == 3 or loop.time() + delay >= deadline:
                raise GuardedWriteError(
                    "lock_contention",
                    "The board graph is busy. Retry after the current writer finishes.",
                    retryable=True,
                    details={**exc.details, "attempts": attempt + 1},
                ) from exc
            await asyncio.sleep(delay)
        else:
            # This yield is intentionally outside the acquisition error handler:
            # a matching error from mutation, ACK or release must not retry.
            with stack:
                yield lease
            return


def record_consolidation_hold(
    *, board_id: str, error: KGPrimitiveError, actor_id: str
) -> None:
    """Persist an R7 working-only canonical Learning go-forward hold when a
    commit is rejected with the bounded hold payload.

    Non-blocking: a persistence failure must NEVER mask the structured error
    that the agent needs to see. The hold lands in the cognitive pending
    ledger only (never CanonicalDebt / DLQ)."""
    details = getattr(error, "details", None)
    if not isinstance(details, dict):
        return
    payload = details.get("r7_cognitive_hold_candidate")
    if not isinstance(payload, dict):
        return
    try:
        record_cognitive_working_only_hold(
            board_id=board_id,
            hold_payload=payload,
            actor_id=actor_id,
        )
    except Exception:
        logger.warning(
            "kg.r7_hold.persist_failed board=%s", board_id, exc_info=True
        )


async def commit_consolidation_transaction(
    req: CommitConsolidationRequest,
    *,
    board_id: str,
    actor: ActorContext,
    unit_of_work_factory: Callable[[], UnitOfWorkFactory],
) -> CommitConsolidationResponse:
    """Hold the board writer through durability, relational acknowledgment and cleanup."""
    from core.application.use_cases import CommitConsolidationCommand, CommitConsolidationUseCase

    release_after_rollback = False
    relational_commit_confirmed = False
    async with _acquire_consolidation_writer(
        board_id,
        owner_id=str(actor.actor_id),
        mutation_ref=f"consolidation:{req.session_id}",
    ) as write_lease:
        try:
            async with unit_of_work_factory()(actor=actor) as uow:
                try:
                    result = await CommitConsolidationUseCase().execute(
                        CommitConsolidationCommand(
                            req,
                            board_id=board_id,
                            defer_relational_staging=True,
                        ),
                        actor=actor,
                        uow=uow,
                    )
                    # execute() returned with this caller's deferred
                    # graph snapshot installed. Mark ownership before
                    # durability: if that lifecycle fails, the catch
                    # below must still compensate the graph while this
                    # same board fence is held.
                    release_after_rollback = True
                finally:
                    # A primitive failure may follow an embedded
                    # auto-commit and its compensation. Drain both
                    # possibilities before this fence can be released.
                    await run_blocking_graph_io(
                        write_lease.ensure_durable,
                        task_name=(
                            "core.kg.mcp_commit_graph_durability"
                        ),
                    )
                async def _commit_and_finalize() -> None:
                    nonlocal relational_commit_confirmed
                    write_lease.ensure_owned(
                        failure_phase="before_relational_ack",
                    )
                    await uow.services.kg.stage_deferred_consolidation(
                        req.session_id, agent_id=actor.actor_id,
                    )
                    await uow.commit()
                    relational_commit_confirmed = True
                    await finalize_deferred_consolidation(
                        req.session_id,
                        agent_id=actor.actor_id,
                    )
                    write_lease.ensure_owned(
                        failure_phase="after_relational_ack",
                    )

                await run_cancellation_atomic(
                    _commit_and_finalize(),
                    task_name="core.kg.mcp_commit_and_finalize",
                )
        except BaseException:
            # Only this caller's graph-applied deferred snapshot is
            # compensated. Execute-time contention never owns another
            # invocation's pending claim.
            if release_after_rollback:
                try:

                    async def _cleanup_deferred_commit() -> None:
                        if relational_commit_confirmed:
                            # Relational durability is already
                            # established: retry only idempotent
                            # terminal cleanup.
                            await finalize_deferred_consolidation(
                                req.session_id,
                                agent_id=actor.actor_id,
                            )
                        else:
                            # A client may never retry after this
                            # response. Compensate graph auto-commits
                            # while the same writer fence is still held.
                            await abort_deferred_consolidation(
                                req.session_id,
                                agent_id=actor.actor_id,
                            )

                    await run_cancellation_atomic(
                        _cleanup_deferred_commit(),
                        task_name="core.kg.mcp_deferred_cleanup",
                    )
                    if not relational_commit_confirmed:
                        # The compensation is itself a graph mutation;
                        # best-effort durability must run under the same
                        # fence without replacing the original error.
                        try:
                            await run_blocking_graph_io(
                                partial(
                                    write_lease.ensure_durable,
                                    mutation_ref=(
                                        "consolidation-abort:"
                                        f"{req.session_id}"
                                    ),
                                ),
                                task_name=(
                                    "core.kg.mcp_abort_graph_durability"
                                ),
                            )
                        except GuardedWriteError:
                            logger.warning(
                                "kg.deferred_commit.compensation_"
                                "lifecycle_failed session=%s",
                                req.session_id,
                                exc_info=True,
                            )
                except BaseException:
                    logger.warning(
                        "kg.deferred_commit.cleanup_failed session=%s",
                        req.session_id,
                        exc_info=True,
                    )
            raise
    return result.resp
