import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
from jsonschema import Draft202012Validator
import pytest
from sqlalchemy.exc import OperationalError
from starlette.testclient import TestClient

from core.application.use_cases.base import ActorContext
from core.composition import RuntimeComposition, runtime_composition_scope
from core.mcp import register_mcp_authenticator
from core.ports.mcp_auth import AgentAuthSession
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_asgi_app, build_lite_mcp_host
from pulse_lite.adapters.lite_operational_resources import operational_resources
from pulse_lite.adapters.mcp_admission import McpAdmissionPolicy
from pulse_lite.adapters.mcp_host import register_community_mcp_host
from pulse_lite.inbound import lite_mcp_list


@pytest.mark.asyncio
async def test_lite_admission_saturation_uses_the_public_error_contract():
    actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["board.read"])
    board = SimpleNamespace(id="work", owner_id="owner", realm_id="local")
    uow = SimpleNamespace(boards=SimpleNamespace(get=AsyncMock(return_value=board)))
    entered, release = asyncio.Event(), asyncio.Event()

    @asynccontextmanager
    async def open_uow(_actor):
        entered.set()
        await release.wait()
        yield uow

    policy = McpAdmissionPolicy(max_active=1, max_active_per_session=1, max_queued=0, max_queued_per_session=0)
    host = build_lite_mcp_host(AsyncMock(return_value=actor), open_uow, admission_policy=policy)
    arguments = {"board_id": "work", "target_type": "resource", "target_id": "pulse-lite://guides/bootstrap"}
    async with Client(host) as client:
        first = asyncio.create_task(client.call_tool_mcp("pulse_read", arguments))
        try:
            await asyncio.wait_for(entered.wait(), timeout=3)
            busy = await client.call_tool_mcp("pulse_read", arguments)
            assert busy.isError
            error = busy.structuredContent["error"]
            assert error["code"] == "CONFLICT" and error["retryable"] is True
            assert error["details"] == {"reason": "mcp_admission_saturated", "retry_after_ms": policy.retry_after_ms}
        finally:
            release.set()
        assert not (await first).isError


