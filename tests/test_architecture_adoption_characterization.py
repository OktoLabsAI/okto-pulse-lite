"""Prospective selection through real derivation and persisted canonical lineage.

Every new Spec persists an explicit selection; absence is invalid.
"""

import json

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import func, select, update

from pulse_lite.adapters.sqlalchemy_models import ArchitectureDesign, Card, Ideation, Spec
from pulse_lite.adapters.sqlalchemy_design_system import CommunitySqlAlchemyDesignSystemStore
from pulse_lite.api import ideations, refinements
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from core.application.use_cases.mcp_spec_crud import McpDeriveSpecCommand, McpDeriveSpecUseCase
from core.domain.enums import IdeationComplexity
from core.mcp import server as native_mcp
from core.ports.design_system import register_design_system_store
from core.ports.relational_services import register_resource_gate_adapter_factory
from core.services.architecture_candidates import load_spec_architecture_candidates
from core.services.architecture_classification import ArchitectureClassificationService
from core.ports.structured_spec import register_structured_spec_store
from pulse_lite.adapters.sqlalchemy_structured_spec import CommunitySqlAlchemyStructuredSpecStore
from core.services.resource_gate import ResourceGateService
from core.services.resource_lineage import ResolvedResourceLineageService

from test_spec_b_knowledge_propagation_e2e import (
    ACTOR_ID, BOARD_ID, REST_ACTOR, _install_real_mcp_runtime, _seed_refinement_sources,
)

pytest_plugins = ["test_spec_b_knowledge_propagation_e2e"]


