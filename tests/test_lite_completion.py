from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.code_traceability import (
    DeliveryContext, DirectSpecDeliveryContextProvenance, build_direct_spec_source_context_manifest,
)
from core.domain.enums import CardStatus, CardType, SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import create_current_schema_objects, seed_current_schema_fences
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Board, Card, CardDeliveryEvidenceRecordRow, Spec
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api import cards as cards_api, specs as specs_api
from pulse_lite.config import CommunitySettings

from test_lite_mcp_spec_children import _draft_spec


async def _record_subject(session, *, board, kind, identity, change):
    key = f"completion-fixture:{identity}:{change}"
    await CommunitySqlAlchemySemanticGuidelineAssessment(session).record_semantic_subject_mutation(
        board_id=board, entity_type=kind, subject_id=identity, actor_id="owner", idempotency_key=key,
        request_digest=canonical_sha256({"fixture": key}), changed_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_lite_completion_uses_current_scope_for_rest_and_mcp(tmp_path):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'completion.db'}")
    factory = runtime.session_factory
    async with runtime.engine.begin() as connection:
        await connection.run_sync(create_current_schema_objects)
        await connection.run_sync(seed_current_schema_fences)
    runtime_settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=runtime_settings)
    configure_community_kg_registry(factory, settings=runtime_settings)
    register_relational_application_adapter(
        CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True),
    )
    permissions = [
        "board.read", "card.entity.read", "spec.entity.read", "card.entity.manage_dependencies",
        "card.conclusion.write", "spec.tests.execute",
        "card.move.in_progress_to_done", "spec.move.in_progress_to_done",
    ]
    agents = {
        board: ActorContext("owner", "mcp", actor_kind="agent", board_id=board, realm_id="local",
                            permissions=permissions)
        for board in ("work", "advisory")
    }
    settings = {
        "require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
        "skip_test_coverage_global": True, "skip_task_requirement_link_gate_global": True,
    }
    scenario = {"id": "scenario", "title": "Verify behavior", "given": "An item",
                "when": "It changes", "then": "It is saved", "linked_criteria": ["result"], "linked_task_ids": ["task"]}
    app = FastAPI()

    async def resolve_actor(board_id):
        return agents.get(board_id)

    @asynccontextmanager
    async def open_uow(actor):
        async with factory() as session, CommunityUnitOfWork(session, actor=actor) as uow:
            yield uow

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    for module, prefix in ((cards_api, "/cards"), (specs_api, "")):
        app.include_router(module.router, prefix=prefix)
        app.dependency_overrides[module.require_user] = lambda: "owner"
        app.dependency_overrides[module.get_unit_of_work] = rest_uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Blocking", owner_id="owner", realm_id="local",
                      settings={**settings, "delivery_evidence_gate": "blocking", "require_task_validation": True}),
                Board(id="advisory", name="Advisory", owner_id="owner", realm_id="local",
                      settings={**settings, "delivery_evidence_gate": "advisory", "require_task_validation": False}),
            ])
            await session.flush()
            for spec in (
                _draft_spec(agents["work"], "spec", acceptance_criteria=[
                    {"id": "result", "text": "Save the item", "linked_task_ids": ["task"]},
                    {"id": "repair", "text": "Handle regression", "linked_task_ids": ["bug"]},
                ], test_scenarios=[scenario]),
                _draft_spec(agents["work"], "orphan", acceptance_criteria=[
                    {"id": "orphan", "text": "An unassigned criterion"},
                ]),
                _draft_spec(agents["advisory"], "advisory-spec"),
            ):
                spec.status = SpecStatus.IN_PROGRESS
                context = DeliveryContext.GREENFIELD
                provenance = DirectSpecDeliveryContextProvenance(
                    value=context, source_spec_id=spec.id, source_spec_version=1,
                )
                spec.delivery_context = context.value
                spec.delivery_context_provenance = {
                    "value": context.value, "source_spec_id": spec.id, "source_spec_version": 1,
                }
                spec.source_context_manifest, spec.source_context_sha256 = build_direct_spec_source_context_manifest(
                    spec_id=spec.id, delivery_context=context, provenance=provenance, subject_version=1,
                )
                session.add(spec)
            await session.flush()
            session.add_all([
                Card(id="task", board_id="work", spec_id="spec", title="Implement", created_by="owner",
                     status=CardStatus.IN_PROGRESS),
                Card(id="test", board_id="work", spec_id="spec", title="Test", created_by="owner",
                     card_type=CardType.TEST, status=CardStatus.IN_PROGRESS, test_scenario_ids=["scenario"]),
                Card(id="unplanned", board_id="advisory", spec_id="advisory-spec", title="Advisory work",
                     created_by="owner", status=CardStatus.IN_PROGRESS),
            ])
            await session.flush()
            session.add(Card(id="bug", board_id="work", spec_id="spec", title="Corrective Bug", created_by="owner",
                             card_type=CardType.BUG, status=CardStatus.IN_PROGRESS, origin_task_id="task"))
            await session.flush()
            resources = CommunitySqlAlchemyResourceGateAdapter(session)
            for board, card_id in (("work", "task"), ("work", "test"), ("work", "bug"), ("advisory", "unplanned")):
                await _record_subject(session, board=board, kind=PolicyEntityType.CARD, identity=card_id, change="create")
                for resource in ("architecture", "mockup"):
                    await resources.save_not_applicable(board, "card", card_id, resource, "owner",
                                                        justification="Scope test fixture", source_channel="test")
            for spec_id in ("spec", "orphan"):
                await _record_subject(session, board="work", kind=PolicyEntityType.SPEC, identity=spec_id, change="create")

        async with (Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def tool(name, board="work", **arguments):
                result = await mcp.call_tool_mcp(name, {"board_id": board, **arguments})
                assert not result.isError, result.content
                return result.structuredContent

            async def guide(kind, identity, board="work"):
                return await tool("pulse_next", board, target_type=kind, target_id=identity)

            async def move(kind, identity, *, failure=None):
                result = await rest.post(f"/{kind}s/{identity}/move", json={"status": "done"})
                if failure is None:
                    assert result.status_code == 200, result.text
                    assert result.json()["status"] == "done"
                else:
                    assert result.status_code == 409, result.text
                    detail = result.json()["detail"]
                    assert isinstance(detail, dict) and detail.get("code") == "scope_progress_incomplete", result.text
                    assert failure in {item["kind"] for item in detail["details"]["pending"]}

            async def report(kind, identity, request_id, **results):
                next_work = await guide(kind, identity)
                return await tool("pulse_report_progress", card_id=identity, request_id=request_id,
                                  expected_revision=next_work["revision"], expected_spec_revision=next_work["spec_revision"],
                                  **results)

            await tool("pulse_relation_save", relation_type="corrects", operation="add", request_id="corrects",
                       source={"type": "bug", "id": "bug"}, target={"type": "task", "id": "task"},
                       expected_revision=1, scenario_ids=["scenario"])
            await move("card", "task", failure="criterion_pending")
            await move("card", "test", failure="scenario_not_run")
            await move("spec", "orphan", failure="criterion_unassigned")
            before = await guide("task", "task")
            assert any(g["id"] == "card.done.scope_progress" and g["result"] == "fail" for g in before["gates"])
            assert any(item["kind"] == "transition_blocked" and item["reason"].startswith("scope_progress_incomplete:")
                       for item in before["pending"])
            advisory = await guide("task", "unplanned", "advisory")
            assert any(item["kind"] == "card_without_criteria" and not item["blocking"] for item in advisory["pending"])
            await move("card", "unplanned")

            await report("task", "task", "implementation", criterion_results=[{"criterion_id": "result", "status": "done"}])
            await report("bug", "bug", "repair", criterion_results=[{"criterion_id": "repair", "status": "done"}],
                         scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 1}])
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                await uow.begin_write()
                spec = await session.get(Spec, "spec")
                spec.test_scenarios = [{**scenario, "then": "It is saved with the new property"}]
                spec.version += 1
                await session.flush()
                await _record_subject(session, board="work", kind=PolicyEntityType.SPEC, identity="spec", change="scenario-edit")
                await uow.commit()

            stale = await guide("test", "test")
            assert any(item["kind"] == "scenario_stale" and item["blocking"] for item in stale["pending"])
            await move("card", "test", failure="scenario_stale")
            await move("card", "task", failure="scenario_stale")
            await report("bug", "bug", "current-pass",
                         scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2}])
            await move("card", "task")
            await move("card", "test")
            await move("card", "bug")
            await move("spec", "spec")

        async with factory() as session:
            assert await session.scalar(select(CardDeliveryEvidenceRecordRow.id)) is None
            for identity in ("task", "test", "bug", "unplanned"):
                card = await session.get(Card, identity)
                assert card.status == CardStatus.DONE and not card.conclusions
            assert (await session.get(Spec, "orphan")).status == SpecStatus.IN_PROGRESS
    finally:
        await runtime.engine.dispose()
