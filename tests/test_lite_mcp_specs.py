import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, Ideation, KnowledgeSnapshotRecord, LiteMutationReceiptRow, Spec, SpecKnowledgeBase,
)
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.api import ideations, refinements, specs, validation_cycles
from pulse_lite.config import CommunitySettings


@pytest.mark.asyncio
async def test_spec_save_preserves_native_authoring_and_snapshot_fences(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'specs.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    uow_factory = CommunityUnitOfWorkFactory(factory)
    owner = ActorContext("owner", "mcp", actor_name="Owner", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=["*"])
    editor = ActorContext("editor", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                          permissions=["board.read", "spec.entity.read", "spec.entity.edit_fields"])
    current_actor = owner

    async def resolve_actor(board_id):
        return current_actor if board_id == "work" else None

    def open_uow(actor):
        return uow_factory(actor=actor)

    async def rest_uow():
        async with open_uow(ActorContext("owner", "rest", actor_kind="user", realm_id="local")) as uow:
            yield uow

    app = FastAPI()
    app.include_router(specs.router)
    app.include_router(ideations.router)
    app.include_router(refinements.router)
    app.include_router(validation_cycles.router)
    app.dependency_overrides[specs.require_user] = lambda: "owner"
    app.dependency_overrides[specs.get_unit_of_work] = rest_uow

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Delivery", owner_id="owner", realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
                }),
                Board(id="foreign", name="Other board", owner_id="elsewhere", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                Ideation(id="hidden", board_id="foreign", title="Hidden", created_by="elsewhere"),
                Card(id="foreign-card", board_id="foreign", title="Other work", created_by="elsewhere"),
            ])

        async with (Client(build_lite_mcp_host(resolve_actor, open_uow)) as mcp,
                    AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest):
            async def tool(name, **arguments):
                return await mcp.call_tool_mcp(name, {"board_id": "work", **arguments})

            async def success(name, **arguments):
                result = await tool(name, **arguments)
                assert not result.isError, result.content
                return result.structuredContent

            async def error(code, name, **arguments):
                result = await tool(name, **arguments)
                assert result.isError, result.content
                assert result.structuredContent["error"]["code"] == code, result.structuredContent
                return result.structuredContent["error"]["details"]

            async def mark_resources(kind, identity, resource_types):
                async with factory.begin() as session:
                    resources = CommunitySqlAlchemyResourceGateAdapter(session)
                    for resource in resource_types:
                        await resources.save_not_applicable(
                            "work", kind, identity, resource, "owner", justification="Text change", source_channel="test",
                        )

            async def transition(kind, identity, action, request):
                scope = {"type": kind, "id": identity}
                guide = await success("pulse_next", target_type=kind, target_id=identity)
                return await success("pulse_transition", entity_ref=scope, action=action, request_id=request,
                                     expected_revision=guide["transition_revision"])

            scenario = {"id": "scenario", "title": "Show results", "given": "Recorded data",
                        "when": "Open the results", "then": "Show current data"}
            create_patch = {
                "delivery_context": "greenfield", "title": "Show current results", "description": "Results overview",
                "functional_requirements": [{"id": "fr-first", "text": "Show current data"}],
                "acceptance_criteria": [{"id": "criterion", "text": "Current data appears"}],
                "test_scenarios": [scenario],
            }
            await error("VALIDATION_ERROR", "pulse_spec_save", request_id="invalid", patch={"title": "Missing context"})
            await error("VALIDATION_ERROR", "pulse_spec_save", request_id="invalid-status",
                        patch={**create_patch, "status": "done"})
            await error("NOT_FOUND", "pulse_spec_save", request_id="foreign-parent",
                        patch={**create_patch, "ideation_id": "hidden"})
            assert (await error(
                "VALIDATION_ERROR", "pulse_spec_save", request_id="linked-on-create",
                patch={**create_patch, "test_scenarios": [{**scenario, "linked_task_ids": ["foreign-card"]}]},
            ))["reason"] == "spec_card_links_require_saved_spec"
            created, duplicate = await asyncio.gather(*(
                success("pulse_spec_save", request_id="spec", patch=create_patch) for _ in range(2)
            ))
            assert created == duplicate
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=["board.read"])
            await error("POLICY_BLOCKED", "pulse_spec_save", request_id="spec", patch=create_patch)
            current_actor = ActorContext("owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=editor.permissions)
            await error("POLICY_BLOCKED", "pulse_spec_save", request_id="spec", patch=create_patch)
            current_actor = owner
            assert await success("pulse_spec_save", request_id="spec", patch=create_patch) == created
            assert "resource_propagation" not in created
            spec_id = created["spec"]["id"]
            assert created["spec"]["status"] == "draft"
            assert created["spec"]["created_by"] == "owner"
            assert created["spec"]["delivery_context_provenance"]["source_spec_id"] == spec_id
            assert created["spec"]["functional_requirements"][0]["text"] == "Show current data"
            url = f"/specs/{spec_id}"
            conflict_code = "test_scenario_identity_conflict"
            for request_id, requested in (
                ("board-scenario-conflict", [scenario]),
                ("duplicate-scenario-in-spec", [{**scenario, "id": "new"}] * 2),
            ):
                rejected_patch = {**create_patch, "title": request_id, "test_scenarios": requested}
                rejected = await rest.post("/boards/work/specs", json=rejected_patch)
                assert rejected.status_code == 409, rejected.text
                assert rejected.json()["detail"]["code"] == conflict_code
                rejected_mcp = await tool("pulse_spec_save", request_id=request_id, patch=rejected_patch)
                assert rejected_mcp.isError
                error_payload = rejected_mcp.structuredContent["error"]
                assert error_payload["code"] == "CONFLICT" and not error_payload["retryable"]
                assert error_payload["details"]["reason"] == conflict_code
                assert error_payload["message"] == rejected.json()["detail"]["message"]
                async with factory() as session:
                    assert await session.get(LiteMutationReceiptRow, (
                        "work", "agent", "owner", "pulse_spec_save", request_id,
                    )) is None
            duplicated_edit = {
                "test_scenarios": [scenario, scenario],
                "expected_scenario_snapshot": created["spec"]["scenario_snapshot"],
            }
            rejected_edit = await rest.patch(url, json={**duplicated_edit, "expected_spec_version": created["revision"]})
            assert rejected_edit.status_code == 409, rejected_edit.text
            assert rejected_edit.json()["detail"]["code"] == conflict_code
            assert (await error(
                "CONFLICT", "pulse_spec_save", spec_id=spec_id, request_id="duplicate-scenario-edit",
                expected_revision=created["revision"], patch=duplicated_edit,
            ))["reason"] == conflict_code
            async with factory() as session:
                assert (await session.scalars(select(Spec.id).where(Spec.board_id == "work"))).all() == [spec_id]
                persisted_spec = await session.get(Spec, spec_id)
                assert persisted_spec.version == created["revision"]
                assert [item["id"] for item in persisted_spec.test_scenarios] == [scenario["id"]]
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_spec_save", "duplicate-scenario-edit",
                )) is None
            validation = await rest.get(f"{url}/validation-cycle", params={"include_planning": "true"})
            assert validation.status_code == 200, validation.text
            assert created["validation_summary"] == validation.json()["validation_summary"]
            rest_edit = await rest.patch(url, json={"labels": ["visible"]})
            assert rest_edit.status_code == 200, rest_edit.text
            args = dict(spec_id=spec_id, request_id="edit", expected_revision=created["revision"], patch={"description": None})
            assert (await error("CONFLICT", "pulse_spec_save", **args))["reason"] == "spec_revision_changed"
            args["expected_revision"] = rest_edit.json()["version"]
            attempts = [args, {**args, "request_id": "other-edit", "patch": {"description": None, "context": "Review"}}]
            results = await asyncio.gather(*(tool("pulse_spec_save", **attempt) for attempt in attempts))
            winner, = (i for i, result in enumerate(results) if not result.isError)
            updated = results[winner].structuredContent
            conflict = results[1 - winner].structuredContent["error"]
            assert conflict["code"] == "CONFLICT" and conflict["retryable"]
            assert conflict["details"]["reason"] == "spec_revision_changed"
            async with factory() as session:
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_spec_save", attempts[1 - winner]["request_id"],
                )) is None
            args = attempts[winner]
            assert await success("pulse_spec_save", **args) == updated
            persisted = await rest.get(url)
            assert persisted.json()["context"] == updated["spec"]["context"] == args["patch"].get("context")
            assert "resource_propagation" not in updated
            assert updated["spec"]["description"] is None and updated["spec"]["labels"] == ["visible"]
            assert updated["spec"]["acceptance_criteria"] == created["spec"]["acceptance_criteria"]
            assert updated["revision"] > created["revision"]
            semantic = updated["spec"]["missing_link_context"]
            assert semantic == rest_edit.json()["missing_link_context"]
            assert semantic["status"] == "available"
            assert (await error("CONFLICT", "pulse_spec_save", **{**args, "patch": {"title": "Different"}}))["reason"] == "request_id_reused"

            current_actor = editor
            await error("POLICY_BLOCKED", "pulse_spec_save", spec_id=spec_id, request_id="policy",
                        expected_revision=updated["revision"], patch={"skip_delivery_evidence": True})
            current_actor = owner
            await error("VALIDATION_ERROR", "pulse_spec_save", spec_id=spec_id,
                        request_id="outside-card", expected_revision=updated["revision"],
                        patch={"acceptance_criteria": [{"id": "criterion", "text": "Current data appears",
                                                        "linked_task_ids": ["foreign-card"]}]})
            existing = updated["spec"]["test_scenarios"][0]
            replacement = {**existing, "notes": "Keep the previous observations"}
            await error("VALIDATION_ERROR", "pulse_spec_save", spec_id=spec_id,
                        request_id="no-fence", expected_revision=updated["revision"], patch={"test_scenarios": [replacement]})
            scenario_edit = dict(spec_id=spec_id, request_id="scenario-edit", expected_revision=updated["revision"])
            assert (await error(
                "CONFLICT", "pulse_spec_save", **scenario_edit,
                patch={"test_scenarios": [replacement], "expected_scenario_snapshot": "0" * 64},
            ))["reason"] == "scenario_snapshot_conflict"
            revised = await success(
                "pulse_spec_save", **scenario_edit,
                patch={"test_scenarios": [replacement], "expected_scenario_snapshot": updated["spec"]["scenario_snapshot"]},
            )
            assert revised["spec"]["test_scenarios"][0]["notes"] == replacement["notes"]
            assert await success("pulse_spec_save", **args) == updated
            current_actor = editor
            limited_args = dict(spec_id=spec_id, request_id="editor-write", expected_revision=revised["revision"],
                                patch={"description": "Display the current result"})
            restricted = await success("pulse_spec_save", **limited_args)
            diagnostic = restricted["spec"]["missing_link_context"]
            assert diagnostic["status"] == "not_authorized"
            assert diagnostic["finding_count"] is None and diagnostic["findings"] == []
            current_actor = ActorContext("editor", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                         permissions=["board.read", "spec.entity.read"])
            assert await success("pulse_spec_save", **limited_args) == restricted
            current_actor = owner

            idea = await success("pulse_discovery_save", kind="ideation", request_id="idea",
                                 patch={"title": "Explore display"})
            idea_id = idea["entity"]["id"]
            premature = await error("POLICY_BLOCKED", "pulse_spec_save", request_id="from-draft",
                                    patch={**create_patch, "ideation_id": idea_id})
            assert premature["reason"] == "spec_ideation_not_done"
            await mark_resources("ideation", idea_id, ("architecture", "mockup"))
            await transition("ideation", idea_id, "evaluate", "idea-evaluate")
            await transition("ideation", idea_id, "complete", "idea-finish")
            refinement = await success("pulse_discovery_save", kind="refinement", request_id="refinement",
                                       patch={"title": "Prepare display", "in_scope": ["Display results"],
                                              "ideation_id": idea_id, "delivery_context": "greenfield"})
            refinement_id = refinement["entity"]["id"]
            knowledge = await rest.post(f"/refinements/{refinement_id}/knowledge", json={
                "title": "Display rules", "content": "Show the current model result.",
            })
            assert knowledge.status_code == 201, knowledge.text
            await mark_resources("refinement", refinement_id, ("architecture", "mockup"))
            await transition("refinement", refinement_id, "evaluate", "refine-evaluate")
            await transition("refinement", refinement_id, "complete", "refine-finish")
            inherited = await success("pulse_spec_save", request_id="inherited",
                                      patch={"title": "From refinement", "refinement_id": refinement_id})
            assert inherited == await success("pulse_spec_save", request_id="inherited",
                                              patch={"title": "From refinement", "refinement_id": refinement_id})
            propagation = inherited["resource_propagation"]
            assert propagation["status"] == "created_with_resources"
            assert propagation["counts"] == {"mockup": 0, "knowledge_base": 1, "architecture": 0}
            assert propagation["by_type"]["knowledge_base"] == {
                "status": "created_with_resources", "source": "direct", "copied": 1,
                "source_entity_type": "refinement", "source_entity_id": refinement_id,
            }
            assert propagation["by_type"]["mockup"] == {
                "status": "not_applicable", "source": None, "copied": 0,
            }
            assert inherited["spec"]["refinement_id"] == refinement_id
            assert inherited["spec"]["delivery_context"] == "greenfield"
            assert inherited["spec"]["source_refinement_snapshot_id"]
            inherited_id = inherited["spec"]["id"]
            native_view = await rest.get(f"/specs/{inherited_id}")
            assert native_view.status_code == 200, native_view.text
            projected = inherited["spec"]["knowledge_bases"]
            assert len(projected) == 1 and projected[0]["title"] == "Display rules"
            assert native_view.json()["knowledge_bases"] == projected
            async with factory() as session:
                snapshot = await session.scalar(select(KnowledgeSnapshotRecord).where(
                    KnowledgeSnapshotRecord.root_id == knowledge.json()["id"],
                ))
                assert snapshot and b"Show the current model result." in snapshot.content_bytes
                assert await session.scalar(select(SpecKnowledgeBase.id).where(SpecKnowledgeBase.spec_id == inherited_id)) is None
            relink = await error(
                "POLICY_BLOCKED", "pulse_spec_save", spec_id=inherited["spec"]["id"], request_id="relink",
                expected_revision=inherited["revision"], patch={"refinement_id": None},
            )
            assert relink["reason"] == "spec_refinement_relink_requires_governed_rebase"

            indirect = await success(
                "pulse_discovery_save", kind="refinement", request_id="indirect-refinement",
                patch={"title": "Prepare another display", "in_scope": ["Read model results"],
                       "ideation_id": idea_id, "delivery_context": "greenfield"},
            )
            indirect_id = indirect["entity"]["id"]
            await transition("ideation", idea_id, "reopen", "reopen-idea")
            ancestor = await rest.post(f"/ideations/{idea_id}/knowledge", json={
                "title": "Ancestor display rules", "content": "Show only recent results.",
            })
            assert ancestor.status_code == 201, ancestor.text
            await transition("ideation", idea_id, "evaluate", "reevaluate-idea")
            await transition("ideation", idea_id, "complete", "finish-new-idea")
            await mark_resources("refinement", indirect_id, ("architecture", "mockup"))
            await transition("refinement", indirect_id, "evaluate", "indirect-review")
            await transition("refinement", indirect_id, "complete", "indirect-done")
            fallback = await success("pulse_spec_save", request_id="fallback",
                                     patch={"title": "From ancestor", "refinement_id": indirect_id})
            assert fallback["resource_propagation"]["status"] == "created_with_effective_fallback"
            assert fallback["resource_propagation"]["by_type"]["knowledge_base"] == {
                "status": "created_with_effective_fallback", "source": "effective_fallback", "copied": 1,
                "source_entity_type": "ideation", "source_entity_id": idea_id,
            }
            assert "Ancestor display rules" in {item["title"] for item in fallback["spec"]["knowledge_bases"]}
            async with factory() as session:
                snapshot = await session.scalar(select(KnowledgeSnapshotRecord).where(
                    KnowledgeSnapshotRecord.root_id == ancestor.json()["id"],
                ))
                assert snapshot and b"Show only recent results." in snapshot.content_bytes

            async def invalid_summary(*args, **kwargs):
                return None

            rollback = dict(request_id="rollback", patch={"title": "Atomic write", "delivery_context": "greenfield"})
            with monkeypatch.context() as patch:
                patch.setattr(CommunityUnitOfWork, "spec_validation_summary", invalid_summary)
                assert await error("VALIDATION_ERROR", "pulse_spec_save", **rollback) == {
                    "reason": "response_contract_mismatch",
                }
            async with factory() as session:
                assert await session.scalar(select(Spec.id).where(Spec.title == "Atomic write")) is None
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_spec_save", "rollback",
                )) is None
            assert (await success("pulse_spec_save", **rollback))["spec"]["title"] == "Atomic write"

            native_agent = SimpleNamespace(agent_id=owner.actor_id, agent_name=owner.actor_name,
                                           realm_id=owner.realm_id, permissions=["*"])
            with monkeypatch.context() as legacy:
                legacy.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=native_agent))
                legacy.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uow_factory)
                direct = {
                    "title": "Compare native authoring", "description": "Store progress", "context": "Local database",
                    "delivery_context": "greenfield", "status": "draft", "labels": ["results"],
                    "functional_requirements": [{"id": "fr_compare", "text": "Display results"}],
                    "technical_requirements": [{"id": "tr_compare", "text": "Read SQLite"}],
                    "acceptance_criteria": [{"id": "ac_compare", "text": "Progress is displayed"}],
                }
                old_create = json.loads(await native_mcp.okto_pulse_create_spec.fn(board_id="work", **direct))
                assert old_create["success"], old_create
                new_create = await success("pulse_spec_save", request_id="compare-native-create", patch=direct)
                old_id = old_create["spec"]["id"]
                new_id = new_create["spec"]["id"]
                for key, value in old_create["spec"].items():
                    if key != "id":
                        assert value == new_create["spec"][key], key
                edit_fields = {
                    "title": "Compare native update", "description": "Describe progress", "context": "Current records",
                    "functional_requirements": [], "technical_requirements": [], "acceptance_criteria": [],
                    "labels": ["reviewed"],
                }
                old_edit = json.loads(await native_mcp.okto_pulse_update_spec.fn(
                    board_id="work", spec_id=old_id, **edit_fields,
                ))
                assert old_edit["success"], old_edit
                new_edit = await success("pulse_spec_save", request_id="compare-native-edit", patch=edit_fields,
                                         spec_id=new_id, expected_revision=new_create["revision"])
                original = await rest.get(f"/specs/{old_id}")
                assert original.status_code == 200, original.text
                for key in edit_fields:
                    assert original.json()[key] == new_edit["spec"][key], key
                assert old_edit["missing_link_context"] == new_edit["spec"]["missing_link_context"]
    finally:
        await runtime.engine.dispose()
