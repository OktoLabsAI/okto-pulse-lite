from contextlib import asynccontextmanager

from fastmcp import Client
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.enums import CardStatus, CardType, SpecStatus
from core.domain.realm import RealmScope
from core.ports.amendment_revision import register_amendment_revision_store
from core.ports.relational_application import register_relational_application_adapter
from core.ports.relational_services import register_traceability_adapter
from pulse_lite.adapters import sqlalchemy_traceability_read_model
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_amendment_revision import CommunitySqlAlchemyAmendmentRevisionStore
from pulse_lite.adapters.sqlalchemy_models import Board, Card, LiteCorrectiveLinkRow, LiteMutationReceiptRow, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound import lite_mcp_relation

from test_lite_mcp_spec_children import _draft_spec
from test_lite_progress_storage import install_scenario_authority
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_corrective_bug_handles_explicit_pending_work_without_reopening_origin(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "lite-corrects.db")
    await install_scenario_authority(engine)
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_amendment_revision_store(CommunitySqlAlchemyAmendmentRevisionStore())
    register_traceability_adapter(sqlalchemy_traceability_read_model)
    permissions = [
        "board.read", "card.entity.read", "spec.entity.read", "card.entity.manage_dependencies",
        "card.conclusion.write", "spec.tests.execute",
        "ideation.entity.read", "refinement.entity.read", "story.entity.read", "amendment.revision.read",
    ]
    actor = ActorContext("operator", "mcp", actor_kind="agent", board_id="board", realm_id="local",
                         permissions=permissions)
    authored_criteria = [
        {"id": "origin", "text": "Retain the original behavior", "linked_task_ids": ["task"]},
        {"id": "pending", "text": "Handle the missed case", "linked_task_ids": ["task"]},
        {"id": "fix", "text": "Implement the correction", "linked_task_ids": ["fix"]},
        {"id": "alternate", "text": "Alternative correction", "linked_task_ids": ["alternate"]},
    ]

    async def authorize(board_id):
        return actor if board_id == actor.board_id else None

    @asynccontextmanager
    async def open_uow(resolved):
        async with factory() as session, CommunityUnitOfWork(session, actor=resolved) as uow:
            yield uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add(Board(id="board", name="Work", owner_id="operator", realm_id="local"))
            await session.flush()
            spec = _draft_spec(actor, "spec", acceptance_criteria=authored_criteria, test_scenarios=[{
                "id": "regression", "title": "Regression", "given": "A previous version",
                "when": "It hits the missed case", "then": "It handles the case",
                "linked_criteria": ["pending"], "linked_task_ids": ["task"],
            }])
            spec.status = SpecStatus.IN_PROGRESS
            session.add(spec)
            await session.flush()
            session.add(Card(id="task", board_id="board", spec_id="spec", title="Original",
                             created_by="operator", status=CardStatus.DONE))
            session.add(Card(id="other", board_id="board", spec_id="spec", title="Different original",
                             created_by="operator", status=CardStatus.IN_PROGRESS))
            await session.flush()
            for id in ("fix", "alternate"):
                session.add(Card(id=id, board_id="board", spec_id="spec", title=id,
                                 created_by="operator", card_type=CardType.BUG, origin_task_id="task"))

        async with Client(build_lite_mcp_host(authorize, open_uow)) as client:
            async def guide(target_type, target_id):
                result = await client.call_tool_mcp("pulse_next", {
                    "board_id": "board", "target_type": target_type, "target_id": target_id,
                })
                assert not result.isError, result.content
                return result.structuredContent

            async def link(request_id, expected_revision, **arguments):
                return await client.call_tool_mcp("pulse_relation_save", {
                    "board_id": "board", "source": {"type": "bug", "id": "fix"},
                    "target": {"type": "task", "id": "task"}, "relation_type": "corrects", "operation": "add",
                    "request_id": request_id, "expected_revision": expected_revision, **arguments,
                })

            async def bug_path():
                results = await client.call_tool_mcp("pulse_read", {
                    "board_id": "board", "target_type": "lineage", "target_id": "card:task",
                })
                assert not results.isError, results.content
                return next(item["path"] for item in results.structuredContent["result"]["items"]
                            if item["subject_ref"] == "card:fix")

            before = await guide("task", "task")
            assert before["lifecycle"] == "done" and "related_bug" not in before
            assert before["metrics"]["implementation"]["total"] == 2
            assert (await bug_path())[0]["relation"] == "originates_bug"
            wrong_origin = await link("wrong", 1, target={"type": "task", "id": "other"})
            assert wrong_origin.structuredContent["error"]["details"]["reason"] == "corrective_origin_mismatch"
            actor.permissions = [p for p in permissions if p != "card.entity.manage_dependencies"]
            denied = await link("denied", 1)
            assert denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            actor.permissions = permissions

            save_correction = lite_mcp_relation.save_correction

            async def malformed_response(*args):
                response = await save_correction(*args)
                return {**response, "relation": {}}

            with monkeypatch.context() as context:
                context.setattr(lite_mcp_relation, "save_correction", malformed_response)
                assert (await link("rolled-back", 1)).isError
            async with factory() as session:
                assert await session.scalar(select(LiteCorrectiveLinkRow)) is None
                assert await session.scalar(select(LiteMutationReceiptRow)) is None
                assert (await session.get(Card, "fix")).policy_version == 1
                assert (await session.get(Card, "task")).policy_version == 1

            born = await link("identify", 1)
            assert not born.isError, born.content
            assert (await guide("task", "task"))["related_bug"] == {"type": "bug", "id": "fix"}
            assert await bug_path() == [{
                "source_ref": "card:fix", "target_ref": "card:task", "relation": "corrects",
                "provenance_ref": f"corrective_link:{born.structuredContent['relation']['id']}", "direction": "incoming",
            }]
            removed = await link("remove", 2, operation="remove", reason="Define the corrective scope")
            assert not removed.isError, removed.content
            assert removed.structuredContent["relation"]["id"] == born.structuredContent["relation"]["id"]
            assert removed.structuredContent == (
                await link("remove", 2, operation="remove", reason="Define the corrective scope")
            ).structuredContent
            assert "related_bug" not in (await guide("task", "task"))
            assert (await bug_path())[0]["relation"] == "originates_bug"

            adoption = {"criterion_ids": ["pending"], "scenario_ids": ["regression"]}
            adopted = await link("assign", 3, **adoption)
            assert not adopted.isError, adopted.content
            assert adopted.structuredContent == (await link("assign", 3, **adoption)).structuredContent
            assert adopted.structuredContent["relation"]["criterion_ids"] == ["pending"]
            conflict = await link("claim-again", 1, source={"type": "bug", "id": "alternate"}, **adoption)
            assert conflict.structuredContent["error"]["details"]["reason"] == "criterion_already_adopted"
            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Card, "fix")).status = CardStatus.CANCELLED
                await uow.commit()
            assert "related_bug" not in await guide("task", "task")
            conflicting_claim = await link("claim-cancelled", 1, source={"type": "bug", "id": "alternate"}, **adoption)
            assert conflicting_claim.structuredContent["error"]["details"]["reason"] == "criterion_already_adopted"
            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Card, "fix")).status = CardStatus.NOT_STARTED
                await uow.commit()
            bug = await guide("bug", "fix")
            assert bug["lifecycle"] == "not_started"
            assert bug["metrics"]["implementation"]["total"] == 2
            assert bug["metrics"]["validation"]["total"] == 1
            original = await guide("task", "task")
            assert original["lifecycle"] == "done"
            assert original["metrics"]["implementation"]["total"] == 1
            assert original["metrics"]["validation"]["total"] == 1

            report = await client.call_tool_mcp("pulse_report_progress", {
                "board_id": "board", "card_id": "fix", "request_id": "progress", "expected_revision": bug["revision"],
                "expected_spec_revision": bug["spec_revision"],
                "criterion_results": [{"criterion_id": "pending", "status": "done"},
                                      {"criterion_id": "fix", "status": "done"}],
                "scenario_results": [{"scenario_id": "regression", "status": "passed", "validated_revision": 1}],
            })
            assert not report.isError, report.content
            assert report.structuredContent["next"]["metrics"]["implementation"]["percent"] == 100
            original = await guide("task", "task")
            assert original["lifecycle"] == "done"
            assert original["metrics"]["implementation"]["completed"] == 0
            assert original["metrics"]["validation"]["percent"] == 100
            spec = await guide("spec", "spec")
            assert spec["metrics"]["implementation"] == {"completed": 2, "total": 4, "percent": 50}
            assert spec["metrics"]["validation"] == {"completed": 1, "total": 1, "percent": 100}
            refused = await link("remove-completed", report.structuredContent["card_revision"],
                                 operation="remove", reason="Retain the completed work")
            assert refused.structuredContent["error"]["details"]["reason"] == "corrective_item_completed"

            alternate = {"source": {"type": "bug", "id": "alternate"}, "scenario_ids": ["regression"]}
            current = await link("refuse-current-regression", 1, **alternate)
            assert current.structuredContent["error"]["details"]["reason"] == "corrective_item_completed"
            for then in ("Another behavior is required", "It handles the case"):
                async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                    await uow.begin_write()
                    spec_row = await session.get(Spec, "spec")
                    spec_row.test_scenarios = [{**spec_row.test_scenarios[0], "then": then}]
                    await uow.commit()
            stale = await link("assign-stale-regression", 1, **alternate)
            assert not stale.isError, stale.content
            assert (await guide("bug", "alternate"))["metrics"]["validation"]["completed"] == 0

            async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
                await uow.begin_write()
                (await session.get(Card, "task")).archived = True
                await uow.commit()
            archived_replay = await link("assign-stale-regression", 1, **alternate)
            assert not archived_replay.isError, archived_replay.content
            assert archived_replay.structuredContent == stale.structuredContent
            fresh = await link("after-archive", 1, **alternate)
            assert fresh.isError and fresh.structuredContent["error"]["code"] == "NOT_FOUND"
            reused = await link("assign-stale-regression", 2, **alternate)
            assert reused.isError and reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"

        async with factory() as session:
            assert (await session.get(Card, "task")).status == CardStatus.DONE
            assert (await session.get(Card, "fix")).origin_task_id == "task"
            assert (await session.get(Card, "fix")).status == CardStatus.NOT_STARTED
            assert (await session.get(Spec, "spec")).acceptance_criteria == authored_criteria
            links = (await session.scalars(select(LiteCorrectiveLinkRow))).all()
            assert len(links) == 3
            old = next(row for row in links if row.removed_at)
            assert old.removal_reason == "Define the corrective scope" and old.removed_by == "operator"
    finally:
        await engine.dispose()