@pytest.mark.asyncio
async def test_lite_protocol_validates_scope_schema_and_guide_fallback():
    actor = ActorContext(
        "alice", "mcp", actor_kind="agent", board_id="board-1", realm_id="local",
        permissions=["board.read"],
    )
    resolve_actor = AsyncMock(return_value=actor)
    board = SimpleNamespace(id="board-1", owner_id="alice", realm_id="local")
    uow = SimpleNamespace(boards=SimpleNamespace(get=AsyncMock(return_value=board)))
    openings = []

    @asynccontextmanager
    async def open_uow(resolved):
        openings.append(resolved)
        yield uow

    host = build_lite_mcp_host(resolve_actor, open_uow)
    async with Client(host) as client:
        listed = {item.name: item for item in await client.list_tools()}
        assert set(listed) == {
            "pulse_read", "pulse_list", "pulse_relation_save", "pulse_next", "pulse_report_progress",
            "pulse_criterion_save", "pulse_scenario_save", "pulse_requirement_save", "pulse_decision_save",
            "pulse_transition", "pulse_discovery_save", "pulse_message_post", "pulse_spec_save",
            "pulse_card_save", "pulse_knowledge_search", "pulse_knowledge_propose", "pulse_retire", "pulse_project_save",
            "pulse_resource_save", "pulse_knowledge_cypher",
        }
        assert listed["pulse_relation_save"].annotations.readOnlyHint is False
        assert listed["pulse_knowledge_cypher"].annotations.readOnlyHint is True
        schema_directory = Path(__file__).resolve().parents[1] / "contracts" / "migration"
        for name, tool in listed.items():
            for direction, advertised in (("input", tool.inputSchema), ("output", tool.outputSchema)):
                exact = json.loads((schema_directory / f"{name}.{direction}.schema.json").read_text(encoding="utf-8"))
                if (name, direction) == ("pulse_transition", "input"):
                    public = json.dumps(advertised)
                    assert '"spec_validation"' not in public
                    assert '"submit_evaluation"' not in public
                    assert '"delete_evaluation"' not in public
                    validation = next(
                        branch["properties"]["validation"] for branch in advertised["oneOf"]
                        if "validation" in branch["properties"]
                    )
                    assert set(validation["properties"]) == {
                        "expected_planning_manifest", "findings", "checklist", "knowledge_resolutions", "qualitative_assessment",
                    }
                    Draft202012Validator.check_schema(advertised)
                else:
                    assert advertised == exact
                Draft202012Validator.check_schema(exact)

        resources = await client.list_resources()
        assert {str(item.uri) for item in resources} == {item.uri for item in operational_resources()}
        uri = "pulse-lite://guides/bootstrap"
        arguments = {"board_id": "board-1", "target_type": "resource", "target_id": uri}

        invalid = await client.call_tool_mcp("pulse_read", {**arguments, "unknown": "private-value"})
        assert invalid.isError
        assert invalid.structuredContent["error"]["code"] == "VALIDATION_ERROR"
        assert "private-value" not in invalid.content[0].text
        bad_scenario = await client.call_tool_mcp("pulse_scenario_save", {
            "board_id": "board-1", "spec_id": "spec", "scenario_id": "scenario",
            "request_id": "edit", "expected_revision": 3, "patch": {"criterion_ids": ["private-value"]},
        })
        issue, = bad_scenario.structuredContent["error"]["details"]["issues"]
        assert bad_scenario.isError
        assert issue["field"] == "patch" and issue["unknown_fields"] == ["criterion_ids"]
        assert "linked_criteria" in issue["allowed_fields"]
        assert "private-value" not in bad_scenario.content[0].text
        assert resolve_actor.await_count == 0
        assert not openings

        denied = await client.call_tool_mcp("pulse_read", {**arguments, "board_id": "board-2"})
        assert denied.isError
        assert denied.structuredContent["error"]["code"] == "NOT_FOUND"
        assert not openings

        fallback_schema = Draft202012Validator(listed["pulse_read"].outputSchema)
        for guide in resources:
            native, = await client.read_resource(guide.uri)
            result = await client.call_tool_mcp("pulse_read", {**arguments, "target_id": str(guide.uri)})
            assert not result.isError, result.content
            fallback_schema.validate(result.structuredContent)
            assert result.structuredContent["result"]["content"] == native.text
            assert json.loads(result.content[0].text) == result.structuredContent
        assert openings == [actor] * len(resources)

        actor.permissions = []
        forbidden = await client.call_tool_mcp("pulse_read", arguments)
        assert forbidden.isError
        assert forbidden.structuredContent["error"]["code"] == "POLICY_BLOCKED"

        missing_scope = await client.call_tool_mcp("pulse_list", {"board_id": "board-1", "entity_type": "resource"})
        assert missing_scope.isError
        assert missing_scope.structuredContent["error"]["code"] == "VALIDATION_ERROR"


