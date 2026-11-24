"""Board metrics REST parity through the native SQLite analytics services."""

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from core.application.use_cases import mcp_admin_validation_analytics
from core.domain.enums import CardStatus
from core.mcp import server as mcp_server
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, Card
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.analytics import router
from pulse_lite.config import CommunitySettings


class _FixedAnalyticsTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 4, 2, tzinfo=UTC).astimezone(tz)


@pytest.mark.asyncio
async def test_assigned_board_metrics_match_native_analytics_and_date_windows(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'metrics.db'}")
    sessions = build_community_session_factory(engine)
    key = "test-board-metrics"
    try:
        await initialize_current_schema(engine, current_schema_contract())
        async with sessions() as session:
            session.add_all([
                Board(id="assigned", name="Assigned", owner_id="owner", realm_id="local"),
                Board(id="private", name="Private", owner_id="owner", realm_id="local"),
                Agent(
                    id="agent", name="Agent", created_by="owner", is_active=True,
                    api_key="test-key-marker", api_key_hash=hashlib.sha256(key.encode()).hexdigest(),
                ),
            ])
            await session.flush()
            session.add(AgentBoard(agent_id="agent", board_id="assigned", granted_by="owner"))
            for card_id, board_id, day in (
                ("included", "assigned", 1), ("next-day", "assigned", 2), ("foreign-card", "private", 1),
            ):
                session.add(Card(
                    id=card_id, board_id=board_id, title=card_id, created_by="agent",
                    status=CardStatus.DONE, created_at=datetime(2026, 4, day, tzinfo=UTC),
                    updated_at=datetime(2026, 4, day, 1, tzinfo=UTC),
                    conclusions=[{"completeness": 90, "drift": 5}],
                ))
            await session.commit()

        with runtime_value_scope(RuntimeValueRegistry()):
            register_relational_application_adapter(CommunityRelationalApplicationAdapter())
            register_community_relational_effects(settings=CommunitySettings(data_dir=str(tmp_path)))
            factory = CommunityUnitOfWorkFactory(sessions)
            app = FastAPI()
            app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
            app.state.code_traceability_authenticator = CommunityMcpAuthenticator(
                session_factory=sessions, include_permissions=False,
            )
            app.include_router(router, prefix="/api/v1")
            identity = SimpleNamespace(
                agent_id="agent", agent_name="Agent", board_id="assigned", realm_id="local", permissions=None,
            )
            monkeypatch.setattr(mcp_server, "_get_agent_ctx", AsyncMock(return_value=identity))
            monkeypatch.setattr(mcp_server, "get_unit_of_work_factory_for_mcp", lambda: factory)
            monkeypatch.setattr(mcp_admin_validation_analytics, "datetime", _FixedAnalyticsTime)
            tool = await mcp_server.mcp.get_tool("okto_pulse_get_analytics")
            path = "/api/v1/boards/assigned/analytics/metrics"
            headers = {"Authorization": f"Bearer {key}"}
            dates = {"from_date": "2026-04-01T02:00:00+02:00", "to_date": "2026-04-01"}

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                async def read(**params):
                    result = await client.get(path, headers=headers, params=params)
                    assert result.status_code == 200, result.text
                    return result.json()

                overview = await read(**dates)
                assert overview["board_id"] == "assigned"
                assert overview["task_count"]["total"] == 1
                assert (await read(from_date="invalid", to_date=""))["task_count"]["total"] == 2
                assert (await read(**(dates | {"to_date": "2026-04-01T00:00:00Z"})))["task_count"]["total"] == 0

                for metric in (
                    "overview", "funnel", "quality", "velocity", "coverage", "agents",
                    "board_kg", "canonical_coverage", "flow_health", "spec_readiness", "policy_resource_readiness",
                ):
                    params = {"metric_type": metric, **dates}
                    assert await read(**params) == json.loads(await tool.fn(board_id="assigned", **params)), metric
                assert [item["card_id"] for item in await read(metric_type="quality", **dates)] == ["included"]

                unknown = await client.get(path, headers=headers, params={"metric_type": "unknown"})
                assert unknown.status_code == 400
                assert unknown.json()["detail"] == json.loads(await tool.fn(board_id="assigned", metric_type="unknown"))
                invalid = await client.get(path, headers=headers, params={
                    "metric_type": "canonical_coverage", "from_date": "2026-04-02", "to_date": "2026-04-01",
                })
                assert invalid.status_code == 400
                assert invalid.json()["detail"] == {"error": "analytics_temporal_query_invalid"}
                for unauthorized in ({}, {"Authorization": "Bearer invalid"}):
                    assert (await client.get(path, headers=unauthorized)).status_code == 401
                for other_id in ("private", "missing"):
                    denied = await client.get(path.replace("assigned", other_id), headers=headers)
                    assert denied.status_code == 404, denied.text
                    assert denied.json() == {"detail": "Board not found"}
    finally:
        await engine.dispose()
