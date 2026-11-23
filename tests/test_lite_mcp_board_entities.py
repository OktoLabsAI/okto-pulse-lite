import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.enums import IdeationComplexity, IdeationStatus, RefinementStatus, StoryStatus
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Board, Ideation, Refinement, Story, StoryIdeationLink, Topic
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_native_board_lists_preserve_five_entity_filters_and_counts(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "board-entities.db")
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
    no_commit = AsyncMock(side_effect=AssertionError("Board entity lists must not commit"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local"),
                Board(id="outside", name="Outside", owner_id="someone", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Topic(id="topic", board_id="work", name="Alpha", created_by="reader"),
                Topic(id="topic-extra", board_id="work", name="Zulu", created_by="reader"),
                Topic(id="topic-archive", board_id="work", name="Hidden", created_by="reader", archived=True),
                Topic(id="foreign-topic", board_id="outside", name="Private", created_by="someone"),
                Ideation(id="idea", board_id="work", title="With refinement", created_by="reader",
                         status=IdeationStatus.DONE, complexity=IdeationComplexity.MEDIUM, labels=["risk"]),
                Ideation(id="idea-pending", board_id="work", title="Awaiting refinement", created_by="reader",
                         status=IdeationStatus.DONE, complexity=IdeationComplexity.MEDIUM, labels=["risk"]),
                Ideation(id="foreign-idea", board_id="outside", title="Private", created_by="someone"),
            ])
            await session.flush()
            session.add_all([
                Refinement(id="ref-pending", ideation_id="idea", board_id="work", title="No Spec",
                           delivery_context="greenfield", status=RefinementStatus.DONE, created_by="reader",
                           in_scope=["Retained"], labels=["risk"]),
                Refinement(id="ref-complete", ideation_id="idea", board_id="work", title="Has Spec",
                           delivery_context="greenfield", status=RefinementStatus.DONE, created_by="reader"),
                Refinement(id="foreign-ref", ideation_id="foreign-idea", board_id="outside", title="Private",
                           delivery_context="greenfield", created_by="someone"),
                Story(id="linked", topic_id="topic", board_id="work", title="Linked", description="Authored",
                      status=StoryStatus.CONVERTED, screen_mockups=[{"id": "mock", "html_content": "<p>Private body</p>"}],
                      created_by="reader"),
                Story(id="unlinked", topic_id="topic", board_id="work", title="Unlinked", description="Authored",
                      status=StoryStatus.READY, created_by="reader"),
                Story(id="archived", topic_id="topic", board_id="work", title="Archived", description="Authored",
                      status=StoryStatus.READY, archived=True, created_by="reader"),
            ])
            await session.flush()
            session.add_all([
                _draft_spec(actor, "spec", ideation_id="idea", refinement_id="ref-complete",
                            labels=["risk"], assignee_id="reader"),
                _draft_spec(actor, "other-tag", labels=["risk-review"], assignee_id="reader"),
                _draft_spec(actor, "archived-spec", labels=["risk"], archived=True),
                StoryIdeationLink(id="link", story_id="linked", ideation_id="idea", board_id="work", created_by="reader"),
            ])

        def open_uow(principal):
            return uows(actor=principal)

        native = await native_mcp.mcp.get_tool("okto_pulse_list_by_board")
        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def listing(kind, filters=None, **window):
                arguments = {"board_id": "work", "entity_type": kind, "projection": "native"}
                if filters is not None:
                    arguments["filter"] = filters
                return await mcp.call_tool_mcp("pulse_list", arguments | window)

            async def parity(kind, filters=None, **window):
                reply = await listing(kind, filters, **window)
                assert not reply.isError, reply.content
                native_filters = dict(filters or {})
                if "parent_id" in native_filters:
                    alias = "topic_id" if kind == "story" else "ideation_id"
                    native_filters[alias] = native_filters.pop("parent_id")
                expected = json.loads(await native.fn(
                    board_id="work", entity_type=kind, filters=native_filters, **window,
                ))
                actual = reply.structuredContent
                assert actual["items"] == expected.pop("items")
                assert actual["board_page"] == expected
                assert actual["total_hint"] == expected["total"]
                return actual

            spec = await parity("spec", {"status": "draft", "labels": "risk", "assignee_id": "reader"})
            assert [item["id"] for item in spec["items"]] == ["spec"]
            assert spec["board_page"]["total_overall"] == 2
            archived = await parity("spec", {"include_archived": True, "labels": ["risk"]})
            assert {item["id"] for item in archived["items"]} == {"archived-spec", "spec"}

            ideas = await parity("ideation", {"status": "done", "derivation_pending": True, "labels": ["risk"]})
            assert [item["id"] for item in ideas["items"]] == ["idea-pending"]
            ready = await parity("ideation", {"derivation_pending": False})
            assert ready["items"][0]["active_refinement_count"] == 2

            refinements = await parity("refinement", {"parent_id": "idea", "derivation_pending": True})
            assert [item["id"] for item in refinements["items"]] == ["ref-pending"]
            assert refinements["items"][0]["in_scope"] == ["Retained"]
            complete = await parity("refinement", {"parent_id": "idea", "derivation_pending": False})
            assert complete["items"][0]["active_spec_count"] == 1
            outside = await parity("refinement", {"parent_id": "foreign-idea"})
            assert outside["items"] == [] and outside["board_page"]["total_overall"] == 0

            linked = await parity("story", {"parent_id": "topic", "linked": True, "converted": True})
            assert [item["id"] for item in linked["items"]] == ["linked"]
            assert linked["items"][0]["screen_mockups_count"] == linked["items"][0]["ideation_links_count"] == 1
            unlinked = await parity("story", {"linked": False, "converted": False})
            assert [item["id"] for item in unlinked["items"]] == ["unlinked"]

            topics = await parity("topic", limit=1)
            assert topics["items"][0]["id"] == "topic"
            assert topics["items"][0]["active_count"] == 2
            assert topics["items"][0]["archived_count"] == 1
            assert topics["board_page"]["total_overall"] == 2
            second = await parity("topic", limit=1, offset=1)
            via_cursor = (await listing("topic", limit=1, cursor=topics["next_cursor"])).structuredContent
            assert via_cursor == second
            assert (await parity("topic", {"include_archived": True}))["board_page"]["total"] == 3
            assert (await parity("topic", limit=200, offset=2**63 - 1))["items"] == []

            for reply in (
                await listing("refinement"), await listing("story", {"linked": "linked"}),
                await listing("spec", {"derivation_pending": True}), await listing("topic", {"labels": "risk"}),
                await listing("topic", limit=1, cursor=topics["next_cursor"], offset=1),
                await listing("spec", limit=1, cursor=topics["next_cursor"]),
            ):
                assert reply.isError and reply.structuredContent["error"]["code"] == "VALIDATION_ERROR"

            current_actor = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=("board.read",))
            denied = await listing("story")
            assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
