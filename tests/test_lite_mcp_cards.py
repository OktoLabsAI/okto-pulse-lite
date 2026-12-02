import asyncio

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardType, SpecStatus
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, KnowledgeSnapshotRecord, LiteMutationReceiptRow, Spec, SpecKnowledgeBase,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import cards
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_cards
from test_lite_mcp_spec_children import _draft_spec


@pytest.mark.asyncio
async def test_card_save_uses_native_cards_dependencies_and_revisions(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'cards.db'}")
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
                          permissions=["board.read", "spec.entity.read", "card.entity.read"])
    current_actor = owner

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    async def rest_uow():
        actor = ActorContext("owner", "rest", actor_kind="user", realm_id="local")
        async with uows(actor=actor) as uow:
            yield uow

    app = FastAPI()
    app.include_router(cards.router, prefix="/cards")
    app.dependency_overrides[cards.require_user] = lambda: "owner"
    app.dependency_overrides[cards.get_unit_of_work] = rest_uow
    scenario = {"id": "scenario", "title": "Preserve status", "given": "Current data",
                "when": "It changes", "then": "Status is preserved"}
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="owner", realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "skip_task_requirement_link_gate_global": True,
                    "max_scenarios_per_card": 1,
                }),
                Board(id="foreign", name="Foreign", owner_id="elsewhere", realm_id="local"),
            ])
            await session.flush()
            working = _draft_spec(
                owner, "spec", test_scenarios=[scenario, {**scenario, "id": "additional", "title": "Read saved status"}],
                functional_requirements=[{"id": "fr_status", "text": "Persist status", "status": "active"}],
                business_rules=[{
                    "id": "rule_status", "title": "Restore status", "rule": "Restore the last status",
                    "when": "The record is reopened", "then": "The last status is visible",
                }],
            )
            working.status = SpecStatus.IN_PROGRESS
            session.add_all([working, _draft_spec(owner, "other")])
            await session.flush()
            session.add_all([
                Card(id="foreign-card", board_id="foreign", title="Foreign", created_by="elsewhere"),
                SpecKnowledgeBase(id="example", spec_id="spec", title="Rules", content="Keep the status.", created_by="owner"),
            ])

        async with (Client(build_lite_mcp_host(authorize, lambda actor: uows(actor=actor))) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def save(request_id, patch, *, kind="task", spec_id="spec", error=None, **arguments):
                reply = await mcp.call_tool_mcp("pulse_card_save", {
                    "board_id": "work", "spec_id": spec_id, "card_type": kind,
                    "request_id": request_id, "patch": patch, **arguments,
                })
                if error:
                    assert reply.isError, reply.content
                    assert reply.structuredContent["error"]["code"] == error, reply.structuredContent
                    return reply.structuredContent["error"]["details"]
                assert not reply.isError, reply.content
                return reply.structuredContent

            async def guide(identity, kind="task"):
                reply = await mcp.call_tool_mcp("pulse_next", {
                    "board_id": "work", "target_type": kind, "target_id": identity,
                })
                assert not reply.isError, reply.content
                return reply.structuredContent

            task_patch = {
                "title": "Build it", "description": "Persist the record", "details": "Write locally\nVerify after reload",
                "status": "not_started", "priority": "high", "assignee_id": "owner", "labels": ["persistence"],
                "test_scenario_ids": ["scenario"], "functional_requirement_ids": ["fr_status"],
                "business_rule_ids": ["rule_status"],
            }
            first, second = await asyncio.gather(*(save("task", task_patch) for _ in range(2)))
            assert first == second
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=["board.read", "spec.entity.read"])
            await save("task", task_patch, error="POLICY_BLOCKED")
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=reader.permissions)
            await save("task", task_patch, error="POLICY_BLOCKED")
            current_actor = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=[*reader.permissions, "card.entity.context_read", "card.tests.read", "spec.tests.read",
                             "card.validation.read", "guidelines.assessments.read", "spec.rules.read"],
            )
            assert await save("task", task_patch) == first
            current_actor = owner
            task = first["card"]["id"]
            assert (await save("task", {"title": "Different"}, error="CONFLICT"))["reason"] == "request_id_reused"
            assert first["card"]["status"] == "not_started"
            task_progress = await guide(task)
            assert first["revision"] == task_progress["revision"]
            stored = await rest.get(f"/cards/{task}")
            assert stored.is_success, stored.text
            for field in ("title", "description", "details", "status", "priority", "assignee_id", "labels", "test_scenario_ids"):
                assert stored.json()[field] == first["card"][field] == task_patch[field]
            assert first["card"]["card_type"] == "normal"
            links = first["card"]["spec_links"]
            assert links["functional_requirement_ids"] == ["fr_status"]
            assert links["business_rule_ids"] == ["rule_status"]
            assert links["test_scenario_ids"] == ["scenario"]
            assert links["card_revision"] == task_progress["revision"]
            assert links["spec_id"] == task_progress["spec_id"] == "spec"
            assert links["spec_revision"] == task_progress["spec_revision"]
            assert links["spec_edition"] == task_progress["spec_edition"]

            for profile in ("detail", "context"):
                reply = await mcp.call_tool_mcp("pulse_read", {
                    "board_id": "work", "target_type": "card", "target_id": task, "profile": profile,
                })
                assert not reply.isError, reply.content
                assert reply.structuredContent["result"]["spec_links"] == links

            requirements = await mcp.call_tool_mcp("pulse_list", {
                "board_id": "work", "entity_type": "requirement", "projection": "full",
                "filter": {"parent_id": "spec", "kind": "functional"},
            })
            assert not requirements.isError, requirements.content
            assert requirements.structuredContent["items"][0]["detail"]["linked_task_ids"] == [task]

            current_actor = reader
            public_card = await mcp.call_tool_mcp("pulse_read", {
                "board_id": "work", "target_type": "card", "target_id": task, "profile": "detail",
            })
            assert not public_card.isError, public_card.content
            public_links = public_card.structuredContent["result"]["spec_links"]
            assert public_links["functional_requirement_ids"] == ["fr_status"]
            assert "business_rule_ids" not in public_links and "test_scenario_ids" not in public_links
            current_actor = owner

            async with factory() as session:
                spec = await session.get(Spec, "spec")
                assert spec.functional_requirements[0]["linked_task_ids"] == [task]
                assert spec.business_rules[0]["linked_task_ids"] == [task]
                assert spec.test_scenarios[0]["linked_task_ids"] == [task]
            await save("foreign", {"title": "No leak", "depends_on": ["foreign-card"]}, error="NOT_FOUND")
            await save("bad-test", {"title": "Missing scenario"}, kind="test", error="VALIDATION_ERROR")
            retired = await save("new-test", {"title": "Verify it", "test_scenario_ids": ["scenario"]},
                                 kind="test", error="VALIDATION_ERROR")
            assert retired["reason"] == "test_card_creation_retired"
            test = "legacy-test"
            async with factory.begin() as session:
                session.add(Card(id=test, board_id="work", spec_id="spec", title="Verify it", created_by="owner",
                                 card_type=CardType.TEST, test_scenario_ids=["scenario"]))
            tested = await save("link-historical-test", {"depends_on": [task]}, kind="test", card_id=test,
                                expected_revision=(await guide(test, "test"))["revision"])
            assert tested["card"]["test_scenario_ids"] == ["scenario"]
            assert tested["blockers"] == [item for item in (await guide(test, "test"))["pending"] if item["blocking"]]
            before_limit_edit = (await rest.get(f"/cards/{test}")).json()
            over_limit = {"test_scenario_ids": ["scenario", "additional"]}
            await save(
                "above-board-limit", {"title": "Over-limit Test", **over_limit}, kind="test", error="VALIDATION_ERROR",
            )
            rejected_edit = await save(
                "edit-above-board-limit", over_limit, kind="test", card_id=test,
                expected_revision=tested["revision"], error="POLICY_BLOCKED",
            )
            assert rejected_edit == {
                "reason": "max_scenarios_per_card_exceeded",
                "facts": {"provided_count": 2, "max_scenarios_per_card": 1},
                "remediation": "Create separate test cards and keep each one within the board limit.",
            }
            assert (await rest.get(f"/cards/{test}")).json() == before_limit_edit
            async with factory() as session:
                stored = await session.get(Spec, "spec")
                assert not stored.test_scenarios[1].get("linked_task_ids")
                assert await session.scalar(select(Card.id).where(Card.title == "Over-limit Test")) is None
                for request_id in ("above-board-limit", "edit-above-board-limit"):
                    assert await session.get(LiteMutationReceiptRow, (
                        "work", "agent", "owner", "pulse_card_save", request_id,
                    )) is None
            bug = await save("bug", {
                "title": "Fix it", "origin_task_id": task, "severity": "major",
                "expected_behavior": "Status persists", "observed_behavior": "Status reset",
                "steps_to_reproduce": "Open the saved record", "action_plan": "Read the stored status",
            }, kind="bug")
            assert {key: bug["card"][key] for key in (
                "origin_task_id", "severity", "expected_behavior", "observed_behavior", "steps_to_reproduce", "action_plan",
            )} == {
                "origin_task_id": task, "severity": "major",
                "expected_behavior": "Status persists", "observed_behavior": "Status reset",
                "steps_to_reproduce": "Open the saved record", "action_plan": "Read the stored status",
            }
            bug_patch = {
                "title": "Fix saved status", "description": "Retain it between sessions", "details": "Update the reader",
                "priority": "critical", "assignee_id": "owner", "labels": ["repair"],
                "test_scenario_ids": ["scenario"], "severity": "minor", "expected_behavior": "Status stays saved",
                "observed_behavior": "Status was cleared", "steps_to_reproduce": "Reopen the saved record",
                "action_plan": "Restore the persisted value", "linked_test_task_ids": [test],
            }
            edited_bug = await save(
                "bug-edit", bug_patch, kind="bug", card_id=bug["card"]["id"], expected_revision=bug["revision"],
            )
            stored_bug = await rest.get(f"/cards/{bug['card']['id']}")
            assert stored_bug.is_success, stored_bug.text
            for field, value in bug_patch.items():
                assert stored_bug.json()[field] == edited_bug["card"][field] == value
            assert "knowledge_propagation" not in edited_bug

            await save("wrong-spec", {"title": "Bad binding"}, spec_id="other", card_id=task,
                       expected_revision=first["revision"], error="NOT_FOUND")
            current_actor = reader
            await save("reader-edit", {"title": "No permission"}, card_id=task,
                       expected_revision=first["revision"], error="POLICY_BLOCKED")
            current_actor = owner

            before_cycle = (await guide(task))["revision"]
            assert (await save("cycle", {"title": "Rollback", "depends_on": [test]}, card_id=task,
                               expected_revision=before_cycle, error="POLICY_BLOCKED"))["reason"] == "dependency_cycle_detected"
            persisted = await rest.get(f"/cards/{task}")
            assert persisted.status_code == 200, persisted.text
            assert persisted.json()["title"] == "Build it"
            assert (await guide(task))["revision"] == before_cycle

            dependencies = await rest.get(f"/cards/{test}/dependencies")
            assert dependencies.status_code == 200, dependencies.text
            assert [card["id"] for card in dependencies.json()] == [task]
            removed = await rest.delete(f"/cards/{test}/dependencies/{task}")
            assert removed.is_success, removed.text
            assert (await save("stale", {"title": "Stale edit"}, kind="test", card_id=test,
                               expected_revision=tested["revision"], error="CONFLICT"))["reason"] == "card_revision_changed"

            added_back = await save("restore", {"depends_on": [task]}, kind="test", card_id=test,
                                    expected_revision=(await guide(test, "test"))["revision"])
            edits = [
                {"board_id": "work", "spec_id": "spec", "card_type": "test", "card_id": test,
                 "expected_revision": added_back["revision"], "request_id": request_id,
                 "patch": {"title": title}}
                for request_id, title in (("test-edit", "Edited test"), ("other-test-edit", "Updated test"))
            ]
            results = await asyncio.gather(*(mcp.call_tool_mcp("pulse_card_save", edit) for edit in edits))
            winner, = (i for i, result in enumerate(results) if not result.isError)
            edited = results[winner].structuredContent
            conflict = results[1 - winner].structuredContent["error"]
            assert conflict["code"] == "CONFLICT" and conflict["retryable"]
            assert conflict["details"]["reason"] == "card_revision_changed"
            async with factory() as session:
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_card_save", edits[1 - winner]["request_id"],
                )) is None
            again = await mcp.call_tool_mcp("pulse_card_save", edits[winner])
            assert not again.isError and again.structuredContent == edited
            assert edited["card"]["title"] == edits[winner]["patch"]["title"]
            persisted = await rest.get(f"/cards/{test}")
            assert persisted.json()["title"] == edited["card"]["title"]
            assert [card["id"] for card in (await rest.get(f"/cards/{test}/dependencies")).json()] == [task]
            cleared = await save("clear", {"depends_on": []}, kind="test", card_id=test,
                                 expected_revision=edited["revision"])
            assert cleared["revision"] > edited["revision"]
            assert (await rest.get(f"/cards/{test}/dependencies")).json() == []
            historical = await mcp.call_tool_mcp("pulse_card_save", edits[winner])
            assert not historical.isError and historical.structuredContent == edited

            edge = {
                "board_id": "work", "source": {"type": "task", "id": task}, "target": {"type": "test", "id": test},
                "relation_type": "precedes", "operation": "add", "request_id": "edge", "expected_revision": cleared["revision"],
            }
            added = await mcp.call_tool_mcp("pulse_relation_save", edge)
            assert not added.isError, added.content
            assert added.structuredContent["relation"] == {
                "type": "precedes", "operation": "add", "source": edge["source"], "target": edge["target"],
                "id": added.structuredContent["relation"]["id"],
            }
            assert added.structuredContent["relation"]["id"]
            assert added.structuredContent["graph_impacts"] == [edge["source"], edge["target"]]
            assert (await mcp.call_tool_mcp("pulse_relation_save", edge)).structuredContent == added.structuredContent
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=["board.read", "spec.entity.read"])
            denied_edge = await mcp.call_tool_mcp("pulse_relation_save", edge)
            assert denied_edge.isError and denied_edge.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=reader.permissions)
            read_replay = await mcp.call_tool_mcp("pulse_relation_save", edge)
            assert not read_replay.isError and read_replay.structuredContent == added.structuredContent
            current_actor = owner
            spec_edge = {
                "board_id": "work", "source": {"type": "spec", "id": "spec"},
                "target": {"type": "spec", "id": "other"}, "relation_type": "precedes",
                "operation": "add", "request_id": "edge", "expected_revision": 1, "expected_edition": 1,
            }
            reused = await mcp.call_tool_mcp("pulse_relation_save", spec_edge)
            assert reused.isError, reused.structuredContent
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            reused_correction = await mcp.call_tool_mcp("pulse_relation_save", {
                **edge, "source": {"type": "bug", "id": edited_bug["card"]["id"]},
                "target": {"type": "task", "id": task}, "relation_type": "corrects",
                "expected_revision": edited_bug["revision"],
            })
            assert reused_correction.isError, reused_correction.structuredContent
            assert reused_correction.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            spec_edge["request_id"] = "spec-edge"
            spec_added = await mcp.call_tool_mcp("pulse_relation_save", spec_edge)
            assert not spec_added.isError, spec_added.content
            for stale_input, reason in (
                ({**edge, "operation": "remove"}, "card_revision_changed"),
                ({**spec_edge, "operation": "remove", "reason": "Try the old revision"},
                 "spec_dependency_version_conflict"),
            ):
                stale = await mcp.call_tool_mcp("pulse_relation_save", {
                    **stale_input, "request_id": f"stale-{reason}",
                })
                assert stale.isError, stale.structuredContent
                error = stale.structuredContent["error"]
                assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                    "CONFLICT", reason, True,
                )
            reused = await mcp.call_tool_mcp("pulse_relation_save", {
                **edge, "request_id": spec_edge["request_id"],
                "operation": "remove", "expected_revision": added.structuredContent["revision"],
            })
            assert reused.isError, reused.structuredContent
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            assert (await mcp.call_tool_mcp("pulse_relation_save", spec_edge)).structuredContent == spec_added.structuredContent

            # Reproduce receipts from a store that accepted the same public ID
            # through both branches before this shared check existed.
            legacy_remove = {
                **spec_edge, "request_id": edge["request_id"], "operation": "remove",
                "expected_revision": spec_added.structuredContent["revision"], "reason": "Remove the Spec dependency",
            }

            async def allow_legacy_receipts(*args, **kwargs):
                return None

            with monkeypatch.context() as legacy:
                legacy.setattr(CommunityLiteProgressStore, "guard_relation_request", allow_legacy_receipts)
                legacy_removed = await mcp.call_tool_mcp("pulse_relation_save", legacy_remove)
                assert not legacy_removed.isError, legacy_removed.content
            assert (await mcp.call_tool_mcp("pulse_relation_save", legacy_remove)).structuredContent == legacy_removed.structuredContent
            assert (await mcp.call_tool_mcp("pulse_relation_save", edge)).structuredContent == added.structuredContent
            graph = await mcp.call_tool_mcp("pulse_read", {
                "board_id": "work", "target_type": "lineage", "target_id": f"card:{test}", "profile": "dependencies",
            })
            assert not graph.isError, graph.content
            relation, = graph.structuredContent["result"]["edges"]
            assert (relation["source"], relation["target"], relation["relationship"]) == (f"task:{task}", f"test:{test}", "precedes")
            removal = {
                **edge, "operation": "remove", "request_id": "edge-remove",
                "expected_revision": added.structuredContent["revision"],
            }
            removals = (removal, {**removal, "request_id": "competing-edge-remove"})
            responses = await asyncio.gather(*(mcp.call_tool_mcp("pulse_relation_save", item) for item in removals))
            winner, = [index for index, response in enumerate(responses) if not response.isError]
            removed = responses[winner]
            error = responses[1 - winner].structuredContent["error"]
            assert (error["code"], error["details"]["reason"], error["retryable"]) == (
                "CONFLICT", "card_revision_changed", True,
            )
            removal = removals[winner]
            assert removed.structuredContent["revision"] > added.structuredContent["revision"]
            assert (await rest.get(f"/cards/{test}/dependencies")).json() == []
            assert (await mcp.call_tool_mcp("pulse_relation_save", removal)).structuredContent == removed.structuredContent
            missing = await mcp.call_tool_mcp("pulse_relation_save", {
                **removal, "request_id": "edge-missing", "expected_revision": removed.structuredContent["revision"],
            })
            assert missing.isError and missing.structuredContent["error"]["code"] == "NOT_FOUND"

            race = (
                {**edge, "request_id": "cross-race", "expected_revision": removed.structuredContent["revision"]},
                {**spec_edge, "request_id": "cross-race", "expected_revision": legacy_removed.structuredContent["revision"]},
            )
            attempts = await asyncio.gather(*(mcp.call_tool_mcp("pulse_relation_save", item) for item in race))
            winner, = [index for index, attempt in enumerate(attempts) if not attempt.isError]
            conflict = attempts[1 - winner].structuredContent["error"]
            assert conflict["code"] == "CONFLICT" and conflict["details"]["reason"] == "request_id_reused"
            replay = await mcp.call_tool_mcp("pulse_relation_save", race[winner])
            assert replay.structuredContent == attempts[winner].structuredContent
            dependencies = (await rest.get(f"/cards/{test}/dependencies")).json()
            assert [card["id"] for card in dependencies] == ([task] if winner == 0 else [])

            original = lite_mcp_cards.read_entity

            async def malformed(**kwargs):
                result = await original(**kwargs)
                result["result"].pop("id")
                return result

            with monkeypatch.context() as patch:
                patch.setattr(lite_mcp_cards, "read_entity", malformed)
                failure = await mcp.call_tool_mcp("pulse_card_save", {
                    "board_id": "work", "spec_id": "spec", "card_type": "task",
                    "request_id": "atomic", "patch": {"title": "Atomic", "depends_on": [task]},
                })
                assert failure.isError
                error = failure.structuredContent["error"]
                assert (error["code"], error["details"], error["retryable"]) == (
                    "VALIDATION_ERROR", {"reason": "response_contract_mismatch"}, False,
                )
            async with factory() as session:
                assert not await session.scalar(select(Card).where(Card.title == "Atomic"))
                assert await session.get(LiteMutationReceiptRow, ("work", "agent", "owner", "pulse_card_save", "atomic")) is None
                assert (await session.get(Spec, "spec")).status == SpecStatus.IN_PROGRESS
                assert not (await session.scalars(select(KnowledgeSnapshotRecord))).all()
            assert (await save("atomic", {"title": "Atomic", "depends_on": [task]}))["card"]["title"] == "Atomic"
            inherit_patch = {
                "title": "Use the rule",
                "knowledge_propagation": {
                    "selection_state": "explicit_ids", "mode": "snapshot",
                    "knowledge_ids": ["example"], "justification": "Read the rule while implementing.",
                },
            }
            inherited = await save("inherit", inherit_patch)
            propagation = inherited["knowledge_propagation"]
            assert propagation == {
                "contract_version": 2, "target_type": "card", "target_id": inherited["card"]["id"],
                "operation_id": propagation["operation_id"], "revision": 1, "replayed": False,
                "selection_state": "explicit_ids", "assignments": [{
                    "root_knowledge_id": "example", "source_knowledge_id": "example",
                    "mode": "snapshot", "state": "active", "stale": False,
                }],
            }
            assert propagation["operation_id"]
            assert await save("inherit", inherit_patch) == inherited
            assert first["knowledge_propagation"]["selection_state"] == "omitted"
            assert first["knowledge_propagation"]["assignments"] == []
            skipped = await save("skip-inheritance", {
                "title": "Work independently",
                "knowledge_propagation": {
                    "selection_state": "explicit_empty", "mode": "drop", "justification": "No applicable rules.",
                },
            })
            assert skipped["knowledge_propagation"]["selection_state"] == "explicit_empty"
            assert skipped["knowledge_propagation"]["assignments"] == []
            knowledge = await rest.get(f"/cards/{inherited['card']['id']}/knowledge")
            assert knowledge.is_success, knowledge.text
            assert [item["title"] for item in knowledge.json()["knowledge"]] == ["Rules"]
            async with factory() as session:
                snapshot = await session.scalar(select(KnowledgeSnapshotRecord).where(KnowledgeSnapshotRecord.root_id == "example"))
                assert snapshot and b"Keep the status." in snapshot.content_bytes
            # A receipt written before the response field was added still replays as stored.
            remember = CommunityLiteProgressStore.remember

            def remember_legacy(self, *, response, **key):
                remember(self, response={name: response[name] for name in ("card", "revision", "blockers")}, **key)

            legacy_patch = {"title": "Replay the earlier Card response"}
            with monkeypatch.context() as legacy:
                legacy.setattr(CommunityLiteProgressStore, "remember", remember_legacy)
                created_with_legacy_receipt = await save("legacy-receipt", legacy_patch)
            replayed = await save("legacy-receipt", legacy_patch)
            assert replayed == {name: created_with_legacy_receipt[name] for name in ("card", "revision", "blockers")}
    finally:
        await runtime.engine.dispose()
