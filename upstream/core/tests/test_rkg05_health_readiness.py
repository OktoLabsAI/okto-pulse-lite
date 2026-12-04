"""BASE F6E: technical Health remains visible without predicting completion.

Existing policy activation is preserved. Artifact lifecycle gates, not Board
technical aggregates, determine product completion.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from core.kg import rebuild_audit
from core.mcp.kg_query_safety import KGHealthMCPProjection
from sqlalchemy_test_models import Board, ConsolidationDeadLetter
from core.services.kg_health_readiness_service import (
    InvalidProfileError,
    build_health_readiness,
)
from core.services.kg_health_service import get_kg_health

_DLQ_TOOL = None


async def _seed_board_with_dlq(db_factory, *, artifact_id=None):
    board_id = f"rkg05-{uuid.uuid4().hex[:10]}"
    aid = artifact_id or uuid.uuid4().hex
    async with db_factory() as db:
        db.add(Board(id=board_id, name="rkg05", owner_id="owner"))
        await db.flush()
        db.add(ConsolidationDeadLetter(
            board_id=board_id, artifact_type="spec", artifact_id=aid, attempts=5,
            errors=[{
                "attempt": 5, "occurred_at": "2026-06-25T00:00:00+00:00",
                "error_type": "KGPrimitiveError",
                "message": "KG node connectivity guard rejected the commit before graph mutation",
                "traceback": None,
            }],
            dead_lettered_at=datetime.now(timezone.utc),
        ))
        await db.commit()
    return board_id, aid


@pytest.mark.asyncio
async def test_ts1_health_summary_preserves_dlq_and_drilldown(db_factory):
    board_id, _aid = await _seed_board_with_dlq(db_factory)

    # (a) the kg_health SUMMARY projection no longer drops operational_domains.
    async with db_factory() as db:
        health = await get_kg_health(board_id, db)
    assert health["dead_letter_count"] >= 1
    summary = KGHealthMCPProjection().project(health, profile="summary")
    assert summary["dead_letter_count"] >= 1  # scalar counter survives
    assert "operational_domains" in summary  # RKG-05 fix: not masked
    dl = summary["operational_domains"]["dead_letter"]
    assert dl["count"] >= 1
    assert dl["drill_down_tool"] == _DLQ_TOOL  # locatable without a DB query

    # (b) the canonical projection exposes the counter + drill-down in BOTH profiles.
    for profile in ("summary", "full"):
        async with db_factory() as db:
            hr = await build_health_readiness(board_id, db, profile=profile)
        assert hr["technical_signals"]["dead_letter_count"] >= 1
        assert hr["technical_signals"]["technical_dlq_count"] >= 1
        items = [i for i in hr["non_maskable_items"] if i["signal"] == "technical_dlq"]
        assert items and items[0]["drill_down_tool"] == _DLQ_TOOL
        assert items[0]["next_action"] == "none"
        assert items[0]["limitation"]


@pytest.mark.asyncio
async def test_ts2_advisory_blocking_distinct_from_would_block_done(db_factory):
    board_id, _aid = await _seed_board_with_dlq(db_factory)
    # A fresh board: cognitive enforcement is advisory by default.
    async with db_factory() as db:
        hr = await build_health_readiness(board_id, db, profile="full")

    assert hr["enforcement_active"] is False
    assert hr["cognitive_enforcement_mode"] == "advisory"
    r = hr["readiness"]
    assert r["blocking"] is True            # a technical problem IS visible
    assert r["would_block_done"] is None   # artifact completion is not evaluated here
    assert "technical_dlq" in r["reasons"]
    assert r["policy_reason"]               # not declared ready; reason given


@pytest.mark.asyncio
async def test_ts3_skip_cannot_reduce_or_hide_technical_signal(db_factory):
    rebuild_audit.reset_cognitive_technical_signal_counter()
    board_id, aid = await _seed_board_with_dlq(db_factory)
    ref = f"spec:{aid}"

    # The signal is derived from health, NOT from any cognitive verdict, so even
    # when an artifact is skipped, the Board DLQ is fully surfaced.
    async with db_factory() as db:
        hr = await build_health_readiness(
            board_id, db, profile="summary")

    items = hr["non_maskable_items"]
    assert any(i["artifact_ref"] == f"board:{board_id}" and i["signal"] == "technical_dlq" for i in items)
    item = next(i for i in items if i["signal"] == "technical_dlq")
    assert item["count"] >= 1
    assert "last_error" not in item and "error_text" not in item
    assert ref not in json.dumps(items)
    assert item["next_action"] == "none"
    assert item["limitation"]
    assert item["drill_down_tool"] is None
    # technical counter still non-zero (no masking).
    assert hr["technical_signals"]["technical_dlq_count"] >= 1

    # OR or_36e0cd85: the surfaced technical signal emitted a counter sample.
    assert rebuild_audit.get_cognitive_technical_signal_event_count(
        signal="technical_dlq", board_id=board_id) >= 1


@pytest.mark.asyncio
async def test_domains_stay_separate_and_invalid_profile_rejected(db_factory):
    board_id, _aid = await _seed_board_with_dlq(db_factory)
    async with db_factory() as db:
        hr = await build_health_readiness(board_id, db, profile="summary")
    sig = hr["technical_signals"]
    # active_queue_count is a SEPARATE domain, not inferred from dead_letter_count.
    assert sig["active_queue_count"] == 0
    assert sig["dead_letter_count"] >= 1

    async with db_factory() as db:
        with pytest.raises(InvalidProfileError):
            await build_health_readiness(board_id, db, profile="bogus")


@pytest.mark.asyncio
async def test_mcp_health_readiness_tool_exposes_signals(db_factory, monkeypatch):
    import core.mcp.server as mcp_server

    board_id, _aid = await _seed_board_with_dlq(db_factory)

    async def _fake_ctx(_board_id):
        return SimpleNamespace(
            agent_id="mcp-agent",
            permissions=["*", "board:read"],
            realm_id="local",
        )

    monkeypatch.setattr(mcp_server, "_get_agent_ctx", _fake_ctx)

    tool = await mcp_server.mcp.get_tool("okto_pulse_kg_health_readiness")
    data = json.loads(await tool.fn(board_id=board_id, profile="summary"))
    assert data["technical_signals"]["technical_dlq_count"] >= 1
    assert data["readiness"]["blocking"] is True
    assert data["readiness"]["would_block_done"] is None
    assert any(i["signal"] == "technical_dlq" for i in data["non_maskable_items"])

    # Invalid profiles use the shared MCP projection error (not silent summary).
    bad = json.loads(await tool.fn(board_id=board_id, profile="bogus"))
    assert bad.get("error_code") == "unsupported_projection"
    assert bad.get("supported_profiles") == ["summary", "detail", "full"]

@pytest.mark.asyncio
async def test_rest_health_profiles_and_readiness_match_native_mcp(db_factory, monkeypatch):
    from copy import deepcopy
    from contextlib import asynccontextmanager

    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from core.application.use_cases.base import ActorContext
    from core.mcp import server
    from core.runtime_registry import resolve_unit_of_work_factory
    from core.services import kg_health_service
    from pulse_lite.api import kg_health
    from pulse_lite.api.auth_deps import require_user
    from pulse_lite.api.deps import get_unit_of_work

    board, artifact = await _seed_board_with_dlq(db_factory)
    async with db_factory() as session:
        source = await get_kg_health(board, session)

    async def same_snapshot(board_id, _db, *, scheduler_control=None):
        assert board_id == board
        return deepcopy(source)

    monkeypatch.setattr(kg_health_service, "get_kg_health", same_snapshot)
    principal = SimpleNamespace(agent_id="owner", permissions=["*"], realm_id="local")

    async def assigned_agent(board_id):
        return principal if board_id == board else None

    async def rest_uow():
        async with db_factory() as session:
            yield resolve_unit_of_work_factory().wrap(session)

    @asynccontextmanager
    async def mcp_uow(*, actor):
        assert actor.board_id == board and actor.actor_id == principal.agent_id
        async with db_factory() as session:
            yield resolve_unit_of_work_factory().wrap(session)

    monkeypatch.setattr(server, "_get_agent_ctx", assigned_agent)
    monkeypatch.setattr(server, "get_unit_of_work_factory_for_mcp", lambda: mcp_uow)
    profile = await server.mcp.get_tool("okto_pulse_kg_health")
    readiness = await server.mcp.get_tool("okto_pulse_kg_health_readiness")
    app = FastAPI()
    app.include_router(kg_health.router, prefix="/api/v1")
    app.dependency_overrides[require_user] = lambda: "owner"
    app.dependency_overrides[get_unit_of_work] = rest_uow
    health_url = "/api/v1/kg/health/profile"
    readiness_url = "/api/v1/kg/health-readiness"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for selected in ("summary", "detail", "full", ""):
            params = {"board_id": board, "profile": selected}
            body = await client.get(health_url, params=params)
            assert body.status_code == 200, (selected, body.text)
            assert body.json() == json.loads(await profile.fn(**params))
            assert body.json()["operational_domains"]["dead_letter"]["count"] == 1
            assert ("root_cause" in body.json()) is (selected == "full")
        default = await client.get(health_url, params={"board_id": board})
        assert default.status_code == 200 and default.json() == json.loads(await profile.fn(board_id=board))

        for selected in ("summary", "full", "legacy"):
            params = {"board_id": board, "profile": selected}
            body = await client.get(readiness_url, params=params)
            assert body.status_code == 200, (selected, body.text)
            actual = body.json()
            assert actual == json.loads(await readiness.fn(**params))
            assert actual["technical_signals"]["technical_dlq_count"] == 1
            assert actual["technical_signals"]["active_queue_count"] == 0
            assert actual["readiness"]["blocking"]
            assert actual["readiness"]["would_block_done"] is None
            assert artifact not in body.text
            assert ("root_cause" in actual) is (selected == "full")

        invalid = await client.get(health_url, params={"board_id": board, "profile": "invalid"})
        assert invalid.status_code == 400
        assert invalid.json()["detail"] == json.loads(await profile.fn(board_id=board, profile="invalid"))
        assert (await client.get(readiness_url, params={"board_id": board, "profile": "invalid"})).status_code == 400
        assert (await client.get(readiness_url, params={"board_id": board, "artifact_ref": artifact})).status_code == 422
        assert (await client.get(health_url, params={"board_id": "missing"})).status_code == 404

        principal.permissions = ["board.read", "kg.operations.health.read"]
        monkeypatch.setattr(kg_health, "_board_actor", lambda user_id, board_id: ActorContext(
            user_id, "rest", board_id=board_id, permissions=principal.permissions,
        ))
        masked = await client.get(health_url, params={"board_id": board})
        assert masked.status_code == 200 and masked.json() == json.loads(await profile.fn(board_id=board))
        assert masked.json()["metric_status"] == "unavailable"
        assert "total_nodes" not in masked.json()
        assert masked.json()["operational_domains"]["dead_letter"]["count"] == 1
        denied = await client.get(readiness_url, params={"board_id": board})
        assert denied.status_code == 403
