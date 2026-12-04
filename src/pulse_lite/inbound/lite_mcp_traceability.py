"""Expose the native traceability report and analytic queries in Lite reads."""

from datetime import datetime, timezone
import json

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.base import ActorContext
from core.application.use_cases.bug_clusters import BugClustersCommand, BugClustersUseCase
from core.application.use_cases.decision_impact import DecisionImpactCommand, DecisionImpactUseCase
from core.application.use_cases.lineage_query import LineageCommand, LineageUseCase
from core.application.use_cases.spec_coverage_query import SpecCoverageCommand, SpecCoverageUseCase
from core.domain.delivery_inventory import delivery_digest
from core.kg.interfaces.graph_errors import GraphError, GraphQueryTimeout
from core.models.bug_clusters import BugClustersRequest, BugClustersResponse
from core.models.decision_impact import DecisionImpactRequest, DecisionImpactResponse
from core.models.lineage_query import LineageRequest, LineageResponse
from core.models.spec_coverage_query import SpecCoverageRequest, SpecCoverageResponse
from core.ports.code_traceability import CodeTraceabilityPersistenceError
from core.repositories import PulseUnitOfWork
from pulse_lite.inbound.lite_mcp_errors import LiteToolError


TRACEABILITY_REQUESTS = (BugClustersRequest, SpecCoverageRequest, DecisionImpactRequest, LineageRequest)
TRACEABILITY_RESPONSES = (BugClustersResponse, SpecCoverageResponse, DecisionImpactResponse, LineageResponse)
_INVALID_QUERY = {
    "analytics_temporal_query_invalid",
    "bug_clusters_cursor_invalid",
    "bug_clusters_cursor_window_required",
    "bug_clusters_filter_invalid",
    "bug_clusters_window_invalid",
    "decision_impact_cursor_invalid",
    "lineage_cursor_invalid",
    "spec_coverage_cursor_invalid",
}
_QUERY_CONFLICT = {
    "bug_clusters_cursor_stale",
    "bug_clusters_source_changed",
    "decision_impact_cursor_stale",
    "lineage_cursor_stale",
    "lineage_source_changed",
    "spec_coverage_cursor_stale",
    "spec_coverage_source_changed",
}
_SCOPE_TOO_LARGE = {
    "lineage_source_node_bound",
    "lineage_source_edge_bound",
    "lineage_summary_payload_bound",
    "lineage_row_payload_bound",
}
_UNAVAILABLE_QUERY_CODES = {
    "bugs": "bug_clusters_unavailable", "coverage": "spec_coverage_unavailable",
    "impact": "decision_impact_unavailable", "lineage": "lineage_unavailable", "sdlc": "traceability_report_unavailable",
}


def _report_entities(report: dict):
    specs = list(report["orphan_specs"])
    for ideation in report["ideations"]:
        yield ideation
        specs.extend(ideation["direct_specs"])
        for refinement in ideation["refinements"]:
            yield refinement
            specs.extend(refinement["specs"])
    for spec in specs:
        yield spec
        yield from spec["cards"]


async def _read_report(board_id: str, selector: dict, uow: PulseUnitOfWork) -> dict:
    include_artifacts = selector.get("include_artifacts", False)
    report = await uow.services.build_traceability_report(
        board_id, ideation_id=selector.get("ideation_id", ""), spec_id=selector.get("spec_id", ""),
        include_artifacts=include_artifacts,
    )
    # Use the same JSON representation as the native report, including legacy
    # artifact timestamps. Update the follow-up to an exposed Lite operation.
    result = json.loads(json.dumps(report, default=str))
    if not include_artifacts:
        for node in _report_entities(result):
            drilldown = node["artifact_summary"]["artifact_drilldown"]
            drilldown["tool_name"] = "pulse_read"
            drilldown["arguments"] = {
                "board_id": board_id, "target_type": "traceability",
                "traceability": {**selector, "include_artifacts": True},
            }
    return result


async def _read_query(board_id: str, selector: dict, actor: ActorContext, uow: PulseUnitOfWork) -> tuple[dict, dict]:
    view = selector["view"]
    if view == "bugs":
        query = BugClustersRequest.model_validate(selector)
        command = BugClustersCommand(
            board_id, query.window(datetime.now(timezone.utc)), query.group_by, query.status,
            query.severity, query.limit, query.cursor, query.timeout_ms,
        )
        use_case, response_model = BugClustersUseCase(), BugClustersResponse
        provenance = {"type": "board", "id": board_id}
    elif view == "coverage":
        query = SpecCoverageRequest.model_validate(selector)
        _, spec_id = query.subject_ref.split(":", 1)
        command = SpecCoverageCommand(board_id, spec_id, query.limit, query.cursor, query.timeout_ms, query.graph_mode)
        use_case, response_model = SpecCoverageUseCase(), SpecCoverageResponse
        provenance = {"type": "spec", "id": spec_id}
    elif view == "impact":
        query = DecisionImpactRequest.model_validate(selector)
        _, spec_id, _, decision_id = query.subject_ref.split(":")
        command = DecisionImpactCommand(
            board_id, spec_id, decision_id, query.limit, query.cursor, query.max_depth, query.timeout_ms,
        )
        use_case, response_model = DecisionImpactUseCase(), DecisionImpactResponse
        provenance = {"type": "decision", "id": decision_id}
    else:
        query = LineageRequest.model_validate(selector)
        command = LineageCommand(board_id, query.subject_ref, query.limit, query.cursor, query.max_depth, query.timeout_ms)
        use_case, response_model = LineageUseCase(), LineageResponse
        entity_type, entity_id = query.subject_ref.split(":", 1)
        provenance = {"type": entity_type, "id": entity_id}
    payload = await use_case.execute(command, actor=actor, uow=uow)
    return response_model.model_validate(payload).model_dump(mode="json", by_alias=True), provenance


async def read_traceability(arguments: dict, actor: ActorContext, uow: PulseUnitOfWork) -> dict:
    board_id, selector = arguments["board_id"], arguments["traceability"]
    view = selector["view"]
    if view == "sdlc":
        await uow.begin_consistent_read()
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    try:
        if view == "sdlc":
            result = await _read_report(board_id, selector, uow)
            provenance = {"type": "board", "id": board_id}
        else:
            result, provenance = await _read_query(board_id, selector, actor, uow)
    except GraphQueryTimeout as exc:
        raise LiteToolError("CONFLICT", "graph_query_timeout", "The traceability query timed out.", retryable=True) from exc
    except GraphError as exc:
        raise LiteToolError("STORE_INCOMPATIBLE", _UNAVAILABLE_QUERY_CODES[view], "The traceability query is unavailable.") from exc
    except CodeTraceabilityPersistenceError as exc:
        raise LiteToolError("STORE_INCOMPATIBLE", exc.code, "Stored traceability context is unavailable.") from exc
    except ValueError as exc:
        reason = str(exc)
        if reason in _INVALID_QUERY:
            raise LiteToolError("VALIDATION_ERROR", reason, "The traceability filter or cursor is invalid.") from exc
        if reason in _QUERY_CONFLICT:
            raise LiteToolError("CONFLICT", reason, "The source changed. Reload the first page.", retryable=True) from exc
        if reason in _SCOPE_TOO_LARGE:
            raise LiteToolError("CONFLICT", reason, "The lineage scope exceeds the query resource limit.") from exc
        raise LiteToolError("STORE_INCOMPATIBLE", _UNAVAILABLE_QUERY_CODES[view], "The traceability query is unavailable.") from exc
    return {
        "profile": "traceability", "view": view, "result": result,
        "revision": delivery_digest(result), "provenance": [provenance],
    }
