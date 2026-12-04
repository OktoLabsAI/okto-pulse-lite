"""Agent mention parity and Board isolation on the real SQLite request path."""

import asyncio
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import create_async_engine

from core.mcp import server as mcp_server
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, AgentSeenItem, Board, Card, Comment, Spec, SpecQAItem
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import me


def _agent(agent_id, name, secret, *, active=True):
    return Agent(id=agent_id, name=name, created_by="owner", is_active=active,
                 api_key=f"marker-{agent_id}", api_key_hash=hashlib.sha256(secret.encode()).hexdigest())


@pytest.mark.asyncio
async def test_agent_mentions_rest_matches_native_and_serializes_seen_replay(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'mentions.db'}")
    sessions = build_community_session_factory(engine)
    try:
        await initialize_current_schema(engine, current_schema_contract())
        async with sessions() as session:
            session.add_all([
                Board(id="board-a", name="A", owner_id="owner", realm_id="local"),
                Board(id="board-b", name="B", owner_id="owner", realm_id="local"),
                _agent("first", "Ana_1%", "fixture-first"),
                _agent("second", "AnaX1X", "fixture-second"),
                _agent("inactive", "Inactive", "fixture-inactive", active=False),
            ])
            await session.flush()
            session.add_all([
                AgentBoard(agent_id="first", board_id="board-a", granted_by="owner"),
                AgentBoard(agent_id="second", board_id="board-a", granted_by="owner"),
                AgentBoard(agent_id="inactive", board_id="board-a", granted_by="owner"),
            ])
            await session.flush()
            await session.execute(insert(Spec.__table__).values(
                id="spec-a", board_id="board-a", title="Spec A", created_by="owner", architecture_adoption={
                    "contract_version": "architecture-adoption/v1", "board_id": "board-a",
                    "spec_id": "spec-a", "adopted_in_edition": 1, "actor_id": "owner",
                    "inherited_resource_ids": [],
                }),
            )
            await session.execute(insert(Card.__table__), [
                {"id": "card-a", "board_id": "board-a", "title": "Card A", "created_by": "owner"},
                {"id": "card-b", "board_id": "board-b", "title": "Card B", "created_by": "owner"},
            ])
            await session.execute(insert(SpecQAItem.__table__).values(
                id="question", spec_id="spec-a", question="@ANA_1% confirm?", asked_by="owner",
            ))
            session.add_all([
                Comment(id="mention", card_id="card-a", content="@Ana_1% review this", author_id="owner"),
                Comment(id="different", card_id="card-a", content="@AnaX1X separate review", author_id="owner"),
                Comment(id="foreign", card_id="card-b", content="@Ana_1% other board", author_id="owner"),
            ])
            await session.commit()

        with runtime_value_scope(RuntimeValueRegistry()):
            register_relational_application_adapter(CommunityRelationalApplicationAdapter(
                enable_lite_progress_completion=True,
            ))
            factory = CommunityUnitOfWorkFactory(sessions)
            app = FastAPI()
            app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
            app.state.code_traceability_authenticator = CommunityMcpAuthenticator(
                session_factory=sessions, include_permissions=False,
            )
            app.include_router(me.router, prefix="/api/v1")
            identity = SimpleNamespace(agent_id="first", agent_name="Ana_1%", realm_id="local", permissions=None)
            monkeypatch.setattr(mcp_server, "_get_agent_ctx", AsyncMock(return_value=identity))
            monkeypatch.setattr(mcp_server, "get_unit_of_work_factory_for_mcp", lambda: factory)
            native_list = await mcp_server.mcp.get_tool("okto_pulse_list_my_mentions")
            native_summary = await mcp_server.mcp.get_tool("okto_pulse_get_unseen_summary")
            base = "/api/v1/boards/board-a/me/mentions"
            first = {"Authorization": "Bearer fixture-first"}
            second = {"Authorization": "Bearer fixture-second"}

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                def require_success(response):
                    assert response.status_code == 200, response.text
                    return response.json()

                before = require_success(await client.get(base, headers=first))
                assert before == json.loads(await native_list.fn(board_id="board-a"))
                assert before["unseen_count"] == 2
                assert {row["item_id"] for row in before["mentions"]} == {"mention", "question"}
                assert {row["type"] for row in before["mentions"]} == {"comment", "spec_qa"}
                other = require_success(await client.get(base, headers=second))
                assert [row["item_id"] for row in other["mentions"]] == ["different"]

                same_request = {"item_ids": [" mention ", "mention", "different", "foreign"]}
                replies = await asyncio.gather(*[
                    client.post(base + "/seen", headers=first, json=same_request) for _ in range(2)
                ])
                results = [require_success(reply) for reply in replies]
                assert sorted(item["marked_count"] for item in results) == [0, 1]
                assert all(item["success"] and item["total_requested"] == 3 for item in results)

                unseen = require_success(await client.get(base, headers=first))
                assert unseen["unseen_count"] == 1
                assert [row["item_id"] for row in unseen["mentions"]] == ["question"]
                historical = require_success(await client.get(base, params={"include_seen": "true"}, headers=first))
                assert historical == json.loads(await native_list.fn(board_id="board-a", include_seen=True))
                assert {row["item_id"]: row["seen"] for row in historical["mentions"]} == {
                    "mention": True, "question": False,
                }
                summary = require_success(await client.get(base + "/summary", headers=first))
                assert summary == json.loads(await native_summary.fn(board_id="board-a"))
                assert (summary["total_mentions"], summary["unseen_mentions"], summary["seen_count"]) == (2, 1, 1)
                assert require_success(await client.get(base, headers=second)) == other

                for route in (base, base + "/summary", base + "/seen"):
                    method = "POST" if route.endswith("/seen") else "GET"
                    body = {"json": {"item_ids": ["foreign"]}} if method == "POST" else {}
                    inaccessible = await client.request(method, route.replace("board-a", "board-b"), headers=first, **body)
                    missing = await client.request(method, route.replace("board-a", "missing"), headers=first, **body)
                    assert inaccessible.status_code == missing.status_code == 404
                    assert inaccessible.json() == missing.json() == {"detail": "Board not found"}
                for headers in ({}, {"Authorization": "Bearer invalid"}, {"Authorization": "Bearer fixture-inactive"}):
                    assert (await client.get(base, headers=headers)).status_code == 401
                assert (await client.post(base + "/seen", headers=first, json={"item_ids": [" "]})).status_code == 422
                assert (await client.post(base + "/seen", headers=first,
                                          json={"item_ids": ["different"], "agent_id": "second"})).status_code == 422

        async with sessions() as session:
            seen = (await session.scalars(select(AgentSeenItem))).all()
            assert [(row.board_id, row.agent_id, row.item_id) for row in seen] == [("board-a", "first", "mention")]
    finally:
        await engine.dispose()
