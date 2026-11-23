import json

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.mcp import server as native_mcp
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.sqlalchemy_models import SpecKnowledgeBase
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_spec_b_knowledge_propagation_e2e import (
    ACTOR_ID, BOARD_ID, _install_real_mcp_runtime, _seed_spec_cards, spec_b_runtime,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["reference", "snapshot", "drop"])
async def test_card_knowledge_detail_preserves_effective_assignments(spec_b_runtime, monkeypatch, mode):
    runtime = spec_b_runtime
    card_id = "knowledge-card"
    selected, unselected = "selected-source", "unselected-source"
    await _seed_spec_cards(runtime, spec_id="knowledge-spec", card_ids=(card_id,), roots=(selected, unselected))
    _install_real_mcp_runtime(monkeypatch)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: runtime.uow_factory)
    native_scope = {"board_id": BOARD_ID, "card_id": card_id}
    selection = json.loads(await native_mcp.okto_pulse_replace_card_knowledge_assignments.fn(
        **native_scope, request={
            "knowledge_ids": [selected], "mode": "reference" if mode == "drop" else mode,
            "justification": "Select one source", "idempotency_key": "select", "expected_revision": 0,
        },
    ))
    assert selection["success"] is True
    if mode == "drop":
        dropped = json.loads(await native_mcp.okto_pulse_drop_card_knowledge_assignments.fn(
            **native_scope, request={
                "knowledge_ids": [selected], "justification": "Remove the selected source",
                "idempotency_key": "drop", "expected_revision": selection["revision"],
            },
        ))
        assert dropped["success"] is True

    async with runtime.sessions() as session:
        source = await session.get(SpecKnowledgeBase, selected)
        source.content = "Updated body"
        source.source_version = 2
        await session.commit()

    async def resolve_actor(board_id):
        if board_id == BOARD_ID:
            return ActorContext(ACTOR_ID, "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                                permissions=_BOARD_OPERATIONS)
        return None

    host = build_lite_mcp_host(resolve_actor, lambda actor: runtime.uow_factory(actor=actor))
    async with Client(host) as lite:
        request = {
            "board_id": BOARD_ID, "target_type": "resource", "profile": "knowledge",
            "scope_ref": {"type": "card", "id": card_id},
        }
        native_list = json.loads(await native_mcp.okto_pulse_list_knowledge.fn(
            board_id=BOARD_ID, entity_type="card", entity_id=card_id,
        ))
        assert native_list["count"] == (0 if mode == "drop" else 1)
        for item in native_list["knowledge_bases"]:
            identity = item["id"]
            native = json.loads(await native_mcp.okto_pulse_get_card_knowledge.fn(
                **native_scope, knowledge_id=identity,
            ))
            detail = await lite.call_tool_mcp("pulse_read", {**request, "target_id": identity})
            assert not detail.isError, detail.content
            assert detail.structuredContent["result"] == native["knowledge"]
            assert detail.structuredContent["profile"] == "knowledge"
            assert detail.structuredContent["provenance"] == [request["scope_ref"]]
            if mode == "reference":
                assert detail.structuredContent["result"]["content"] == "Updated body"
            else:
                assert detail.structuredContent["result"]["content"] != "Updated body"
                assert detail.structuredContent["result"]["knowledge_assignment"]["stale"] is True

        for identity in ((unselected, selected) if mode == "drop" else (unselected,)):
            refused = await lite.call_tool_mcp("pulse_read", {**request, "target_id": identity})
            assert refused.isError and refused.structuredContent["error"]["code"] == "NOT_FOUND", refused.content
