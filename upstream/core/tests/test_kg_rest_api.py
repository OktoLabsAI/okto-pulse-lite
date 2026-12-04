"""Tests for REST API /api/kg/ endpoints."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from pulse_lite.api.kg_routes import (
    ProblemDetail,
    decode_cursor,
    encode_cursor,
    router,
)


class TestEndpointRegistration:
    def test_endpoint_count(self):
        routes = [r for r in router.routes if hasattr(r, "methods")]
        tagged = {
            ("GET", "/boards/{board_id}/nodes", "list_nodes"),
            ("GET", "/boards/{board_id}/nodes/{node_id}", "get_node_detail"),
            ("GET", "/boards/{board_id}/nodes/{node_id}/source", "get_node_source"),
            ("GET", "/boards/{board_id}/graph", "get_subgraph"),
            ("GET", "/boards/{board_id}/similar", "find_similar"),
            ("GET", "/boards/{board_id}/supersedence/{decision_id}", "get_supersedence"),
            ("GET", "/boards/{board_id}/contradictions", "find_contradictions"),
            ("GET", "/boards/{board_id}/stats", "get_stats"),
            ("GET", "/boards/{board_id}/metrics", "get_kg_metrics"),
            ("GET", "/boards/{board_id}/audit", "list_audit"),
            ("GET", "/boards/{board_id}/audit/export", "export_audit"),
            ("GET", "/global/search", "global_search"),
            ("DELETE", "/boards/{board_id}/kg", "delete_board_kg"),
            ("POST", "/boards/{board_id}/cypher", "cypher_query"),
            ("GET", "/schema", "schema_info"),
            ("GET", "/boards/{board_id}/events/poll", "poll_kg_events"),
            ("GET", "/boards/{board_id}/events", "stream_kg_events"),
            ("GET", "/openapi.json", "openapi_spec"),
        }
        # REST destinations in the M02/R08 crosswalk.
        lite = {
            ("POST", "/boards/{board_id}/grounding", "verify_answer_grounding"),
            ("GET", "/boards/{board_id}/decisions/history", "get_decision_history"),
            ("GET", "/boards/{board_id}/constraints/{constraint_id}/context", "explain_constraint"),
            ("GET", "/boards/{board_id}/decisions/{decision_id}/alternatives", "list_alternatives"),
            ("GET", "/boards/{board_id}/bug-learnings", "get_learning_from_bugs"),
            ("GET", "/boards/{board_id}/audit/takedown", "get_takedown_status"),
        }
        expected = {(method, f"/kg{path}", handler) for method, path, handler in tagged | lite}
        registered = {(method, route.path, route.name) for route in routes for method in route.methods}
        assert registered == expected
        assert len(routes) == len(registered)

    def test_all_under_kg_prefix(self):
        routes = [r for r in router.routes if hasattr(r, "path")]
        for r in routes:
            assert r.path.startswith("/kg"), f"Route {r.path} not under /kg"


class TestCursorPagination:
    """Cursor codec contract — updated per Spec 8 / S1.2 to use an
    ``iso;id`` tuple-encoded payload that raises ``ValueError`` on any
    corruption (so route handlers translate to 410 Gone)."""

    def test_encode_decode_roundtrip(self):
        cursor = encode_cursor("2026-04-15T10:00:00", "id-123")
        ts, node_id = decode_cursor(cursor)
        assert ts == "2026-04-15T10:00:00"
        assert node_id == "id-123"

    def test_decode_invalid(self):
        with pytest.raises(ValueError):
            decode_cursor("invalid-base64!!!")

    def test_decode_empty(self):
        with pytest.raises(ValueError):
            decode_cursor("")


class TestProblemDetail:
    def test_rfc7807_model(self):
        p = ProblemDetail(
            type="/errors/not-found",
            title="Not Found",
            status=404,
            detail="Board not found",
        )
        d = p.model_dump()
        assert d["type"] == "/errors/not-found"
        assert d["status"] == 404
        assert d["title"] == "Not Found"


class TestStreamingExport:
    def test_export_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/audit/export" in paths


class TestCypherDelegate:
    def test_cypher_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/cypher" in paths


class TestSchemaEndpoint:
    def test_schema_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/schema" in paths


class TestDeleteKG:
    def test_delete_endpoint_exists(self):
        routes = [(r.path, r.methods) for r in router.routes if hasattr(r, "methods")]
        delete_routes = [(p, m) for p, m in routes if "DELETE" in m]
        assert len(delete_routes) >= 1
        assert any("/kg" in p for p, m in delete_routes)


class TestHistoricalEndpoints:
    def test_start_cancel_progress_are_absent(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/historical-consolidation/start" not in paths
        assert "/kg/boards/{board_id}/historical-consolidation/cancel" not in paths
        assert "/kg/boards/{board_id}/historical-consolidation/progress" not in paths


class TestNewEndpoints:
    def test_similar_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/similar" in paths

    def test_supersedence_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/supersedence/{decision_id}" in paths

    def test_contradictions_endpoint_exists(self):
        paths = [r.path for r in router.routes if hasattr(r, "path")]
        assert "/kg/boards/{board_id}/contradictions" in paths