def test_lite_streamable_http_uses_request_credentials_and_scoped_uow():
    identity = AgentAuthSession("alice", "Alice", True, metadata={"realm_id": "local"}, permissions=())
    board = SimpleNamespace(
        id="board-1", owner_id="owner", realm_id="local", settings={},
        updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    tenant_board = SimpleNamespace(id="tenant-board", owner_id="owner", realm_id="other")
    executed = []

    async def authenticate(credential):
        if credential is not None and credential.source == "authorization_bearer" and credential.value == "test-only-key":
            return identity
        return None

    async def has_access(agent_id, board_id):
        return agent_id == identity.agent_id and board_id in {board.id, tenant_board.id}

    async def lookup_board(board_id):
        executed.append(board_id)
        return {board.id: board, tenant_board.id: tenant_board}.get(board_id)

    async def empty_board_progress(board_id):
        assert board_id == board.id
        for source in ():
            yield source

    read_directory = AsyncMock(return_value=(1, [{"id": board.id, "name": "Work", "description": None}]))

    @asynccontextmanager
    async def open_uow(*, actor):
        assert actor.actor_id == identity.agent_id
        yield SimpleNamespace(
            services=SimpleNamespace(
                guidelines=SimpleNamespace(get_board_guidelines=AsyncMock(return_value=[])),
                design_systems=SimpleNamespace(get_board_effective_design_system=AsyncMock(return_value=None)),
                agent_authentication=SimpleNamespace(
                    agent_has_board_access=has_access,
                    list_accessible_board_ids_for_agent=AsyncMock(return_value=[]),
                ),
            ),
            boards=SimpleNamespace(get=lookup_board),
            lite_progress=SimpleNamespace(board_spec_progress=empty_board_progress),
            board_overview=SimpleNamespace(list_granted_boards=read_directory),
            commit=AsyncMock(),
            begin_consistent_read=AsyncMock(),
            begin_write=AsyncMock(side_effect=OperationalError(None, None, sqlite3.OperationalError("database is locked"))),
        )

    composition = RuntimeComposition(
        settings_provider=None, auth_provider=None, storage_provider=None, event_bus=None, uow_factory=open_uow,
    )
    with runtime_composition_scope(composition):
        register_community_mcp_host()
        register_mcp_authenticator(SimpleNamespace(authenticate=authenticate))

    def body(response):
        assert response.status_code == 200, response.text
        if response.headers["content-type"].startswith("application/json"):
            return response.json()
        return json.loads(next(line[6:] for line in response.text.splitlines() if line.startswith("data: ")))

    with TestClient(build_lite_mcp_asgi_app(composition)) as http:
        headers = {"accept": "application/json, text/event-stream"}
        init = http.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "transport test", "version": "1"}},
        })
        protocol = body(init)["result"]["protocolVersion"]
        headers.update({"mcp-protocol-version": protocol, "mcp-session-id": init.headers["mcp-session-id"]})
        ready = http.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert ready.status_code == 202

        def call(board_id, request_id, *, with_key, name="pulse_read", arguments=None):
            if arguments is None:
                arguments = {"target_type": "resource", "target_id": "pulse-lite://guides/bootstrap"}
            request_headers = {**headers, "authorization": "Bearer test-only-key"} if with_key else headers
            return body(http.post("/mcp", headers=request_headers, json={
                "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": (
                    {"board_id": board_id, **arguments} if board_id is not None else arguments
                )},
            }))["result"]

        accepted = call(board.id, 2, with_key=True)
        assert not accepted["isError"]
        assert accepted["structuredContent"]["result"]["name"] == "bootstrap"
        for refused in (call(board.id, 3, with_key=False), call("board-2", 4, with_key=True)):
            assert refused["isError"]
            assert refused["structuredContent"]["error"]["code"] == "NOT_FOUND"
        assert executed == [board.id, board.id]
        next_board = call(board.id, 5, with_key=True, name="pulse_next", arguments={
            "target_type": "board", "target_id": board.id,
        })
        assert not next_board["isError"]
        assert next_board["structuredContent"]["target"] == {"type": "board", "id": board.id}
        assert next_board["structuredContent"]["metrics"]["implementation"]["percent"] == "unknown"
        report = {
            "card_id": "card-1", "request_id": "report-1", "expected_revision": 1,
            "expected_spec_revision": 1, "summary": "Still working",
        }
        no_credential = call(board.id, 6, with_key=False, name="pulse_report_progress", arguments=report)
        assert no_credential["isError"]
        assert no_credential["structuredContent"]["error"]["code"] == "NOT_FOUND"
        busy = call(board.id, 7, with_key=True, name="pulse_report_progress", arguments=report)
        assert busy["isError"]
        assert busy["structuredContent"]["error"]["retryable"] is True
        assert busy["structuredContent"]["error"]["details"]["reason"] == "persistence_busy"
        assert executed == [board.id] * 5
        cross_realm = call(tenant_board.id, 12, with_key=True)
        assert cross_realm["structuredContent"]["error"]["code"] == "NOT_FOUND"
        assert executed[-1] == tenant_board.id
        query = {"query": "Delivery"}
        anonymous = call(None, 8, with_key=False, name="pulse_knowledge_search", arguments=query)
        assert anonymous["isError"]
        assert anonymous["structuredContent"]["error"]["code"] == "NOT_FOUND"
        authenticated = call(None, 9, with_key=True, name="pulse_knowledge_search", arguments=query)
        assert not authenticated["isError"], authenticated
        assert authenticated["structuredContent"] == {"hits": [], "next_cursor": None}
        project = {"request_id": "new-board", "patch": {"name": "Project"}}
        anonymous = call(None, 10, with_key=False, name="pulse_project_save", arguments=project)
        assert anonymous["structuredContent"]["error"]["code"] == "NOT_FOUND"
        busy = call(None, 11, with_key=True, name="pulse_project_save", arguments=project)
        assert busy["structuredContent"]["error"]["details"]["reason"] == "persistence_busy"
        directory = {"entity_type": "board"}
        anonymous = call(None, 13, with_key=False, name="pulse_list", arguments=directory)
        assert anonymous["isError"]
        assert anonymous["structuredContent"]["error"]["code"] == "NOT_FOUND"
        read_directory.assert_not_awaited()
        authenticated = call(None, 14, with_key=True, name="pulse_list", arguments=directory)
        assert not authenticated["isError"], authenticated
        assert authenticated["structuredContent"] == {
            "items": [{"id": board.id, "name": "Work", "description": None}],
            "total_hint": 1, "next_cursor": None, "agent_id": identity.agent_id, "agent_name": "Alice",
        }
        read_directory.assert_awaited_once_with(identity.agent_id, offset=0, limit=25)
        board_id = authenticated["structuredContent"]["items"][0]["id"]
        accepted = call(board_id, 15, with_key=True)
        assert not accepted["isError"]
        name_as_id = call("Work", 16, with_key=True)
        assert name_as_id["isError"]
        assert name_as_id["structuredContent"]["error"]["details"] == {
            "reason": "board_id_unavailable",
            "remediation": {"tool": "pulse_list", "arguments": directory, "result_field": "items[].id"},
        }
        explicit = call(None, 17, with_key=True, name="pulse_list", arguments={**directory, "projection": "native"})
        assert explicit["structuredContent"] == authenticated["structuredContent"]


