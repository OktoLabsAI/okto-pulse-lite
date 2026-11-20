"""Application-facing KG facade.

This module centralizes the remaining calls from application use cases into the
concrete KG implementation. It is intentionally thin: behavior and exception
surfaces stay owned by the existing KG services while the pure use cases depend
on this transitional application-facing facade instead of outbound modules.
"""

from __future__ import annotations

from typing import Any, Callable

# Public edition contract: preserve the neutral write lifecycle and its error
# type without requiring adapters to import private implementation modules.
from core.kg.guarded_write import (
    GuardedWriteError as GuardedWriteError,
    guarded_board_write as guarded_board_write,
)


def create_provider_registry(**providers: Any) -> Any:
    from core.kg.interfaces.registry import KGProviderRegistry

    return KGProviderRegistry(**providers)


def configure_provider_registry(
    *,
    base_registry: Any | None = None,
    **kwargs: Any,
) -> None:
    from core.kg.interfaces.registry import configure_kg_registry

    configure_kg_registry(base_registry=base_registry, **kwargs)


def configure_commit_coordinator() -> None:
    """Install a fresh process runtime for Core's graph commit policy."""

    from core.kg.commit_coordinator import (
        CommitCoordinator,
        register_commit_coordinator,
    )

    register_commit_coordinator(CommitCoordinator())


def configure_write_barrier(mode: str) -> None:
    """Install an instance-owned write barrier configured by the edition."""

    from core.kg.write_barrier import (
        WriteBarrierRuntime,
        configure_write_barrier_runtime,
    )

    configure_write_barrier_runtime(WriteBarrierRuntime(mode))


def revalidate_board_graph_write_lease(
    board_id: str,
    *,
    failure_phase: str = "graph_statement_precommit",
) -> None:
    """Public edition boundary for the final per-statement fence check."""

    from core.kg.guarded_write import (
        revalidate_active_board_write_lease,
    )

    revalidate_active_board_write_lease(
        board_id,
        failure_phase=failure_phase,
    )


def drain_kg_health_probes(*, timeout_s: float = 30.0) -> int:
    """Drain health jobs owned by the current runtime composition.

    Editions call this public lifecycle facade before closing their concrete
    graph handles.  The daemon-pool implementation remains private to Core;
    the edition only observes the number of jobs left at the deadline.
    """

    from core.services.kg_health_service import (
        drain_health_probe_runtime,
    )

    return drain_health_probe_runtime(timeout_s=timeout_s)




def get_current_provider_registry() -> Any:
    from core.kg.interfaces.registry import get_kg_registry

    return get_kg_registry()


def build_cognitive_readiness_service() -> Any:
    from core.kg.cognitive_readiness import CognitiveReadinessService
    from core.kg.rebuild_audit import (
        CognitiveConsolidationItemStore,
        require_rebuild_audit_artifact_store,
    )

    return CognitiveReadinessService(
        CognitiveConsolidationItemStore(
            artifact_store=require_rebuild_audit_artifact_store()
        )
    )


def build_cognitive_action_center_read_model(readiness_service: Any) -> Any:
    from core.kg.cognitive_action_center import CognitiveActionCenterReadModel

    return CognitiveActionCenterReadModel(readiness_service)


async def evaluate_bug_cognitive_closure(*args: Any, **kwargs: Any) -> Any:
    from core.kg.bug_cognitive_closure import (
        evaluate_bug_cognitive_closure as _evaluate,
    )

    return await _evaluate(*args, **kwargs)


async def begin_consolidation(*args: Any, **kwargs: Any) -> Any:
    from core.kg.primitives import begin_consolidation as _begin

    return await _begin(*args, **kwargs)


async def require_open_consolidation_session(
    session_id: str, agent_id: str, *, board_id: str, allow_pending_commit: bool = False,
) -> None:
    """Check the Board, owner and state of the session at the inbound boundary."""
    from core.kg.primitives import _require_open_session

    await _require_open_session(
        session_id, agent_id, board_id=board_id, allow_pending_commit=allow_pending_commit,
    )


async def propose_reconciliation(*args: Any, **kwargs: Any) -> Any:
    from core.kg.primitives import propose_reconciliation as _propose

    return await _propose(*args, **kwargs)


async def commit_consolidation(*args: Any, **kwargs: Any) -> Any:
    from core.kg.primitives import commit_consolidation as _commit

    return await _commit(*args, **kwargs)


async def run_with_commit_lock_and_retry(
    board_id: str,
    operation: Callable[[], Any],
) -> Any:
    from core.kg.commit_coordinator import (
        run_with_commit_lock_and_retry as _run_with_lock,
    )

    return await _run_with_lock(board_id, operation)


async def list_consolidation_audit(*args: Any, **kwargs: Any) -> Any:
    from core.kg.dashboard_readers import (
        list_consolidation_audit as _list_audit,
    )

    return await _list_audit(*args, **kwargs)


async def list_all_board_ids(*args: Any, **kwargs: Any) -> Any:
    from core.kg.dashboard_readers import list_all_board_ids as _list_ids

    return await _list_ids(*args, **kwargs)


def normalize_graph_layer(graph_layer: str) -> str:
    from core.kg.kg_service import normalize_graph_layer as _normalize

    return _normalize(graph_layer)


def query_global(
    query: str,
    *,
    user_boards: list[str],
    top_k: int,
    min_similarity: float,
    graph_layer: str,
) -> list[Any]:
    from core.kg.kg_service import get_kg_service

    return get_kg_service().query_global(
        query,
        user_boards=user_boards,
        top_k=top_k,
        min_similarity=min_similarity,
        graph_layer=graph_layer,
    )




def create_deterministic_worker(*args: Any, **kwargs: Any) -> Any:
    from core.application.processors.deterministic_kg import DeterministicWorker

    return DeterministicWorker(*args, **kwargs)


def create_consolidation_processor(*args: Any, **kwargs: Any) -> Any:
    from core.application.processors import ConsolidationProcessor

    return ConsolidationProcessor(*args, **kwargs)


def signal_consolidation_worker() -> None:
    from core.application.runtime_workers import signal_runtime_worker

    signal_runtime_worker("consolidation_worker")






async def right_to_erasure(*args: Any, **kwargs: Any) -> Any:
    from core.kg.governance import right_to_erasure as _erase

    return await _erase(*args, **kwargs)
