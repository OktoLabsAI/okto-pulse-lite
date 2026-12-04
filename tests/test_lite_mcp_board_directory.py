import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastmcp import Client
from sqlalchemy import delete, event

from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import local_mcp_actor, resolve_granted_board

from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_board_directory_preserves_native_memberships_and_binds_pages_to_credential(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "board-directory.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    principal = Principal("reader", "local", {"agent_name": "Reader"}, "agent")

    async def global_actor():
        return local_mcp_actor(principal)

    async def board_actor(board_id):
        actor = await global_actor()
        async with uows(actor=actor) as uow:
            return await resolve_granted_board(uow, actor, board_id)

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all(Agent(id=id_, name=name, is_active=True, created_by="operator",
                                  api_key=f"fixture-{id_}", api_key_hash=f"digest-{id_}")
                            for id_, name in (("reader", "Reader"), ("other", "Other"), ("none", "None")))
            session.add_all([
                *[Board(id=f"board-{index:02}", name=f"Project {index // 2:02}", owner_id="owner", realm_id="local",
                        description="Authored description" if index == 0 else None)
                  for index in reversed(range(27))],
                Board(id="ungranted", name="Owned only", owner_id="reader", realm_id="local"),
                Board(id="other-only", name="Other agent", owner_id="owner", realm_id="local"),
                Board(id="foreign", name="Other realm", owner_id="owner", realm_id="other"),
            ])
            await session.flush()
            session.add_all([
                *[AgentBoard(agent_id="reader", board_id=f"board-{index:02}", granted_by="owner") for index in range(27)],
                AgentBoard(agent_id="reader", board_id="foreign", granted_by="owner"),
                AgentBoard(agent_id="other", board_id="other-only", granted_by="owner"),
            ])

        monkeypatch.setattr(native_mcp, "_get_authenticated_agent", AsyncMock(return_value=SimpleNamespace(
            id="reader", name="Reader", permissions=(),
        )))
        monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
        legacy_tool = await native_mcp.mcp.get_tool("okto_pulse_list_my_boards")
        legacy = json.loads(await legacy_tool.fn())
        expected = sorted(legacy.pop("boards"), key=lambda item: (item["name"], item["id"]))
        assert [item["id"] for item in expected] == [f"board-{index:02}" for index in range(27)]

        no_commit = AsyncMock(side_effect=AssertionError("The Board directory is read-only"))
        monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)
        async with Client(build_lite_mcp_host(
            board_actor, lambda actor: uows(actor=actor), resolve_global_actor=global_actor,
        )) as client:
            selector = {"entity_type": "board", "projection": "native"}

            async def list_boards(error=None, **options):
                response = await client.call_tool_mcp("pulse_list", {**selector, **options})
                if error is not None:
                    assert response.isError and response.structuredContent["error"]["code"] == error, response.content
                else:
                    assert not response.isError, response.content
                return response.structuredContent

            statements = []

            def capture(connection, cursor, statement, params, context, executemany):
                statements.append(" ".join(statement.lower().split()))

            event.listen(engine.sync_engine, "before_cursor_execute", capture)
            try:
                first = await list_boards()
            finally:
                event.remove(engine.sync_engine, "before_cursor_execute", capture)

            board_reads = [stmt for stmt in statements if "from boards join agent_boards" in stmt]
            assert len(board_reads) == 2 and board_reads[0].startswith("select count(*)")
            assert board_reads[1].startswith("select boards.id, boards.name, boards.description from")
            assert "order by boards.name, boards.id limit ? offset ?" in board_reads[1]
            assert all("agent_boards.agent_id = ?" in stmt and "boards.realm_id = ?" in stmt for stmt in board_reads)
            assert first == {**legacy, "items": expected[:25], "total_hint": 27, "next_cursor": first["next_cursor"]}
            second = await list_boards(cursor=first["next_cursor"])
            assert second == {**legacy, "items": expected[25:], "total_hint": 27, "next_cursor": None}
            assert second == await list_boards(offset=25)
            assert (await list_boards(limit=100))["items"] == expected
            assert (await list_boards(offset=2**63 - 1))["items"] == []
            for invalid in (
                {"board_id": "board-00"}, {"filter": {}}, {"limit": 101},
                {"cursor": first["next_cursor"], "offset": 25}, {"cursor": first["next_cursor"], "limit": 1},
                {"projection": "summary"}, {"entity_type": "card"},
            ):
                await list_boards(error="VALIDATION_ERROR", **invalid)

            scoped = await list_boards(board_id="board-00", projection="summary")
            assert scoped["items"][0]["id"] == "board-00" and scoped["total_hint"] == 1
            await list_boards(error="NOT_FOUND", board_id="foreign", projection="summary")

            principal = Principal("other", "local", {"agent_name": "Other"}, "agent")
            await list_boards(error="VALIDATION_ERROR", cursor=first["next_cursor"])
            assert (await list_boards())["items"] == [{"id": "other-only", "name": "Other agent", "description": None}]
            principal = Principal("none", "local", {}, "agent")
            assert await list_boards() == {
                "agent_id": "none", "agent_name": None, "items": [], "total_hint": 0, "next_cursor": None,
            }
            principal = Principal("reader", "other", {}, "agent")
            await list_boards(error="NOT_FOUND")
            principal = Principal("reader", "local", {}, "agent")
            async with factory.begin() as session:
                await session.execute(delete(AgentBoard).where(
                    AgentBoard.agent_id == "reader", AgentBoard.board_id == "board-00",
                ))
            assert (await list_boards(limit=100))["items"] == expected[1:]
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
