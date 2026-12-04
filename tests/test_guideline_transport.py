from hashlib import sha256

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest

from core.infra.config import configure_settings
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.deps import get_unit_of_work
from pulse_lite.api.router import api_router
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import local_mcp_actor, resolve_granted_board
from pulse_lite.inbound.rest_adapter import RESTAdapterContract


@pytest.mark.asyncio
async def test_guideline_rest_and_lite_share_exact_pinned_revisions(tmp_path):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'guidelines.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path), guideline_policy_cursor_signing_key="test-cursor-signing-key-0123456789",
    )
    configure_settings(settings)
    register_community_relational_effects(settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    principal = await LocalAuthProvider().authenticate(None)
    rest_actor = RESTAdapterContract.actor_from_principal(principal)
    board_id = "work"
    agent = local_mcp_actor(Principal("guide-agent", realm_id="local", actor_kind="agent"))

    async def authorize(candidate):
        async with uows(actor=agent) as uow:
            return await resolve_granted_board(uow, agent, candidate)

    async def get_rest_uow():
        async with uows(actor=rest_actor) as uow:
            yield uow

    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_unit_of_work] = get_rest_uow
    path = f"boards/{board_id}/guidelines"
    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add_all([
                Board(id=board_id, name="Work", owner_id=principal.subject, realm_id="local"),
                Board(id="foreign", name="Other owner", owner_id="someone-else", realm_id="local"),
                Agent(id=agent.actor_id, name="Guideline editor", created_by=principal.subject,
                      api_key="fixture-only", api_key_hash="fixture-hash"),
            ])
            await session.flush()
            session.add(AgentBoard(board_id=board_id, agent_id=agent.actor_id, granted_by=principal.subject))

        async with (
            Client(build_lite_mcp_host(authorize, lambda actor: uows(actor=actor))) as lite,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/") as rest,
        ):
            async def request(method, route, status=200, **kwargs):
                response = await rest.request(method, route, **kwargs)
                assert response.status_code == status, response.text
                return response.json()

            async def tool(name, **arguments):
                reply = await lite.call_tool_mcp(name, {"board_id": board_id, **arguments})
                assert not reply.isError, reply.content
                return reply.structuredContent

            content = "Every control has an accessible name."
            guide = await request("POST", "guidelines", 201, json={
                "title": "Accessible controls", "content": content, "tags": ["accessibility"], "scope": "global",
            })
            inline = await request("POST", path, 201, json={
                "title": "Board context", "content": "Use the local terminology.", "priority": 12,
            })
            root = f"{path}/{guide['id']}"
            revisions = f"{root}/revisions"
            listed = await request("GET", "guidelines", params={"tag": "accessibility", "limit": 1})
            assert [item["id"] for item in listed] == [guide["id"]]
            (original,) = (await request("GET", revisions))["items"]
            revision_id = original["revision_id"]

            async def preview(identity, key):
                created = await request("POST", f"{root}/impact-previews", 201, json={
                    "to_revision_id": identity, "proposed_priority": 4, "proposed_enforcement": "advisory",
                    "proposed_minimum_confidence": 75, "idempotency_key": key,
                })
                receipt = created["receipt"]
                receipt_path = f"{root}/impact-previews/{receipt['impact_receipt_id']}"
                reread = await request("GET", receipt_path)
                assert reread["receipt"] == receipt
                page = await request("GET", f"{receipt_path}/items", params={"limit": 1, "projection": "detail"})
                assert page["limit"] == 1
                return {"impact_receipt_id": receipt["impact_receipt_id"], "impact_digest": receipt["impact_digest"]}

            original_impact = await preview(revision_id, "preview-original")
            adoption_body = {**original_impact, "idempotency_key": "adopt-original"}
            adoption = await request("POST", f"{root}/adoptions", json=adoption_body)
            assert adoption["binding"]["revision_id"] == revision_id
            await request("GET", f"boards/foreign/guidelines/{guide['id']}/revisions/{revision_id}", 404)
            replay = await request("POST", f"{root}/adoptions", json=adoption_body)
            assert replay["binding"] == adoption["binding"]

            first = await tool("pulse_read", target_type="context", limit=1)
            doc = first["result"]
            (pinned,) = doc["effective_guidelines"]
            assert pinned["content_ref"] == revision_id
            assert pinned["content_sha256"] == sha256(content.encode()).hexdigest()
            assert pinned["priority"] == adoption["binding"]["priority"] == 4
            assert pinned["reason"] == "active_board_binding"
            second = await tool("pulse_read", target_type="context", limit=1, cursor=doc["next_cursor"])
            assert [item["id"] for item in second["result"]["effective_guidelines"]] == [inline["guideline_id"]]
            assert second["revision"] == first["revision"]
            assert [item["id"] for item in await request("GET", path)] == [guide["id"], inline["guideline_id"]]

            revised_title = "Accessible controls v2"
            revised = await request("POST", revisions, 201, json={
                "declared_semantic_version": "1.0.1", "idempotency_key": "publish",
                "patch": {"title": revised_title},
            })
            newer_id = revised["revision"]["revision_id"]
            assert await tool("pulse_read", target_type="context", limit=1) == first
            exact = (await request("GET", f"{revisions}/{pinned['content_ref']}"))["revision"]
            assert exact["title"] == guide["title"] and exact["content"] == content
            assert exact["revision_digest"] == pinned["revision_digest"]
            newer_impact = await preview(newer_id, "preview-newer")
            project = await tool("pulse_read", target_type="board", profile="project")
            mutation = await tool("pulse_project_save", expected_revision=project["revision"], request_id="adopt-newer",
                                  patch={"guidelines": [{"action": "adopt", "guideline_id": guide["id"], **newer_impact}]})
            after = await tool("pulse_read", target_type="context", limit=1)
            assert after["revision"] != first["revision"]
            assert after["result"]["effective_guidelines"][0]["title"] == revised_title
            assert (await request("GET", path))[0]["guideline"]["revision_id"] == newer_id
            stale = await lite.call_tool_mcp("pulse_read", {"board_id": board_id, "target_type": "context",
                                                           "limit": 1, "cursor": doc["next_cursor"]})
            assert stale.isError
            assert stale.structuredContent["error"]["code"] == "CONFLICT"
            assert stale.structuredContent["error"]["details"]["reason"] == "context_cursor_stale"

            await tool("pulse_project_save", expected_revision=mutation["revision"], request_id="unlink",
                       patch={"guidelines": [{"action": "unlink", "guideline_id": guide["id"]}]})
            assert [item["id"] for item in await request("GET", path)] == [inline["guideline_id"]]
            assert (await request("GET", f"{revisions}/{revision_id}"))["revision"] == exact
            retirement_body = {"retirement_id": "retired-guide", "reason": "Replaced by the board policy.",
                               "idempotency_key": "retire"}
            retired = await request("POST", f"{root}/retire", json=retirement_body)
            assert retired["retirement"]["status"] == "retired"
            assert await request("POST", f"{root}/retire", json=retirement_body) == retired
            assert (await request("GET", f"{revisions}/{revision_id}"))["revision"] == exact
    finally:
        await runtime.engine.dispose()
