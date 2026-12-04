from datetime import datetime, timezone
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardPriority, CardStatus, CardType
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Attachment, Board, Card, Comment, QAItem
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_card_detail_and_status_pages_preserve_native_scope_and_projection(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "card-reads.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    current_actor = actor

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    ctx = SimpleNamespace(agent_id=actor.actor_id, agent_name="Reader", realm_id="local", permissions=actor.permissions)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=ctx))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    no_commit = AsyncMock(side_effect=AssertionError("Card projections must not commit"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)

    recorded_at = datetime(2026, 11, 20, 11, tzinfo=timezone.utc)
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local"),
                Board(id="other", name="Other", owner_id="someone", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                _draft_spec(actor, "spec"),
                _draft_spec(ActorContext("someone", "mcp", board_id="other"), "other-spec"),
            ])
            await session.flush()
            session.add_all([
                Card(id="task", board_id="work", spec_id="spec", title="Task", details="<p>Reusable detail</p>",
                     priority=CardPriority.HIGH, assignee_id="reader", created_by="reader",
                     test_scenario_ids=["sc_flow"], created_at=recorded_at, updated_at=recorded_at),
                Card(id="test", board_id="work", spec_id="spec", title="Test", card_type=CardType.TEST,
                     status=CardStatus.IN_PROGRESS, priority=CardPriority.HIGH, created_by="reader"),
                Card(id="bug", board_id="work", spec_id="spec", title="Bug", card_type=CardType.BUG,
                     status=CardStatus.CANCELLED, created_by="reader", cancellation_reason="Duplicate",
                     cancelled_by="reader", cancelled_at=recorded_at),
                Card(id="closed", board_id="work", title="Closed", status=CardStatus.DONE, created_by="reader"),
                Card(id="archived", board_id="work", title="Archived", status=CardStatus.STARTED, archived=True,
                     pre_archive_status=CardStatus.IN_PROGRESS, created_by="reader"),
                Card(id="external", board_id="other", spec_id="other-spec", title="Private", created_by="someone"),
            ])
            await session.flush()
            session.add_all([
                Attachment(id="attachment", card_id="task", filename="report.txt", original_filename="Report.txt",
                           mime_type="text/plain", size=8, path=str(tmp_path / "report.txt"), uploaded_by="reader"),
                QAItem(id="question", card_id="task", question="Which report?", answer="Use the authored report",
                       asked_by="reviewer", answered_by="reader"),
                Comment(id="comment", card_id="task", content="Reviewed", author_id="reviewer"),
            ])

        def open_uow(principal):
            return uows(actor=principal)

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def detail(card_id, **overrides):
                arguments = {"board_id": "work", "target_type": "card", "target_id": card_id, "profile": "detail"}
                return await mcp.call_tool_mcp("pulse_read", arguments | overrides)

            async def listing(filters=None, **window):
                arguments = {"board_id": "work", "entity_type": "card", "projection": "native"}
                if filters is not None:
                    arguments["filter"] = filters
                return await mcp.call_tool_mcp("pulse_list", arguments | window)

            legacy_detail = await native_mcp.mcp.get_tool("okto_pulse_get_card")
            for card_id in ("task", "test", "bug", "archived"):
                reply = await detail(card_id)
                assert not reply.isError, reply.content
                actual = reply.structuredContent
                expected = json.loads(await legacy_detail.fn(board_id="work", card_id=card_id))
                assert actual["result"] == expected
                assert actual["provenance"] == [{"type": "card", "id": card_id}]
                if card_id == "task":
                    assert expected["updated_at"] != expected["created_at"]
                    assert expected["attachments"] == [{
                        "id": "attachment", "filename": "Report.txt", "mime_type": "text/plain",
                        "size": 8, "uploaded_by": "reader",
                    }]
                    assert expected["qa_items"][0]["answer"] == "Use the authored report"
                    assert expected["comments"][0]["author_id"] == "reviewer"
                if card_id == "test":
                    assert "updated_at" not in expected
                if card_id == "bug":
                    assert expected["cancellation_reason"] == "Duplicate"
                if card_id == "archived":
                    assert expected["status"] == "started" and expected["pre_archive_status"] == "in_progress"

            legacy_list = await native_mcp.mcp.get_tool("okto_pulse_list_cards_by_status")
            for filters, window in (
                (None, {}), ({"status": "open"}, {}), ({"status": "in_progress"}, {}),
                ({"parent_id": "spec", "priority": "high", "assignee_id": "reader"}, {}),
                ({"include_archived": True}, {}), ({"parent_id": "other-spec"}, {}),
                (None, {"limit": 1, "offset": 1}), (None, {"limit": 200, "offset": 2**63 - 1}),
            ):
                reply = await listing(filters, **window)
                assert not reply.isError, reply.content
                actual = reply.structuredContent
                legacy_filters = {("spec_id" if key == "parent_id" else key): value for key, value in (filters or {}).items()}
                expected = json.loads(await legacy_list.fn(board_id="work", **legacy_filters, **window))
                assert actual["items"] == expected.pop("cards")
                assert actual["card_page"] == expected
                assert actual["total_hint"] == expected["filtered_count"]
                assert expected["total_all"] == (5 if filters and filters.get("include_archived") else 4)

            first = (await listing(limit=1)).structuredContent
            following = (await listing(limit=1, cursor=first["next_cursor"])).structuredContent
            offset_page = (await listing(limit=1, offset=1)).structuredContent
            assert following == offset_page

            for reply, code in (
                (await detail("external"), "NOT_FOUND"),
                (await detail("task", limit=10), "VALIDATION_ERROR"),
                (await listing({"status": "started"}), "VALIDATION_ERROR"),
                (await listing({"priority": "unknown"}), "VALIDATION_ERROR"),
                (await listing({"status": "open"}, limit=1, cursor=first["next_cursor"]), "VALIDATION_ERROR"),
                (await listing(limit=1, cursor=first["next_cursor"], offset=0), "VALIDATION_ERROR"),
            ):
                assert reply.isError and reply.structuredContent["error"]["code"] == code

            current_actor = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=("board.read",))
            for reply in (await detail("task"), await listing()):
                assert reply.isError and reply.structuredContent["error"]["code"] == "POLICY_BLOCKED"
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