@pytest.mark.asyncio
async def test_lite_spec_child_pages_keep_order_and_reject_stale_cursors(monkeypatch):
    actor = ActorContext("alice", "mcp", actor_kind="agent", board_id="board-1", realm_id="local")
    criteria = [
        {"id": "ac_first", "text": "Pass the first test", "status": "active", "linked_task_ids": ["task-1"]},
        {"id": "ac_second", "text": "Pass the second test", "status": "active", "linked_task_ids": ["task-2"]},
    ]
    read = AsyncMock(return_value={"result": {"acceptance_criteria": criteria}, "revision": 7})
    monkeypatch.setattr(lite_mcp_list, "read_entity", read)
    uow = object()

    @asynccontextmanager
    async def open_uow(resolved):
        assert resolved is actor
        yield uow

    async with Client(build_lite_mcp_host(AsyncMock(return_value=actor), open_uow)) as client:
        request = {
            "board_id": "board-1", "entity_type": "criterion",
            "filter": {"parent_id": "spec-1", "query": "pass"},
            "projection": "full", "limit": 1,
        }
        missing_scope = {key: value for key, value in request.items() if key != "filter"}
        refused = await client.call_tool_mcp("pulse_list", missing_scope)
        assert refused.isError
        assert refused.structuredContent["error"]["code"] == "VALIDATION_ERROR"
        read.assert_not_awaited()

        first = await client.call_tool_mcp("pulse_list", request)
        assert not first.isError, first.content
        assert first.structuredContent["total_hint"] == 2
        assert first.structuredContent["items"][0]["detail"] == criteria[0]
        read.assert_awaited_once_with(
            board_id="board-1", target_type="spec", target_id="spec-1", actor=actor, uow=uow, profile="full",
        )
        follow_up = {**request, "cursor": first.structuredContent["next_cursor"]}
        second = await client.call_tool_mcp("pulse_list", follow_up)
        assert not second.isError
        assert second.structuredContent["items"][0]["detail"] == criteria[1]
        assert second.structuredContent["next_cursor"] is None
        criteria[1]["text"] = "Pass the adjusted second test"
        stale = await client.call_tool_mcp("pulse_list", follow_up)
        assert stale.isError
        assert stale.structuredContent["error"]["code"] == "CONFLICT"


