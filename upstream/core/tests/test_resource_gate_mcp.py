from __future__ import annotations

from mcp_runtime_testing import register_mcp_test_runtime

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select

from core.mcp import server as mcp_server
from sqlalchemy_test_models import Board, Ideation, ResourceNotApplicable


USER_ID = "resource-gate-mcp-agent"


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"


def _stub_ctx():
    return type(
        "Ctx",
        (),
        {
            "agent_id": USER_ID,
            "agent_name": "resource-gate-agent",
            "permissions": [
                "ideation.entity.read",
                "ideation.entity.edit_fields",
                "spec.entity.read",
                "spec.entity.edit_fields",
                "card.entity.read",
                "card.entity.edit_fields",
            ],
        },
    )()


async def _call(name: str, **kwargs) -> dict:
    from core.infra.database import get_session_factory

    register_mcp_test_runtime(get_session_factory())
    tool = await mcp_server.mcp.get_tool(name)
    raw = await tool.fn(**kwargs)
    return json.loads(raw)


@pytest.fixture(autouse=True)
def _stub_auth():
    with patch.object(mcp_server, "_get_agent_ctx", AsyncMock(return_value=_stub_ctx())):
        yield


@pytest.fixture
async def _seed_ideation(db_factory):
    board_id = _id("board")
    ideation_id = _id("idea")
    async with db_factory() as db:
        db.add(Board(id=board_id, name="Resource Gate MCP", owner_id=USER_ID))
        db.add(
            Ideation(
                id=ideation_id,
                board_id=board_id,
                title="MCP Resource Gate ideation",
                created_by=USER_ID,
            )
        )
        await db.commit()
    return board_id, ideation_id


@pytest_asyncio.fixture
async def resource_gate_client():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from core.ports.authentication import Principal
    from pulse_lite.api.auth_deps import get_current_principal
    from pulse_lite.api.resource_gate import router

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject=USER_ID, realm_id="local", actor_kind="human",
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_resource_gate_mcp_summary_mark_and_clear_na(
    _seed_ideation, db_factory, resource_gate_client,
):
    board_id, ideation_id = _seed_ideation
    path = f"/api/v1/resource-gate/ideation/{ideation_id}"
    mark_path = f"{path}/not-applicable"
    clear_path = f"{mark_path}/architecture"
    params = {"board_id": board_id}
    scope = {"board_id": board_id, "entity_type": "ideation", "entity_id": ideation_id}
    justification = "Architecture does not apply to this text-only operational note."
    reason = "Architecture became applicable after clarification."

    summary = await _call("okto_pulse_get_resource_gate_summary", **scope)
    assert summary["success"] is True
    assert summary["blocking"] is True
    rest_summary = await resource_gate_client.get(path, params=params)
    assert rest_summary.status_code == 200, rest_summary.text
    assert {"success": True, **rest_summary.json()} == summary

    missing = {
        item["resource_type"]: item["state"]
        for item in summary["resources"]
    }
    assert missing["architecture"] == "missing"

    no_reason = await _call(
        "okto_pulse_mark_resource_not_applicable",
        resource_type="architecture",
        **scope,
    )
    assert no_reason["success"] is False
    assert no_reason["code"] == "justification_required"
    rest_no_reason = await resource_gate_client.post(
        mark_path, params=params, json={"resource_type": "architecture", "source_channel": "mcp"},
    )
    assert rest_no_reason.status_code == 400
    assert rest_no_reason.json()["detail"] == {
        "code": no_reason["code"], "message": no_reason["error"], "details": no_reason["details"],
    }

    marked = await _call(
        "okto_pulse_mark_resource_not_applicable",
        resource_type="architecture",
        justification=justification,
        **scope,
    )
    assert marked["success"] is True
    assert marked["warning"]
    by_type = {
        item["resource_type"]: item
        for item in marked["summary"]["resources"]
    }
    assert by_type["architecture"]["state"] == "not_applicable"
    assert by_type["architecture"]["na_mark"]["effective"] is True

    rest_cleared = await resource_gate_client.request(
        "DELETE", clear_path, params=params, json={"reason": reason},
    )
    assert rest_cleared.status_code == 200, rest_cleared.text

    rest_marked = await resource_gate_client.post(
        mark_path, params=params, json={
            "resource_type": "architecture", "source_channel": "mcp", "justification": justification,
        },
    )
    assert rest_marked.status_code == 200, rest_marked.text
    rest_mark = rest_marked.json()
    assert rest_mark["success"] is True and rest_mark["warning"] == marked["warning"]
    rest_architecture = next(
        item for item in rest_mark["summary"]["resources"] if item["resource_type"] == "architecture"
    )
    assert rest_architecture["state"] == "not_applicable"
    assert rest_architecture["na_mark"]["effective"] is True
    marked_summary = await _call("okto_pulse_get_resource_gate_summary", **scope)
    native_architecture = next(
        item for item in marked_summary["resources"] if item["resource_type"] == "architecture"
    )
    assert native_architecture == rest_architecture

    cleared = await _call(
        "okto_pulse_clear_resource_not_applicable",
        resource_type="architecture",
        reason=reason,
        **scope,
    )
    assert cleared["success"] is True
    assert cleared["cleared"] == 1
    assert rest_cleared.json() == cleared
    by_type = {
        item["resource_type"]: item
        for item in cleared["summary"]["resources"]
    }
    assert by_type["architecture"]["state"] == "missing"

    async with db_factory() as db:
        stored = (await db.scalars(select(ResourceNotApplicable).where(
            ResourceNotApplicable.board_id == board_id,
            ResourceNotApplicable.entity_id == ideation_id,
        ))).all()
    assert {row.id for row in stored} == {marked["mark_id"], rest_mark["mark_id"]}
    for row in stored:
        assert row.active is False
        assert row.source_channel == "mcp"
        assert row.justification == justification and row.clear_reason == reason
        assert row.created_by == row.cleared_by == USER_ID
