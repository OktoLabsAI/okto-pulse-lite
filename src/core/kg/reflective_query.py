"""Shared workflow for the native bounded reflective graph query."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from core.kg.blocking_io import run_blocking_graph_io
from core.kg.kg_service import normalize_graph_layer
from core.kg.query_response_budget import (
    KGNaturalQueryBoundaryGuard,
    enforce_query_response_budget,
    round_kg_numbers,
)
from core.kg.tier_power import TierPowerError
from core.ports.kg_query_policy import KGQueryPolicy


class ReflectiveQueryInputError(ValueError):
    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


@dataclass(frozen=True)
class ReflectiveQueryArguments:
    query: str
    limit: int
    min_confidence: float
    graph_layer: str
    max_iterations: int
    deadline_ms: int | None
    budget_units: int


def validate_reflective_query(
    board_id: str,
    nl_query: str,
    limit: int,
    min_confidence: float,
    graph_layer: str,
    max_iterations: int,
    deadline_ms: int | None,
    budget_units: int,
) -> ReflectiveQueryArguments:
    if not board_id.strip():
        raise ReflectiveQueryInputError("invalid_board_id", "board_id is required")
    if not nl_query.strip():
        raise ReflectiveQueryInputError("invalid_query", "nl_query is required")
    rejection = KGNaturalQueryBoundaryGuard().check(nl_query)
    if rejection is not None:
        raise ReflectiveQueryInputError(
            "query_too_large",
            rejection["detail"],
            embedding_invoked=False,
            query_chars=rejection["rejection"]["query_chars"],
            max_chars=rejection["rejection"]["max_chars"],
        )
    if not 1 <= int(limit) <= 100:
        raise ReflectiveQueryInputError("invalid_limit", "limit must be between 1 and 100")
    if not 0.0 <= float(min_confidence) <= 1.0:
        raise ReflectiveQueryInputError(
            "invalid_min_confidence",
            "min_confidence must be between 0 and 1",
        )
    if not 1 <= int(max_iterations) <= 8:
        raise ReflectiveQueryInputError(
            "invalid_max_iterations",
            "max_iterations must be between 1 and 8",
        )
    if deadline_ms is not None and (type(deadline_ms) is not int or not 50 <= deadline_ms <= 30_000):
        raise ReflectiveQueryInputError(
            "invalid_deadline_ms",
            "deadline_ms must be between 50 and 30000",
        )
    if not 1 <= int(budget_units) <= 10_000:
        raise ReflectiveQueryInputError(
            "invalid_budget_units",
            "budget_units must be between 1 and 10000",
        )
    return ReflectiveQueryArguments(
        query=nl_query,
        limit=int(limit),
        min_confidence=float(min_confidence),
        graph_layer=normalize_graph_layer(graph_layer),
        max_iterations=int(max_iterations),
        deadline_ms=deadline_ms,
        budget_units=int(budget_units),
    )


async def run_budgeted_query(
    board_id: str, timeout_ms: int, operation: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """Keep native reads and response limits inside the execution deadline."""
    from core.kg.interfaces.registry import get_kg_registry

    execution = get_kg_registry().graph_query_execution
    if execution is None:
        raise TierPowerError("query_execution_unavailable", "Graph query execution budget is not configured.")

    def run():
        with execution.scope(board_id, timeout_ms=timeout_ms):
            return enforce_query_response_budget(operation())

    return await run_blocking_graph_io(run, task_name=f"mcp.kg.query:{board_id}")


async def execute_reflective_query(
    board_id: str,
    arguments: ReflectiveQueryArguments,
    policy: KGQueryPolicy,
    *,
    agent_id: str,
    accessible_boards: Iterable[str],
) -> dict[str, Any]:
    """Run a validated query after the transport authorizes the agent and board."""
    from core.kg.interfaces import get_kg_registry
    from core.kg.retrieve_critic import run_reflective_query

    registry = get_kg_registry()
    deadline_ms = policy.effective_timeout(arguments.deadline_ms)
    retrieval = registry.require_reflective_retrieval()
    critic = registry.require_reflective_critic()
    telemetry = registry.reflective_telemetry
    acl_raw = json.dumps(
        {"agent_id": str(agent_id), "boards": sorted(set(accessible_boards))},
        sort_keys=True,
        separators=(",", ":"),
    )
    acl_scope_hash = hashlib.sha256(acl_raw.encode("utf-8")).hexdigest()

    result = await run_budgeted_query(
        board_id, deadline_ms,
        lambda: run_reflective_query(
            board_id=board_id,
            query=arguments.query,
            limit=arguments.limit,
            min_confidence=arguments.min_confidence,
            graph_layer=arguments.graph_layer,
            max_iterations=arguments.max_iterations,
            deadline_ms=int(deadline_ms),
            budget_units=arguments.budget_units,
            acl_scope_hash=acl_scope_hash,
            retrieval=retrieval,
            critic=critic,
            telemetry=telemetry,
        ),
    )
    result["applied_graph_layer"] = arguments.graph_layer
    return round_kg_numbers(result)
