import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardType, SpecStatus
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.authentication import Principal
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Board, Card, LiteMutationReceiptRow, Spec, Story, Topic
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import boards
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_retire
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_retire_uses_native_archives_revisions_and_move_gates(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'retire.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uows = CommunityUnitOfWorkFactory(factory)
    owner = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["*"])
    reader = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "spec.entity.read"])
    current_actor = owner

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="owner", realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "skip_task_requirement_link_gate_global": True,
                }),
                Board(id="elsewhere", name="Foreign", owner_id="someone", realm_id="local"),
            ])
            await session.flush()
            active = _draft_spec(owner, "active")
            active.status = SpecStatus.IN_PROGRESS
            session.add_all([
                _draft_spec(owner, "spec"), _draft_spec(owner, "atomic"), _draft_spec(owner, "bad-tree"), active,
                _draft_spec(owner, "lite-mixed"), _draft_spec(owner, "legacy-mixed"),
                _draft_spec(ActorContext("someone", "rest", board_id="elsewhere"), "foreign"),
                Topic(id="topic", board_id="work", name="Intake", created_by="owner"),
            ])
            await session.flush()
            session.add_all([
                Story(id="story", board_id="work", topic_id="topic", title="Record work",
                      description="An optional intake item.", created_by="owner"),
                Card(id="tree-task", board_id="work", spec_id="spec", title="Tree task", created_by="owner"),
                Card(id="tree-test", board_id="work", spec_id="spec", title="Tree test", card_type=CardType.TEST, created_by="owner"),
                Card(id="task", board_id="work", spec_id="active", title="Retire this task", created_by="owner"),
                Card(id="foreign-child", board_id="elsewhere", spec_id="bad-tree", title="Legacy corrupt link", created_by="someone"),
                *(Card(id=f"{channel}-archived-child", board_id="work", spec_id=f"{channel}-mixed", title="Archived child",
                       archived=True, pre_archive_status="done", created_by="owner") for channel in ("lite", "legacy")),
            ])

        async with Client(build_lite_mcp_host(authorize, lambda actor: uows(actor=actor))) as client:
            async def tool(name, *, error=None, **arguments):
                reply = await client.call_tool_mcp(name, {"board_id": "work", **arguments})
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            async def lifecycle(identity, kind):
                return await tool("pulse_read", target_type=kind, target_id=identity, profile="lifecycle")

            root = {"id": "spec", "type": "spec"}
            first = await lifecycle("spec", "spec")
            assert first["revision"] == (await tool("pulse_next", target_type="spec", target_id="spec"))["transition_revision"]
            archive = {
                "entity_ref": root, "action": "retire", "request_id": "archive",
                "reason": "This scope was replaced.", "expected_revision": first["revision"],
            }
            current_actor = reader
            await tool("pulse_retire", **archive, error="POLICY_BLOCKED")
            current_actor = owner
            await tool("pulse_retire", **{**archive, "entity_ref": {"type": "spec", "id": "foreign"}}, error="NOT_FOUND")
            corrupt = await tool(
                "pulse_retire", entity_ref={"type": "spec", "id": "bad-tree"}, action="archive", request_id="bad-tree",
                expected_revision=(await lifecycle("bad-tree", "spec"))["revision"], error="STORE_INCOMPATIBLE",
            )
            assert corrupt["reason"] == "archive_tree_scope_conflict"
            assert not (await lifecycle("bad-tree", "spec"))["result"]["archived"]
            archived, replay = await asyncio.gather(*(tool("pulse_retire", **archive) for _ in range(2)))
            assert archived == replay
            assert archived["lifecycle_result"] == "archived" and archived["status"] == "draft" and archived["archived"]
            assert {(ref["type"], ref["id"]) for ref in archived["impacts"]} == {
                ("spec", "spec"), ("card", "tree-task"), ("card", "tree-test"),
            }
            assert (await lifecycle("tree-test", "card"))["result"]["archived"]
            assert archived["revision"] == (await lifecycle("spec", "spec"))["revision"]
            current_actor = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["board.read"],
            )
            await tool("pulse_retire", **archive, error="POLICY_BLOCKED")
            current_actor = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=["board.read", "spec.entity.read"],
            )
            assert archived == await tool("pulse_retire", **archive)
            current_actor = owner
            stale = await tool("pulse_retire", entity_ref=root, action="restore", request_id="stale",
                               expected_revision=first["revision"], error="CONFLICT")
            assert stale["reason"] == "transition_revision_changed"
            clash = await tool("pulse_retire", **{**archive, "reason": "Different intent."}, error="CONFLICT")
            assert clash["reason"] == "request_id_reused"
            blocked_card = await tool(
                "pulse_retire", entity_ref={"type": "test", "id": "tree-test"}, action="restore", request_id="child",
                expected_revision=(await lifecycle("tree-test", "test"))["revision"], error="UNSUPPORTED_ACTION",
            )
            assert blocked_card["reason"] == "archive_requires_parent"

            # A change through the original REST command invalidates the MCP token.
            principal = Principal(
                subject="owner", realm_id="local", actor_kind="human",
                claims={"permissions": ["board.read", "spec.entity.restore"]},
            )
            rest_actor = ActorContext("owner", "rest", actor_kind="human", board_id="work", realm_id="local")
            async with uows(actor=rest_actor) as uow:
                original = await boards.restore_tree("work", "spec", "spec", principal=principal, uow=uow)
            assert original["restored_count"]["cards"] == 2
            await tool("pulse_retire", entity_ref=root, action="archive", request_id="stale-rest",
                       expected_revision=archived["revision"], error="CONFLICT")
            active_state = await lifecycle("spec", "spec")
            second = await tool("pulse_retire", entity_ref=root, action="archive", request_id="archive-again",
                                expected_revision=active_state["revision"])
            restored = await tool("pulse_retire", entity_ref=root, action="restore", request_id="restore",
                                  expected_revision=second["revision"], reason="Resume this scope.")
            assert restored["lifecycle_result"] == "restored" and not restored["archived"]
            assert restored["impacts"] == second["impacts"]

            agent = SimpleNamespace(agent_id="owner", agent_name="Owner", realm_id="local", permissions=list(_BOARD_OPERATIONS))
            with monkeypatch.context() as native:
                native.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=agent))
                native.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
                for action, expected_counts in (
                    ("restore", {"ideations": 0, "refinements": 0, "specs": 0, "cards": 1}),
                    ("archive", {"ideations": 0, "refinements": 0, "specs": 1, "cards": 1}),
                    ("restore", {"ideations": 0, "refinements": 0, "specs": 1, "cards": 1}),
                    ("restore", {"ideations": 0, "refinements": 0, "specs": 0, "cards": 0}),
                ):
                    old = getattr(native_mcp, f"okto_pulse_{action}_tree")
                    payload = json.loads(await old.fn(board_id="work", entity_type="spec", entity_id="legacy-mixed"))
                    assert payload == {"success": True, f"{action}d_count": expected_counts}
                    fresh = await lifecycle("lite-mixed", "spec")
                    result = await tool(
                        "pulse_retire", entity_ref=fresh["result"]["entity_ref"], action=action,
                        request_id=f"mixed-{action}-{fresh['revision']}", expected_revision=fresh["revision"],
                    )
                    assert result["archived"] is (action == "archive")
                    assert {family: sum(ref["type"] + "s" == family for ref in result["impacts"])
                            for family in expected_counts} == expected_counts
                for action in ("archive", "restore", "restore"):
                    old = getattr(native_mcp, f"okto_pulse_{action}_story")
                    payload = json.loads(await old.fn(board_id="work", story_id="story"))
                    assert payload.get("success"), payload
                    assert payload["story"]["archived"] is (action == "archive")

            story = {"id": "story", "type": "story"}
            story_revision = (await lifecycle("story", "story"))["revision"]
            first_archive = {"entity_ref": story, "action": "archive", "request_id": "story-archive",
                             "expected_revision": story_revision, "reason": "File the intake."}
            competing_archive = {**first_archive, "request_id": "competing-archive", "reason": "Close the old intake."}
            actions = (first_archive, competing_archive)
            outcomes = await asyncio.gather(*(
                client.call_tool_mcp("pulse_retire", {"board_id": "work", **action}) for action in actions
            ))
            assert sum(not outcome.isError for outcome in outcomes) == 1
            winner = next(index for index, outcome in enumerate(outcomes) if not outcome.isError)
            story_archive = outcomes[winner].structuredContent
            rejected = outcomes[1 - winner].structuredContent["error"]
            assert (rejected["code"], rejected["details"], rejected["retryable"]) == (
                "CONFLICT", {"reason": "transition_revision_changed"}, True,
            )
            assert story_archive == await tool("pulse_retire", **actions[winner])
            losing_archive_id = actions[1 - winner]["request_id"]
            assert story_archive["impacts"] == [story]
            assert (await lifecycle("story", "story"))["result"]["archived"]
            story_restore = await tool("pulse_retire", entity_ref=story, action="restore", request_id="story-restore",
                                       expected_revision=story_archive["revision"])
            assert not story_restore["archived"] and story_restore["revision"] != story_revision
            active_story = await tool("pulse_retire", entity_ref=story, action="restore", request_id="story-active",
                                      expected_revision=story_restore["revision"])
            assert active_story["lifecycle_result"] == "restored" and active_story["impacts"] == []

            task = {"id": "task", "type": "task"}
            cancelling = {
                "entity_ref": task, "action": "retire", "request_id": "task-retire",
                "expected_revision": (await lifecycle("task", "task"))["revision"],
            }
            await tool("pulse_retire", **cancelling, error="VALIDATION_ERROR")
            cancelled = await tool("pulse_retire", **cancelling, reason="Scope withdrawn.")
            assert cancelled["lifecycle_result"] == "cancelled" and not cancelled["archived"]
            reopened = await tool("pulse_retire", entity_ref=task, action="restore", request_id="task-reopen",
                                  expected_revision=cancelled["revision"], reason="Resume the task.")
            assert reopened["status"] == "not_started" and reopened["impacts"] == [task]

            # Response validation is inside the native transaction boundary.
            original = lite_mcp_retire._archive

            async def invalid_projection(*args, **kwargs):
                changed, _ = await original(*args, **kwargs)
                return changed, [{"type": "spec", "id": None}]

            atomic = {
                "entity_ref": {"id": "atomic", "type": "spec"}, "action": "archive",
                "request_id": "atomic", "expected_revision": (await lifecycle("atomic", "spec"))["revision"],
            }
            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_retire, "_archive", invalid_projection)
                reply = await client.call_tool_mcp("pulse_retire", {"board_id": "work", **atomic})
                assert reply.isError
            assert not (await lifecycle("atomic", "spec"))["result"]["archived"]
            assert (await tool("pulse_retire", **atomic))["archived"]
            async with factory() as session:
                assert not (await session.get(Spec, "foreign")).archived
                assert not (await session.get(Card, "foreign-child")).archived
                assert (await session.get(Card, "tree-task")).spec_id == "spec"
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_retire", losing_archive_id,
                )) is None
                logs = (await session.scalars(select(ActivityLog).where(
                    ActivityLog.action.in_(("tree_archived", "tree_restored", "story_archived", "work_restored")),
                ))).all()
                assert {log.details["reason"] for log in logs if "reason" in log.details} == {
                    "This scope was replaced.", "Resume this scope.", actions[winner]["reason"], "Resume the task.",
                }
    finally:
        await runtime.engine.dispose()
