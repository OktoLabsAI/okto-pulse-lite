import json

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.mcp import server as native_mcp
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.sqlalchemy_models import (
    Ideation, IdeationKnowledgeBase, Refinement, RefinementKnowledgeBase, SpecKnowledgeBase,
)
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_spec_b_knowledge_propagation_e2e import (
    ACTOR_ID, BOARD_ID, _install_real_mcp_runtime, _seed_spec_cards, spec_b_runtime,
)


@pytest.mark.asyncio
async def test_knowledge_list_preserves_native_metadata_and_revisioned_pages(spec_b_runtime, monkeypatch):
    runtime = spec_b_runtime
    roots = ("source-markdown", "source-text", "source-unselected")
    parents = {"ideation": "idea", "refinement": "refinement", "spec": "spec", "card": "card"}
    await _seed_spec_cards(runtime, spec_id=parents["spec"], card_ids=(parents["card"],), roots=roots)
    async with runtime.sessions() as session:
        session.add(Ideation(id=parents["ideation"], board_id=BOARD_ID, title="Idea", created_by=ACTOR_ID))
        await session.flush()
        session.add(Refinement(id=parents["refinement"], ideation_id=parents["ideation"],
                               board_id=BOARD_ID, title="Refinement", created_by=ACTOR_ID))
        await session.flush()
        for suffix, mime in (("markdown", "text/markdown"), ("text", "text/plain")):
            fields = {"title": mime, "content": f"Body for {mime}", "mime_type": mime, "created_by": ACTOR_ID}
            session.add(IdeationKnowledgeBase(id=f"idea-{suffix}", ideation_id=parents["ideation"], **fields))
            session.add(RefinementKnowledgeBase(id=f"refinement-{suffix}", refinement_id=parents["refinement"], **fields))
        source = await session.get(SpecKnowledgeBase, roots[1])
        source.mime_type = "text/plain"
        await session.commit()

    _install_real_mcp_runtime(monkeypatch)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: runtime.uow_factory)
    selection = json.loads(await native_mcp.okto_pulse_replace_card_knowledge_assignments.fn(
        board_id=BOARD_ID, card_id=parents["card"], request={
            "knowledge_ids": list(roots[:2]), "mode": "snapshot", "justification": "Select two sources",
            "idempotency_key": "select", "expected_revision": 0,
        },
    ))
    assert selection["success"] is True
    actor = ActorContext(ACTOR_ID, "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                         permissions=_BOARD_OPERATIONS)

    async def resolve_actor(board_id):
        return actor if board_id == BOARD_ID else None

    async with Client(build_lite_mcp_host(resolve_actor, lambda who: runtime.uow_factory(actor=who))) as lite:
        async def call(filters, *, error=None, **extra):
            reply = await lite.call_tool_mcp("pulse_list", {
                "board_id": BOARD_ID, "entity_type": "resource", "projection": "native",
                "filter": filters, **extra,
            })
            if error:
                assert reply.isError, reply.content
                assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
            else:
                assert not reply.isError, reply.content
            return reply.structuredContent

        for kind, parent_id in parents.items():
            scope = {"parent_type": kind, "parent_id": parent_id}
            native = json.loads(await native_mcp.okto_pulse_list_knowledge.fn(
                board_id=BOARD_ID, entity_type=kind, entity_id=parent_id,
            ))
            assert native["count"] == (3 if kind == "spec" else 2)
            first = await call(scope, limit=1)
            assert first["knowledge_page"] == {"entity_type": kind, "entity_id": parent_id}
            assert first["total_hint"] == native["count"]
            assert first["items"] == native["knowledge_bases"][:1]
            assert first["next_cursor"]
            result = list(first["items"])
            for offset in range(1, native["count"]):
                cursor = first["next_cursor"]
                first = await call(scope, limit=1, cursor=cursor)
                assert first == await call(scope, limit=1, offset=offset)
                result.extend(first["items"])
            assert result == native["knowledge_bases"]
            assert first["next_cursor"] is None
            assert all("content" not in item and item["content_hash"] for item in result)

            mime = {"mime_type": "text/plain"}
            filtered = json.loads(await native_mcp.okto_pulse_list_knowledge.fn(
                board_id=BOARD_ID, entity_type=kind, entity_id=parent_id, filters=mime,
            ))
            page = await call({**scope, **mime, "resource_type": "knowledge_base"})
            assert page["total_hint"] == filtered["count"] == 1
            assert page["items"] == filtered["knowledge_bases"]
            assert (await call(scope, offset=2**63 - 1))["items"] == []

        scope = {"parent_type": "ideation", "parent_id": parents["ideation"]}
        first = await call(scope, limit=1)
        cursor = first["next_cursor"]
        await call(scope, limit=2, cursor=cursor, error="VALIDATION_ERROR")
        await call({**scope, "mime_type": "text/plain"}, limit=1, cursor=cursor, error="VALIDATION_ERROR")
        await call(scope, cursor=cursor, offset=1, error="VALIDATION_ERROR")
        await call({**scope, "resource_type": "architecture"}, error="VALIDATION_ERROR")
        await call({**scope, "parent_id": "missing"}, error="NOT_FOUND")
        await call(scope, board_id="foreign-board", error="NOT_FOUND")

        authorized = actor
        actor = ActorContext("second-agent", "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                             permissions=_BOARD_OPERATIONS)
        await call(scope, limit=1, cursor=cursor, error="VALIDATION_ERROR")
        actor = ActorContext(ACTOR_ID, "mcp", actor_kind="agent", board_id=BOARD_ID, realm_id="local",
                             permissions=("board.read",))
        await call(scope, error="POLICY_BLOCKED")
        actor = authorized

        async with runtime.sessions() as session:
            changed = await session.get(IdeationKnowledgeBase, "idea-markdown")
            changed.title = "Revised title"
            await session.commit()
        stale = await call(scope, limit=1, cursor=cursor, error="CONFLICT")
        assert stale["error"]["details"]["reason"] == "list_cursor_stale"