def _source(design_id):
    return ArchitectureDesign(
        id=design_id, board_id=BOARD_ID, parent_type="refinement",
        refinement_id="selected-refinement", title=design_id,
        global_description="A client sends an order to the service.",
        created_by=ACTOR_ID,
        entities=[
            {"id": "client", "name": "Client", "entity_type": "web_app", "responsibility": "Send orders."},
            {"id": "service", "name": "Service", "entity_type": "api", "responsibility": "Handle orders."},
        ],
        interfaces=[{
            "id": "orders", "name": "Create order", "endpoint": "POST /orders",
            "description": "Client sends an order to the service.",
            "direction": "source_to_target", "protocol": "REST", "contract_type": "OpenAPI",
            "source_entity_id": "client", "target_entity_id": "service",
        }],
        diagrams=[{
            "id": "context", "title": "Runtime", "diagram_type": "context", "format": "excalidraw_json",
            "adapter_payload": {"type": "excalidraw", "version": 2, "elements": [
                {"id": "client-node", "type": "rectangle", "label": "Client", "linkedEntityId": "client"},
                {"id": "service-node", "type": "rectangle", "label": "Service", "linkedEntityId": "service"},
                {"id": "orders-edge", "type": "arrow", "sourceElementId": "client-node",
                 "targetElementId": "service-node", "linkedInterfaceIds": ["orders"]},
            ], "appState": {}, "files": {}},
        }],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("selection,mode,expected_copies,expected_roots", [
    (["chosen"], "copy", 1, {"chosen"}), ([], "copy", 0, set()),
    (["chosen"], "reference_only", 0, {"chosen"}),
    (None, "copy", 2, {"chosen", "not-chosen"}),
    (None, "none", 0, {"chosen", "not-chosen"}),
    ([], "reference_only", 0, set()),
    (["architecture:chosen"], "copy", 1, {"chosen"}),
    ([" chosen ", "chosen"], "copy", 1, {"chosen"}),
])
async def test_new_derive_persists_selection_for_candidates_coverage_and_card_context(
    spec_b_runtime, selection, mode, expected_copies, expected_roots,
):
    runtime = spec_b_runtime
    register_resource_gate_adapter_factory(CommunitySqlAlchemyResourceGateAdapter)
    await _seed_refinement_sources(
        runtime, refinement_id="selected-refinement", roots=(),
        architecture_designs=(_source("chosen"), _source("not-chosen")),
    )
    async with runtime.uow_factory(actor=REST_ACTOR) as uow:
        result = await McpDeriveSpecUseCase().execute(
            McpDeriveSpecCommand(
                "refinement", "selected-refinement", architecture_design_ids=selection,
                architecture_propagation_mode=mode,
            ), actor=REST_ACTOR, uow=uow,
        )
        spec_id = result.knowledge_mutation.receipt.target.target_id
        assert result.knowledge_mutation.result_v2.creation_result["spec_id"] == spec_id

    # Reopen after commit: transient write-result attachments cannot establish
    # durable adoption authority for subsequent reads or the future start gate.
    async with runtime.sessions() as db:
        spec = await db.get(Spec, spec_id)
        assert spec.architecture_adoption["inherited_resource_ids"] == sorted(
            f"architecture:{root}" for root in expected_roots
        )
        assert spec.architecture_adoption["actor_id"] == ACTOR_ID
        assert spec.execution_contract["origin"] == "new_spec"
        assert spec.execution_contract["actor_id"] == ACTOR_ID
        assert spec.execution_contract["adopted_in_edition"] == 1
        assert not spec.integration_requirements
        assert await db.scalar(select(func.count()).select_from(Card)) == 0
        copies = (await db.scalars(select(ArchitectureDesign).where(
            ArchitectureDesign.spec_id == spec_id,
        ))).all()
        assert len(copies) == expected_copies
        if expected_copies == 1:
            assert copies[0].source_design_id == "chosen"
        population = await load_spec_architecture_candidates(db, board_id=BOARD_ID, spec_id=spec_id)
        assert population.resolved
        assert {candidate.root_design_id for candidate in population.candidates} == expected_roots
        register_structured_spec_store(CommunitySqlAlchemyStructuredSpecStore())
        review = await ArchitectureClassificationService(db).review(
            board_id=BOARD_ID, spec_id=spec_id,
        )
        assert review["enumeration_complete"]
        assert review["total"] == len(expected_roots)
        assert review["state_counts"]["pending"] == len(expected_roots)
        assert review["blocking_candidate_count"] == len(expected_roots)
        assert not review["admission_evaluated"]
        assert not review["semantic_review_evaluated"]
        assert all(item["state"] == "pending" for item in review["items"])
        # Review itself must not promote contracts or manufacture execution work.
        await db.refresh(spec)
        assert not spec.integration_requirements
        assert await db.scalar(select(func.count()).select_from(Card)) == 0
        resolver = ResolvedResourceLineageService(ResourceGateService(db))
        lineage = await resolver.resolve(BOARD_ID, "spec", spec_id, projection_profile="gate")
        assert {item.revision_stamp.root_id for item in lineage.coverage_obligations
                if item.resource_type == "architecture"} == expected_roots
        summary = await ResourceGateService(db).get_summary(BOARD_ID, "spec", spec_id, metadata_only=True)
        architecture = next(item for item in summary["resources"] if item["resource_type"] == "architecture")
        assert architecture["state"] == ("provided" if expected_roots else "missing")
        # Unselected sources remain in lineage as history, never as obligations.
        assert {item.revision_stamp.root_id for item in lineage.attachments
                if item.resource_type == "architecture" and not item.effective} == {"chosen", "not-chosen"} - expected_roots
        db.add(Card(id="consumer", board_id=BOARD_ID, spec_id=spec_id,
                    title="Consumer", created_by=ACTOR_ID))
        await db.commit()
        card_lineage = await resolver.resolve(BOARD_ID, "card", "consumer", projection_profile="gate")
        assert {item.revision_stamp.root_id for item in card_lineage.attachments
                if item.resource_type == "architecture" and item.effective} == expected_roots
        # Sources added later are not silently adopted; existing snapshot copies
        # stay frozen, while reference_only keeps its established live semantics.
        db.add(_source("later-source"))
        changed = _source("chosen").interfaces
        changed[0]["request_schema"] = {"const": "changed-source"}
        await db.execute(update(ArchitectureDesign).where(ArchitectureDesign.id == "chosen").values(
            interfaces=changed, version=2,
        ))
        await db.commit()
        after = await load_spec_architecture_candidates(db, board_id=BOARD_ID, spec_id=spec_id)
        assert {item.root_design_id for item in after.candidates} == expected_roots
        if "chosen" in expected_roots:
            old = next(item for item in population.candidates if item.root_design_id == "chosen")
            current = next(item for item in after.candidates if item.root_design_id == "chosen")
            assert (old.source_digest == current.source_digest) is (mode == "copy")


@pytest.mark.asyncio
@pytest.mark.parametrize(("parent", "mode"), [("ideation", "reference_only"), ("refinement", "copy")])
async def test_rest_derivation_preserves_native_selective_resources_and_replay(spec_b_runtime, monkeypatch, parent, mode):
    runtime = spec_b_runtime
    refinement_id = "selected-refinement"
    ideation_id = f"{refinement_id}-ideation"
    designs = _source("chosen"), _source("not-chosen")
    if parent == "ideation":
        for design in designs:
            design.parent_type, design.refinement_id, design.ideation_id = "ideation", None, ideation_id
    await _seed_refinement_sources(
        runtime, refinement_id=refinement_id, roots=(), architecture_designs=designs,
        screen_mockups=tuple({
            "id": identity, "title": identity, "screen_type": "page", "html_content": "<main>Orders</main>",
        } for identity in ("selected-screen", "other-screen")),
    )
    if parent == "ideation":
        async with runtime.sessions() as db:
            (await db.get(Ideation, ideation_id)).complexity = IdeationComplexity.SMALL
            await db.commit()
    register_design_system_store(CommunitySqlAlchemyDesignSystemStore())
    register_resource_gate_adapter_factory(CommunitySqlAlchemyResourceGateAdapter)
    _install_real_mcp_runtime(monkeypatch)
    module, identity = (ideations, ideation_id) if parent == "ideation" else (refinements, refinement_id)
    app = FastAPI()
    app.include_router(module.router, prefix="/api/v1")

    async def rest_uow():
        async with runtime.uow_factory(actor=REST_ACTOR) as uow:
            yield uow

    app.dependency_overrides[module.require_user] = lambda: ACTOR_ID
    app.dependency_overrides[module.get_unit_of_work] = rest_uow
    monkeypatch.setattr(module, "get_unit_of_work_factory", lambda request: runtime.uow_factory)
    payload = {
        "mockup_ids": ["selected-screen"], "architecture_design_ids": ["chosen"],
        "architecture_propagation_mode": mode,
        "knowledge_propagation": {"selection_state": "omitted", "idempotency_key": "selected-derivation"},
        **({"delivery_context": "greenfield"} if parent == "ideation" else {}),
    }
    tool = getattr(native_mcp, f"okto_pulse_derive_spec_from_{parent}")
    tool_scope = {"board_id": BOARD_ID, f"{parent}_id": identity}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest:
        path = f"/api/v1/{parent}s/{identity}/derive-spec"
        created = await rest.post(path, json=payload)
        assert created.status_code == 200, created.text
        receipt = created.json()
        replay = await rest.post(path, json=payload)
        assert replay.status_code == 200 and replay.json() == {**receipt, "replayed": True}
        changed = await rest.post(path, json={**payload, "mockup_ids": ["other-screen"]})
        assert changed.status_code == 409, changed.text
        invalid = {
            **payload, "mockup_ids": ["missing-screen"],
            "knowledge_propagation": {**payload["knowledge_propagation"], "idempotency_key": "unknown-selection"},
        }
        rejected = await rest.post(path, json=invalid)
        assert rejected.status_code == 422, rejected.text
        assert rejected.json()["detail"] == json.loads(await tool.fn(**tool_scope, **invalid))
    legacy = json.loads(await tool.fn(**tool_scope, **payload))
    assert legacy == {"success": True, **receipt, "replayed": True}
    async with runtime.sessions() as db:
        spec = await db.get(Spec, receipt["spec_id"])
        assert [screen["origin_id"] for screen in spec.screen_mockups] == ["selected-screen"]
        assert spec.architecture_adoption["inherited_resource_ids"] == ["architecture:chosen"]
        copies = (await db.scalars(select(ArchitectureDesign).where(ArchitectureDesign.spec_id == spec.id))).all()
        assert [copy.source_design_id for copy in copies] == (["chosen"] if mode == "copy" else [])
        assert await db.scalar(select(func.count()).select_from(Spec)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["copy", "reference_only", "none"])
async def test_unknown_selection_does_not_create_spec_or_copy(spec_b_runtime, mode):
    runtime = spec_b_runtime
    register_resource_gate_adapter_factory(CommunitySqlAlchemyResourceGateAdapter)
    await _seed_refinement_sources(
        runtime, refinement_id="selected-refinement", roots=(), architecture_designs=(_source("chosen"),),
    )
    with pytest.raises(ValueError):
        async with runtime.uow_factory(actor=REST_ACTOR) as uow:
            await McpDeriveSpecUseCase().execute(
                McpDeriveSpecCommand("refinement", "selected-refinement",
                                     architecture_design_ids=["foreign"], architecture_propagation_mode=mode),
                actor=REST_ACTOR, uow=uow,
            )
    async with runtime.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Spec)) == 0
        assert await db.scalar(select(func.count()).select_from(ArchitectureDesign)) == 1


