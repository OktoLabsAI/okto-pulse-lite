import json
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from core.mcp import server as native_mcp
from core.ports.authentication import Principal
from pulse_lite.adapters.sqlalchemy_models import SpecKnowledgeBase
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.router import api_router

from test_spec_b_knowledge_propagation_e2e import (
    ACTOR_ID, BOARD_ID, _install_real_mcp_runtime, _seed_spec_cards, spec_b_runtime,
)


@pytest.mark.asyncio
async def test_card_knowledge_assignment_rest_matches_native_workflow(spec_b_runtime, monkeypatch):
    runtime = spec_b_runtime
    card_id, root = "assignment-card", "assignment-source"
    await _seed_spec_cards(runtime, spec_id="assignment-spec", card_ids=(card_id,), roots=(root, "unselected"))
    _install_real_mcp_runtime(monkeypatch)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: runtime.uow_factory)
    native_scope = {"board_id": BOARD_ID, "card_id": card_id}

    app = FastAPI()
    app.include_router(api_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=runtime.uow_factory)
    actor_id = ACTOR_ID
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        subject=actor_id, actor_kind="human", realm_id="local",
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest:
        path = f"/api/v1/cards/{card_id}/knowledge-assignments"

        async def state():
            native = json.loads(await native_mcp.okto_pulse_get_card_knowledge_propagation.fn(**native_scope))
            response = await rest.get(path)
            assert response.status_code == 200, response.text
            assert response.json() == native
            return native

        async def mutate(method, suffix, tool, payload):
            response = await rest.request(method, path + suffix, json=payload)
            assert response.status_code == 200, response.text
            receipt = response.json()
            assert receipt["replayed"] is False
            native = json.loads(await tool.fn(**native_scope, request=payload))
            assert native == {"success": True, **receipt, "replayed": True}
            replay = await rest.request(method, path + suffix, json=payload)
            assert replay.status_code == 200, replay.text
            assert replay.json() == {**receipt, "replayed": True}
            return receipt

        assert (await state())["revision"] == 0
        replaced = await mutate("PUT", "", native_mcp.okto_pulse_replace_card_knowledge_assignments, {
            "knowledge_ids": [root], "mode": "snapshot", "justification": "Pin selected source",
            "idempotency_key": "replace", "expected_revision": 0,
        })
        assert replaced["revision"] == 1
        assert [item["root_knowledge_id"] for item in replaced["assignments"]] == [root]

        async with runtime.sessions() as session:
            source = await session.get(SpecKnowledgeBase, root)
            source.content = "New source content"
            source.source_version = 2
            await session.commit()
        assert (await state())["assignments"][0]["stale"] is True

        refreshed = await mutate("POST", "/refresh", native_mcp.okto_pulse_refresh_card_knowledge_assignments, {
            "knowledge_ids": [root], "idempotency_key": "refresh", "expected_revision": replaced["revision"],
        })
        current = await state()
        assert current["revision"] == refreshed["revision"] == 2
        assert current["assignments"][0]["stale"] is False

        drop = {"knowledge_ids": [], "justification": "Clear the effective selection", "idempotency_key": "drop",
                "expected_revision": current["revision"]}
        stale = {**drop, "expected_revision": replaced["revision"], "idempotency_key": "stale-drop"}
        rejected = await rest.post(path + "/drop", json=stale)
        assert rejected.status_code == 409, rejected.text
        native_rejection = json.loads(await native_mcp.okto_pulse_drop_card_knowledge_assignments.fn(
            **native_scope, request=stale,
        ))
        assert rejected.json() == native_rejection
        assert await state() == current

        dropped = await mutate("POST", "/drop", native_mcp.okto_pulse_drop_card_knowledge_assignments, drop)
        assert dropped["revision"] == 3
        final = await state()
        assert final["selection_state"] == "explicit_empty"

        extra_field = await rest.put(path, json={
            "knowledge_ids": [root], "mode": "snapshot", "justification": "Extra body field",
            "idempotency_key": "invalid", "expected_revision": final["revision"], "board_id": BOARD_ID,
        })
        assert extra_field.status_code == 422
        actor_id = "outside"
        assert (await rest.get(path)).status_code == 404
