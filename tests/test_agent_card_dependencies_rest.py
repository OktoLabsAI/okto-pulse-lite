"""Native Card dependency reads over an assigned Board credential."""

import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from core.domain.enums import CardStatus
from core.mcp import server
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, Card, CardDependency
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.boards import router


@pytest.mark.asyncio
async def test_agent_card_dependencies_match_native_and_stay_on_assigned_board(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'card-dependencies.db'}")
    sessions = build_community_session_factory(engine)
    edges = [
        ("subject", "blocked"), ("subject", "done"), ("subject", "cancelled"),
        ("incoming", "subject"), ("subject", "outside-a"), ("outside-b", "subject"),
    ]
    try:
        await initialize_current_schema(engine, current_schema_contract())
        async with sessions.begin() as session:
            session.add_all([
                Board(id="assigned", name="Assigned", owner_id="owner", realm_id="local"),
                Board(id="hidden", name="Hidden", owner_id="owner", realm_id="local"),
                Agent(id="agent", name="Reader", created_by="owner", is_active=True,
                      api_key="fixture-marker", api_key_hash=hashlib.sha256(b"fixture-agent").hexdigest()),
            ])
            await session.flush()
            session.add(AgentBoard(agent_id="agent", board_id="assigned", granted_by="owner"))
            for id_, status, board in (
                ("subject", CardStatus.NOT_STARTED, "assigned"),
                ("blocked", CardStatus.IN_PROGRESS, "assigned"),
                ("done", CardStatus.DONE, "assigned"),
                ("cancelled", CardStatus.CANCELLED, "assigned"),
                ("incoming", CardStatus.NOT_STARTED, "assigned"),
                ("outside-a", CardStatus.NOT_STARTED, "hidden"),
                ("outside-b", CardStatus.NOT_STARTED, "hidden"),
            ):
                session.add(Card(id=id_, title=id_, status=status, board_id=board, created_by="owner"))
            await session.flush()
            session.add_all([CardDependency(card_id=source, depends_on_id=target) for source, target in edges])

        with runtime_value_scope(RuntimeValueRegistry()):
            register_relational_application_adapter(CommunityRelationalApplicationAdapter())
            factory = CommunityUnitOfWorkFactory(sessions)
            app = FastAPI()
            app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
            app.state.code_traceability_authenticator = CommunityMcpAuthenticator(
                session_factory=sessions, include_permissions=False,
            )
            app.include_router(router, prefix="/api/v1/boards")
            agent_ctx = SimpleNamespace(agent_id="agent", agent_name="Reader", realm_id="local", permissions=None)
            monkeypatch.setattr(server, "_get_agent_ctx", AsyncMock(return_value=agent_ctx))
            monkeypatch.setattr(server, "get_unit_of_work_factory_for_mcp", lambda: factory)
            native = await server.mcp.get_tool("okto_pulse_get_card_dependencies")
            route = "/api/v1/boards/assigned/cards/subject/dependencies"
            headers = {"Authorization": "Bearer fixture-agent"}

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get(route, headers=headers)
                assert response.status_code == 200, response.text
                page = response.json()
                assert page == json.loads(await native.fn(board_id="assigned", card_id="subject"))
                assert page["card_id"] == "subject"
                assert page["blocking_titles"] == ["blocked"] and page["can_advance"] is False
                assert {item["id"] for item in page["depends_on"]} == {"blocked", "done", "cancelled"}
                assert [item["id"] for item in page["dependents"]] == ["incoming"]

                clear = await client.get(route.replace("subject", "blocked"), headers=headers)
                assert clear.json() == json.loads(await native.fn(board_id="assigned", card_id="blocked"))
                assert clear.json()["can_advance"] is True and clear.json()["blocking_titles"] == []

                assert (await client.get(route)).status_code == 401
                for board in ("hidden", "missing-board"):
                    unavailable = await client.get(route.replace("assigned", board), headers=headers)
                    assert unavailable.status_code == 404
                    assert unavailable.json() == {"detail": "Board not found"}
                for card in ("outside-a", "missing-card"):
                    unavailable = await client.get(route.replace("subject", card), headers=headers)
                    assert unavailable.status_code == 404
                    assert unavailable.json() == {"detail": "Card not found"}

        async with sessions() as session:
            persisted = await session.execute(select(CardDependency.card_id, CardDependency.depends_on_id))
            assert set(persisted.all()) == set(edges)
    finally:
        await engine.dispose()
