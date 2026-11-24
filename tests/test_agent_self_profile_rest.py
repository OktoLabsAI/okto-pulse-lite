"""Agent self-profile parity on the real SQLite request path."""

import asyncio
import hashlib
import json
from datetime import datetime
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from core.mcp import server as mcp_server
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_database import build_community_session_factory
from pulse_lite.adapters.sqlalchemy_models import Agent
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import me


@pytest.mark.asyncio
async def test_agent_self_profile_preserves_native_fields_and_authentication(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'self-profile.db'}")
    sessions = build_community_session_factory(engine)
    try:
        await initialize_current_schema(engine, current_schema_contract())
        async with sessions() as session:
            for agent_id in ("first", "second", "inactive"):
                secret = f"profile-{agent_id}"
                session.add(Agent(
                    id=agent_id, name=agent_id.title(), created_by="owner",
                    api_key=f"marker-{agent_id}", api_key_hash=hashlib.sha256(secret.encode()).hexdigest(),
                    is_active=agent_id != "inactive", description="Original " + agent_id,
                    permission_flags={"profile": {"update": False}}, preset_id="stored-preset",
                ))
            await session.commit()

        def headers(agent_id):
            return {"Authorization": f"Bearer profile-{agent_id}"}

        authenticator = CommunityMcpAuthenticator(session_factory=sessions, include_permissions=False)

        async def native_identity():
            async with sessions() as session:
                agent = await session.get(Agent, "first")
                return SimpleNamespace(
                    id=agent.id, name=agent.name, description=agent.description, objective=agent.objective,
                    is_active=agent.is_active, permissions=None, created_at=agent.created_at,
                    last_used_at=agent.last_used_at,
                )

        with runtime_value_scope(RuntimeValueRegistry()):
            register_relational_application_adapter(CommunityRelationalApplicationAdapter())
            factory = CommunityUnitOfWorkFactory(sessions)
            app = FastAPI()
            app.state.runtime_composition = SimpleNamespace(uow_factory=factory)
            app.state.code_traceability_authenticator = authenticator
            app.include_router(me.router, prefix="/api/v1")
            monkeypatch.setattr(mcp_server, "_get_authenticated_agent", native_identity)
            monkeypatch.setattr(mcp_server, "get_unit_of_work_factory_for_mcp", lambda: factory)
            native_read = await mcp_server.mcp.get_tool("okto_pulse_get_my_profile")
            native_update = await mcp_server.mcp.get_tool("okto_pulse_update_my_profile")
            path = "/api/v1/me/agent-profile"

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                def read_response(response):
                    assert response.status_code == 200, response.text
                    return response.json()

                first = headers("first")
                response = read_response(await client.get(path, headers=first, params={"agent_id": "second"}))
                native = json.loads(await native_read.fn())
                assert set(response) == set(native) - {"permissions", "role_summary"}
                assert datetime.fromisoformat(response.pop("created_at")) == datetime.fromisoformat(native["created_at"])
                assert response == {
                    "id": "first", "name": "First", "description": "Original first",
                    "objective": None, "is_active": True, "last_used_at": None,
                }
                second = read_response(await client.get(path, headers=headers("second")))
                assert second["id"] == "second"

                changes = {"description": "", "objective": "Linha 1\nLinha 2"}
                native_result = json.loads(await native_update.fn(**changes))
                assert native_result["profile"]["description"] == ""
                assert json.loads(await native_update.fn(description="Original first"))["success"]
                for payload in (changes, {"description": None}, {}):
                    assert read_response(await client.patch(path, headers=first, json=payload)) == native_result
                for unknown in ("agent_id", "board_id", "permission_flags", "is_active"):
                    assert (await client.patch(path, headers=first, json={unknown: "second"})).status_code == 422

                concurrent = await asyncio.gather(
                    client.patch(path, headers=first, json={"objective": ""}),
                    client.patch(path, headers=first, json={"description": "Restored"}),
                )
                assert all(read_response(reply)["success"] for reply in concurrent)
                refreshed = read_response(await client.get(path, headers=first))
                assert refreshed["description"] == "Restored" and refreshed["objective"] == ""
                assert read_response(await client.get(path, headers=headers("second"))) == second

                for unauthorized in ({}, headers("missing"), headers("inactive")):
                    for method, kwargs in (("GET", {}), ("PATCH", {"json": changes})):
                        rejected = await client.request(method, path, headers=unauthorized, **kwargs)
                        assert rejected.status_code == 401
                        assert rejected.headers["WWW-Authenticate"] == "Bearer"

        async with sessions() as session:
            persisted = await session.get(Agent, "first")
            assert persisted.description == "Restored"
            assert persisted.objective == ""
            assert persisted.preset_id == "stored-preset"
            assert persisted.permission_flags == {"profile": {"update": False}}
    finally:
        await engine.dispose()