@pytest.mark.asyncio
async def test_architecture_creation_and_read_do_not_gate_on_unrelated_resource_availability(
    spec_b_runtime, monkeypatch,
):
    runtime = spec_b_runtime
    await _seed_refinement_sources(
        runtime, refinement_id="selected-refinement", roots=(), architecture_designs=(_source("chosen"),),
    )

    async def unavailable(*args, **kwargs):
        raise AssertionError("architecture-only reads must not consult KB/mockup availability")

    for method in ("_knowledge_refs_metadata", "_mockup_refs_metadata", "_knowledge_scope_metadata"):
        monkeypatch.setattr(CommunitySqlAlchemyResourceGateAdapter, method, unavailable)
    async with runtime.uow_factory(actor=REST_ACTOR) as uow:
        result = await McpDeriveSpecUseCase().execute(
            McpDeriveSpecCommand("refinement", "selected-refinement", architecture_design_ids=["chosen"]),
            actor=REST_ACTOR, uow=uow,
        )
    async with runtime.sessions() as db:
        population = await load_spec_architecture_candidates(
            db, board_id=BOARD_ID,
            spec_id=result.knowledge_mutation.receipt.target.target_id,
        )
        assert population.resolved
        assert {item.root_design_id for item in population.candidates} == {"chosen"}