@pytest.mark.asyncio
async def test_lite_resource_list_uses_the_workspace_resolver_and_revision():
    actor = ActorContext(
        "alice", "mcp", actor_kind="agent", board_id="board-1", realm_id="local",
        permissions=["board.read", "spec.entity.read"],
    )
    board = SimpleNamespace(id="board-1", owner_id="owner", realm_id="local")
    spec = SimpleNamespace(id="spec-1", board_id=board.id)
    attachment = {
        "resource_type": "knowledge_base", "resource_id": "kb-copy", "title": "Inherited guide",
        "unique_resource_id": "knowledge_base:kb-root", "attachment_kind": "inherited_reference",
        "source_entity_type": "refinement", "source_entity_id": "refinement-1",
        "effective": True, "inherited": True,
        "revision_stamp": {"root_id": "kb-root", "source_revision": "4", "source_content_sha256": "b" * 64},
        "raw": {"relevance_links": [{"entity_type": "functional_requirement", "entity_id": "fr-1"}]},
    }
    resolve_lineage = AsyncMock(return_value=SimpleNamespace(to_dict=lambda: {"attachments": [attachment]}))
    uow = SimpleNamespace(
        begin_consistent_read=AsyncMock(),
        boards=SimpleNamespace(get=AsyncMock(return_value=board)),
        services=SimpleNamespace(
            specs=SimpleNamespace(get_spec=AsyncMock(return_value=spec)),
            resource_gate=SimpleNamespace(_resolve_resource_lineage=resolve_lineage),
        ),
    )

    @asynccontextmanager
    async def open_uow(resolved):
        assert resolved is actor
        yield uow

    async with Client(build_lite_mcp_host(AsyncMock(return_value=actor), open_uow)) as client:
        result = await client.call_tool_mcp("pulse_list", {
            "board_id": board.id, "entity_type": "resource",
            "filter": {"parent_type": "spec", "parent_id": spec.id, "resource_type": "knowledge_base"},
        })
        assert not result.isError, result.content
        assert result.structuredContent["total_hint"] == 1
        item, = result.structuredContent["items"]
        assert item["versioned_projection_id"] == "knowledge_base:kb-root@4"
        assert item["representative_resource_id"] == "kb-copy"
        assert item["provenance"]["source_entity_id"] == "refinement-1"
        assert item["relevance_links"] == attachment["raw"]["relevance_links"]
        assert item["body_omitted_reason"] == "profile_summary"
        resolve_lineage.assert_awaited_once_with(
            board.id, "spec", spec.id, include_coverage=False, projection_profile="summary",
        )


@pytest.mark.asyncio
async def test_next_with_restricted_material_withholds_content_and_start():
    from pulse_lite.inbound.lite_mcp_context import with_board_material

    actor = ActorContext("agent", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=["board.read"])
    services = SimpleNamespace(
        guidelines=SimpleNamespace(get_board_guidelines=AsyncMock(return_value=[
            {"guideline": {"id": "protected", "content": "restricted information"}},
        ])),
        design_systems=SimpleNamespace(get_board_effective_design_system=AsyncMock(return_value=None)),
    )
    original = {"next_step": {"tool": "pulse_transition", "instruction": "Start the Task.", "state": "actionable"}}
    response = await with_board_material(original, actor=actor, uow=SimpleNamespace(services=services), board_id="work")
    assert response["next_step"]["state"] == "blocked"
    assert "tool" not in response["next_step"]
    assert "restricted information" not in json.dumps(response)
    assert original["next_step"]["state"] == "actionable"
