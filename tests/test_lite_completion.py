import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.application.use_cases.base import ActorContext
from core.domain.checklist import ChecklistMode, ChecklistPhase, ChecklistTargetType, SPECIFY_CHECKLIST_ITEM_IDS
from core.domain.code_traceability import (
    DeliveryContext, DirectSpecDeliveryContextProvenance, build_direct_spec_source_context_manifest,
)
from core.domain.delivery_inventory import COLLECTIONS
from core.domain.enums import CardStatus, CardType, SpecStatus
from core.models.schemas import SpecMove
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from core.ports.authentication import Principal
from core.ports.permission_policy import registered_permission_flags
from core.ports.relational_application import register_relational_application_adapter
from core.services.checklist import ChecklistService
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_checklist import CommunitySqlAlchemyChecklist
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, CardDeliveryEvidenceRecordRow, DomainEventRow, Ideation, LiteMutationReceiptRow,
    Refinement, Spec, Story, Topic,
)
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api import allowed_transitions as transitions_api
from pulse_lite.api import boards as boards_api
from pulse_lite.api import cards as cards_api, ideations as ideations_api, refinements as refinements_api, specs as specs_api
from pulse_lite.api import scope_progress as scope_progress_api
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_transition

from test_lite_mcp_spec_children import _draft_spec
from test_spec_planning_lint_parity import _record_lint, _validation_payload, decomposition_payload


async def _record_subject(session, *, board, kind, identity, change):
    key = f"completion-fixture:{identity}:{change}"
    await CommunitySqlAlchemySemanticGuidelineAssessment(session).record_semantic_subject_mutation(
        board_id=board, entity_type=kind, subject_id=identity, actor_id="owner", idempotency_key=key,
        request_digest=canonical_sha256({"fixture": key}), changed_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_lite_completion_uses_current_scope_for_rest_and_mcp(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'completion.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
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
        "card.entity.context_read", "card.tests.read", "spec.tests.read", "spec.rules.read",
        "spec.contracts.read", "spec.integration_requirements.read", "spec.observability_requirements.read",
        "card.conclusion.write", "spec.tests.execute",
        "card.move.in_progress_to_done", "spec.move.in_progress_to_done", "card.move.not_started_to_in_progress",
        "card.move.in_progress_to_on_hold", "card.move.on_hold_to_in_progress", "spec.move.review_to_in_progress",
        "spec.move.draft_to_in_progress", "spec.move.draft_to_validated", "spec.move.validated_to_in_progress",
        "spec.validation.submit", "spec.evaluations.submit", "spec.validation.read", "spec.evaluations.read",
        "spec.quality.read", "spec.quality.assess", "spec.checklist.read",
        "spec.checklist.execute", "spec.entity.edit_fields",
        "code_traceability.evidence.read", "code_traceability.investigation.read",
        "story.entity.read", "story.move.draft_to_triage", "story.move.triage_to_ready",
        "ideation.entity.read", "ideation.move.draft_to_evaluating", "ideation.move.evaluating_to_draft",
        "ideation.move.evaluating_to_cancelled", "ideation.move.cancelled_to_draft",
        "ideation.move.evaluating_to_done",
        "refinement.entity.read", "refinement.move.draft_to_evaluating",
        "refinement.move.evaluating_to_cancelled", "refinement.move.cancelled_to_draft", "refinement.move.evaluating_to_done",
    ]
    agents = {
        board: ActorContext("owner", "mcp", actor_kind="agent", board_id=board, realm_id="local",
                            permissions=permissions)
        for board in ("work", "advisory")
    }
    settings = {
        "require_full_context_for_critical_actions": False, "skip_cognitive_consolidation": True,
        "skip_test_coverage_global": True, "skip_task_requirement_link_gate_global": True,
        "auto_validate": True, "require_spec_validation": False,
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

    for module, prefix in (
        (cards_api, "/cards"), (ideations_api, ""), (refinements_api, ""), (specs_api, ""), (transitions_api, ""),
        (boards_api, "/boards"),
    ):
        app.include_router(module.router, prefix=prefix)
        app.dependency_overrides[module.get_unit_of_work] = rest_uow

    app.dependency_overrides[cards_api.require_user] = lambda: "owner"
    app.dependency_overrides[boards_api.require_principal] = lambda: Principal(
        subject="owner", realm_id="local", actor_kind="human",
        claims={"permissions": registered_permission_flags()},
    )
    app.dependency_overrides[transitions_api.get_realm_id] = lambda: "local"
    app.include_router(scope_progress_api.router)
    app.dependency_overrides[scope_progress_api.get_read_unit_of_work] = rest_uow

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
            checklist = ChecklistService()
            binding = checklist.prepare_binding(board_id="work", mode=ChecklistMode.OFF, current_binding=None)
            await checklist.apply_binding(binding, previous_binding=None, persistence=CommunitySqlAlchemyChecklist(session))
            session.add_all([
                Topic(id="topic", board_id="work", name="Intake", created_by="owner"),
                Ideation(id="idea", board_id="work", title="Candidate idea", created_by="owner"),
            ])
            await session.flush()
            session.add_all([
                Story(id="story", board_id="work", topic_id="topic", title="Intake", description="Understand work",
                      created_by="owner"),
                Refinement(id="plan", board_id="work", ideation_id="idea", title="Plan", in_scope=["Verify behavior"],
                           delivery_context="greenfield", created_by="owner"),
            ])
            planned_fields = {field: [] for _, field in COLLECTIONS}
            planned_fields.update(
                functional_requirements=[{
                    "id": "fr-plan", "text": "Show the result", "linked_task_ids": ["planned-task"],
                    "verification": {"mode": "explicit", "required_profiles": ["functional"]},
                    "implementation_plan": {"contributions": [{"card_id": "planned-task", "scope": "whole_requirement"}]},
                }],
                acceptance_criteria=[{
                    "id": "ac-plan", "text": "The result is visible", "linked_task_ids": ["planned-task"],
                    "verification_profile": "functional",
                    "requirement_links": [
                        {"requirement_type": "functional_requirement", "requirement_id": "fr-plan"},
                        {"requirement_type": "business_rule", "requirement_id": "br-plan"},
                    ],
                }],
                business_rules=[{
                    "id": "br-plan", "title": "Show a saved result", "rule": "Show the current result",
                    "when": "A value is saved", "then": "Show its current result",
                    "linked_requirements": ["fr-plan"], "linked_task_ids": ["planned-task"],
                    "verification": {"mode": "explicit", "required_profiles": ["functional"]},
                    "implementation_plan": {"contributions": [{"card_id": "planned-task", "scope": "whole_requirement"}]},
                }],
                test_scenarios=[{
                    "id": "scenario-plan", "title": "Verify the result", "scenario_type": "integration",
                    "given": "A saved value", "when": "It is opened", "then": "The result is visible",
                    "verification_method": "automated_test", "linked_criteria": ["ac-plan"], "linked_task_ids": ["planned-test"],
                }],
            )
            for spec in (
                _draft_spec(agents["work"], "spec", acceptance_criteria=[
                    {"id": "result", "text": "Save the item", "linked_task_ids": ["task"]},
                    {"id": "repair", "text": "Handle regression", "linked_task_ids": ["bug"]},
                ], test_scenarios=[scenario]),
                _draft_spec(agents["work"], "orphan", acceptance_criteria=[
                    {"id": "orphan", "text": "An unassigned criterion"},
                ]),
                _draft_spec(agents["advisory"], "advisory-spec"),
                _draft_spec(agents["work"], "ready-to-start", **planned_fields),
            ):
                spec.status = SpecStatus.DRAFT if spec.id == "ready-to-start" else SpecStatus.IN_PROGRESS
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
                     created_by="owner", status=CardStatus.IN_PROGRESS, linked_test_task_ids=["missing-test"]),
                Card(id="planned-task", board_id="work", spec_id="ready-to-start", title="Show result", created_by="owner"),
                Card(id="planned-test", board_id="work", spec_id="ready-to-start", title="Verify result",
                     created_by="owner", card_type=CardType.TEST, test_scenario_ids=["scenario-plan"]),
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
            for spec_id in ("spec", "orphan", "ready-to-start"):
                await _record_subject(session, board="work", kind=PolicyEntityType.SPEC, identity=spec_id, change="create")
            await _record_subject(session, board="work", kind=PolicyEntityType.IDEATION, identity="idea", change="create")
            await _record_subject(session, board="work", kind=PolicyEntityType.REFINEMENT, identity="plan", change="create")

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

            async def bug_completion_preview():
                response = await rest.get("/boards/work/allowed-transitions", params={
                    "entity_type": "card", "entity_id": "bug",
                })
                assert response.status_code == 200, response.text
                return next(
                    edge for edge in response.json()["allowed_transitions"] if edge["to_status"] == "done"
                )

            async def report(kind, identity, request_id, **results):
                next_work = await guide(kind, identity)
                return await tool("pulse_report_progress", card_id=identity, request_id=request_id,
                                  expected_revision=next_work["revision"], expected_spec_revision=next_work["spec_revision"],
                                  **results)

            async def transition(kind, identity, action, request_id, revision=None, **fields):
                if revision is None:
                    revision = (await guide(kind, identity))["transition_revision"]
                return await mcp.call_tool_mcp("pulse_transition", {
                    "board_id": "work", "entity_ref": {"type": kind, "id": identity}, "action": action,
                    "request_id": request_id, "expected_revision": revision, **fields,
                })

            async with factory.begin() as session:
                board = await session.get(Board, "work")
                board.settings = {**board.settings, "auto_validate": False}

            planned_task = await guide("task", "planned-task")
            assert planned_task["phase"] == "planning"
            assert "transition:in_progress" not in planned_task["next_actions"]
            assert "read_spec_progress" in planned_task["next_actions"]
            assert "report_scenario_result" not in (await guide("spec", "ready-to-start"))["next_actions"]

            review_guide = await guide("spec", "ready-to-start")
            assert review_guide["lifecycle"] == "draft"
            assert "transition:review" not in review_guide["next_actions"]
            revision = review_guide["transition_revision"]
            preview = await tool("pulse_read", target_type="spec", target_id="ready-to-start",
                                 profile="allowed_transitions")
            start_edge = next(edge for edge in preview["result"]["allowed_transitions"]
                              if edge["to_status"] == "in_progress")
            assert start_edge["blocked_reason"].startswith("spec_evaluation_required:")
            native_preview = await rest.get("/boards/work/allowed-transitions", params={
                "entity_type": "spec", "entity_id": "ready-to-start",
            })
            assert native_preview.status_code == 200, native_preview.text
            native_edge = next(edge for edge in native_preview.json()["allowed_transitions"]
                               if edge["to_status"] == "in_progress")
            assert "okto_pulse_submit_spec_evaluation" in native_edge["blocked_reason"]
            assert "okto_pulse_submit_spec_evaluation" not in start_edge["blocked_reason"]
            for text in ("pulse_transition", "action=validate", "expected_revision", "request_id"):
                assert text in start_edge["blocked_reason"]
            assert "validate_spec" in review_guide["next_actions"]
            assert any(item["evaluation_reason"] == start_edge["blocked_reason"] for item in review_guide["gates"])

            missing_review = await transition("spec", "ready-to-start", "start", "start-without-review", revision)
            assert missing_review.isError
            assert missing_review.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            assert missing_review.structuredContent["error"]["details"]["reason"] == "spec_evaluation_required"
            assert "action=validate" in missing_review.structuredContent["error"]["message"]
            assert (await guide("spec", "ready-to-start"))["transition_revision"] == revision
            async with factory.begin() as session:
                spec = await session.get(Spec, "ready-to-start")
                assert spec.status == SpecStatus.DRAFT
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_transition", "start-without-review",
                )) is None
            evaluations = await tool("pulse_read", target_type="spec", target_id="ready-to-start",
                                     profile="evaluations")
            review = await transition("spec", "ready-to-start", "submit_evaluation", "author-evaluation",
                                      evaluations["revision"], evaluation=decomposition_payload())
            assert not review.isError, review.content
            assert review.structuredContent["state"] == "draft"
            author_evaluation = review.structuredContent["spec_evaluation"]["evaluation"]
            assert author_evaluation["evaluator_id"] == "owner"
            after_review = await tool("pulse_read", target_type="spec", target_id="ready-to-start",
                                      profile="allowed_transitions")
            assert next(edge for edge in after_review["result"]["allowed_transitions"]
                        if edge["to_status"] == "in_progress")["blocked_reason"] is None
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                await uow.begin_write()
                target = await lite_mcp_transition._target("work", "spec", "ready-to-start", agents["work"], uow)
                validate_call = {
                    "board_id": "work", "entity_ref": {"type": "spec", "id": "ready-to-start"},
                    "action": "validate", "expected_revision": await lite_mcp_transition.transition_revision(target, uow),
                    "request_id": "validate-without-quality-assessment",
                }
                preview = await lite_mcp_transition.save_transition(validate_call, agents["work"], uow)
                assert preview["validation_report"]["next_action"] == "conclude_validation"
                validated = await lite_mcp_transition.save_transition({
                    **validate_call, "validation": {
                        "expected_planning_manifest": preview["validation_report"]["planning_manifest"],
                    },
                }, agents["work"], uow)
                assert validated["state"] == "validated"
                assert validated["validation_report"]["next_action"] == "read_start_readiness"
                started = await uow.services.specs.move_spec(
                    "ready-to-start", "owner", SpecMove(status=SpecStatus.IN_PROGRESS),
                )
                assert started.status == SpecStatus.IN_PROGRESS
                await uow.rollback()
            async with factory.begin() as session:
                board = await session.get(Board, "work")
                board.settings = {**board.settings, "require_spec_validation": True}
            revision = (await guide("spec", "ready-to-start"))["transition_revision"]

            blocked_start = await transition("spec", "ready-to-start", "start", "start-from-review", revision)
            assert blocked_start.structuredContent["error"]["details"]["reason"] == "spec_validation_gate_required"
            technical_message = blocked_start.structuredContent["error"]["message"]
            for text in ("pulse_next", "transition_revision", "action=validate"):
                assert text in technical_message
            technical_guide = await guide("spec", "ready-to-start")
            assert "validate_spec" in technical_guide["next_actions"]
            assert "record_requirement_lint" not in technical_guide["next_actions"]
            single_report = await mcp.call_tool_mcp("pulse_transition", {
                "board_id": "work", "entity_ref": {"type": "spec", "id": "ready-to-start"}, "action": "validate",
            })
            assert not single_report.isError, single_report.content
            combined = single_report.structuredContent["validation_report"]
            assert combined == technical_guide["validation_report"]
            assert combined["transition_revision"] == technical_guide["transition_revision"]
            assert [(item["kind"], item["fields"]) for item in combined["remaining_work"]] == [
                ("evidence", ["validation.assessment"]),
            ]
            checks = {item["key"]: item for item in combined["checks"]}
            assert combined["assessment_required"]
            assert checks["requirement_lint"]["state"] == "ready"
            assert checks["execution_plan"]["state"] == "ready"
            assert checks["spec_validation"]["state"] == "blocked"
            assert checks["curated_checklist"]["mode"] == "off"
            assert "policy_compliance" not in checks
            assert combined["requirement_lint"]["evaluated_rule_count"] > 0
            dashboard = await rest.post("/specs/ready-to-start/validation-report", json={"request_id": "dashboard-preview"})
            assert dashboard.status_code == 200, dashboard.text
            assert dashboard.json()["validation_report"] == combined
            assert any(technical_message in item["evaluation_reason"] for item in technical_guide["gates"])

            async with factory.begin() as session:
                (await session.get(Card, "planned-test")).test_scenario_ids = []
            incomplete_tests = await guide("spec", "ready-to-start")
            assert {(item["source_ref"]["type"], item["source_ref"]["id"])
                    for item in incomplete_tests["pending"]
                    if item["next_action"] in {"link_test_card_to_scenario", "repair_test_card_scenarios"}} == {
                ("test", "planned-test"), ("scenario", "scenario-plan"),
            }
            work = incomplete_tests["validation_report"]["remaining_work"]
            assert any(item["kind"] == "evidence" for item in work)
            assert any(item["kind"] == "repair" and item["source_ref"]["id"] == "scenario-plan"
                       and item["fields"] == ["patch.test_scenario_ids"] for item in work)
            assert "validate_spec" not in incomplete_tests["next_actions"]
            assert "report_scenario_result" not in incomplete_tests["next_actions"]
            async def legacy_payload(request_id):
                current = await tool("pulse_next", target_type="spec", target_id="ready-to-start", validation_cycle={})
                cycle = current["validation_cycle"]
                fence = cycle["submission_fence"]
                return current["transition_revision"], {
                    **_validation_payload(), "idempotency_key": request_id,
                    "expected_planning_manifest": cycle["planning_manifest"],
                    "expected_spec_version": fence["expected_subject_version"],
                    "expected_validation_edition": fence["expected_validation_edition"],
                    "expected_head_revision": fence["expected_head_revision"],
                    "decomposition": decomposition_payload(),
                }

            rev, old_fields = await legacy_payload("legacy-blocked")
            old_result = await transition(
                "spec", "ready-to-start", "validate", "legacy-blocked", rev, spec_validation=old_fields,
            )
            assert not old_result.isError, old_result.content
            old_report = old_result.structuredContent["validation_report"]
            assert old_report["status"] == "blocked"
            assert old_report["next_action"] == "repair_execution_plan"
            assert old_report["requirement_lint"]["evaluated_rule_count"] > 0
            assert "spec_validation" not in old_result.structuredContent
            async with factory.begin() as session:
                (await session.get(Card, "planned-test")).test_scenario_ids = ["scenario-plan"]
                data = await session.get(Spec, "ready-to-start")
                criteria = data.acceptance_criteria
                saved_links = criteria[0]["requirement_links"]
                data.acceptance_criteria = [{**criteria[0], "requirement_links": saved_links[:1]}]
            profile_gap = (await guide("spec", "ready-to-start"))["validation_report"]
            rule_path = next(item for item in profile_gap["remaining_work"]
                             if item["action"] == "link_requirement_verification_path" and item["source_ref"]["id"] == "br-plan")
            assert rule_path["required_profiles"] == ["functional"]
            assert rule_path["tool"] == "pulse_criterion_save"
            async with factory.begin() as session:
                data = await session.get(Spec, "ready-to-start")
                data.acceptance_criteria = [{**data.acceptance_criteria[0], "requirement_links": saved_links}]
            restored_tests = await guide("spec", "ready-to-start")
            assert "link_test_card_to_scenario" not in restored_tests["next_actions"]
            plan_gate = next(gate for gate in restored_tests["gates"] if gate["id"] == "spec.in_progress.execution_plan")
            assert plan_gate["result"] == "pass"
            native = await rest.post("/specs/ready-to-start/move", json={"status": "in_progress"})
            assert native.status_code == 409
            assert native.json()["detail"]["code"] == "spec_validation_gate_required"
            final_preview = await transition("spec", "ready-to-start", "validate", "unified-final-preview")
            assert not final_preview.isError, final_preview.content
            unified_preview = final_preview.structuredContent["validation_report"]
            assert unified_preview["status"] == "needs_input", unified_preview["checks"]
            human = specs_api.RESTAdapterContract.actor("owner")
            async with factory() as session, CommunityUnitOfWork(session, actor=human) as uow:
                await uow.begin_write()
                adapter = CommunitySqlAlchemyChecklist(session)
                spec_row = await session.get(Spec, "ready-to-start")
                spec_row.evaluations = []
                await session.flush()
                previous = await adapter.get_binding(
                    board_id="work", target_type=ChecklistTargetType.SPEC, phase=ChecklistPhase.SPEC_VALIDATION,
                )
                blocking = ChecklistService().prepare_binding(
                    board_id="work", mode=ChecklistMode.BLOCKING, current_binding=previous,
                )
                await ChecklistService().apply_binding(blocking, previous_binding=previous, persistence=adapter)
                preview = await specs_api.run_spec_validation(
                    "ready-to-start", specs_api.SpecValidationReportRequest(request_id="pending-checklist"),
                    user_id="owner", uow=uow,
                )
                preview_report = preview["validation_report"]
                assert {item["item_id"] for item in preview_report["checklist_items"]} == set(SPECIFY_CHECKLIST_ITEM_IDS)
                assessment = _validation_payload()
                del assessment["expected_validation_edition"], assessment["expected_head_revision"]
                with monkeypatch.context() as sandbox:
                    sandbox.setattr(uow, "commit", uow.prepare_mutation_result)
                    response = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="unified-assessment", expected_revision=preview["revision"], validation={
                                "expected_planning_manifest": preview_report["planning_manifest"],
                                "checklist": [
                                    {"item_id": item_id, "outcome": "pass", "anchor": f"spec://ready-to-start/{item_id}"}
                                    for item_id in SPECIFY_CHECKLIST_ITEM_IDS
                                ],
                                "assessment": assessment,
                                "decomposition": {**decomposition_payload(), "recommendation": "request_changes"},
                            },
                        ),
                        user_id="owner", uow=uow,
                    )
                assert response["state"] == "draft", response
                assert response["validation_report"]["status"] == "needs_input"
                assert response["spec_validation"]["outcome"] == "success"
                lint_check = next(c for c in response["validation_report"]["checks"] if c["key"] == "requirement_lint")
                assert lint_check["result_ids"]
                checklist_check = next(c for c in response["validation_report"]["checks"] if c["key"] == "curated_checklist")
                assert checklist_check["result_ids"]
                assert [(item["kind"], item["fields"]) for item in response["validation_report"]["remaining_work"]] == [
                    ("evidence", ["validation.decomposition"]),
                ]
                with monkeypatch.context() as sandbox:
                    sandbox.setattr(uow, "commit", uow.prepare_mutation_result)
                    finalized = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="complete-validation", expected_revision=response["revision"], validation={
                                "expected_planning_manifest": response["validation_report"]["planning_manifest"],
                                "decomposition": decomposition_payload(),
                            },
                        ), user_id="owner", uow=uow,
                    )
                assert finalized["state"] == "validated"
                assert finalized["validation_report"]["remaining_work"] == []
                assert (await uow.services.specs.get_spec("ready-to-start")).current_validation_id == response["spec_validation"]["validation_id"]
                await uow.rollback()
            rev, old_fields = await legacy_payload("legacy-succeeds")
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                old_call = {
                    "board_id": "work", "entity_ref": {"type": "spec", "id": "ready-to-start"},
                    "action": "validate", "expected_revision": rev,
                    "request_id": "legacy-succeeds", "spec_validation": old_fields,
                }
                old_result = await lite_mcp_transition.save_transition(old_call, agents["work"], uow)
                assert old_result["state"] == "validated"
                assert old_result["validation_report"]["status"] == "ready"
                assert await lite_mcp_transition.save_transition(old_call, agents["work"], uow) == old_result
                native_replay = await lite_mcp_transition.save_transition({
                    **old_call, "request_id": "native-replay-on-new-request",
                    "expected_revision": old_result["revision"],
                }, agents["work"], uow)
                assert native_replay["spec_validation"] == old_result["spec_validation"]
                await uow.rollback()
            await _record_lint(factory, "work", "ready-to-start", findings=(), reviewer_id="owner")

            async def spec_validation_payload(request_id, **scores):
                next_work = await tool(
                    "pulse_next", target_type="spec", target_id="ready-to-start", validation_cycle={},
                )
                cycle = next_work["validation_cycle"]
                fence = cycle["submission_fence"]
                return next_work["transition_revision"], {
                    **_validation_payload(),
                    "idempotency_key": request_id,
                    "expected_planning_manifest": cycle["planning_manifest"],
                    "expected_spec_version": fence["expected_subject_version"],
                    "expected_validation_edition": fence["expected_validation_edition"],
                    "expected_head_revision": fence["expected_head_revision"],
                    **scores,
                }

            pinpoint = {
                "metrics": ["confidence"], "kind": "problem", "severity": "medium",
                "anchor_type": "field", "anchor_ref": "title", "excerpt": "ready-to-start",
                "detail": "The title leaves the expected behavior implicit.",
                "recommendation": "Name the expected visible result.",
            }
            low_quality_revision, low_confidence = await spec_validation_payload(
                "low-quality", confidence=50, recommendation="reject", pinpoints=[pinpoint],
            )
            assert low_confidence["expected_head_revision"] == 0
            rejected = await transition("spec", "ready-to-start", "validate", "low-quality",
                                        low_quality_revision, spec_validation=low_confidence)
            assert not rejected.isError, rejected.content
            assert rejected.structuredContent["state"] == "draft"
            assert rejected.structuredContent["spec_validation"]["outcome"] == "failed"
            replay = await transition("spec", "ready-to-start", "validate", "low-quality",
                                      low_quality_revision, spec_validation=low_confidence)
            assert replay.structuredContent == rejected.structuredContent
            current_revision, stale_validation = await spec_validation_payload("stale-quality")
            assert stale_validation["expected_head_revision"] == 1
            stale_validation["expected_head_revision"] = low_confidence["expected_head_revision"]
            stale = await transition("spec", "ready-to-start", "validate", "stale-quality", current_revision,
                                     spec_validation=stale_validation)
            assert stale.isError
            stale_error = stale.structuredContent["error"]
            assert stale_error["code"] == "CONFLICT" and stale_error["retryable"] is True
            assert stale_error["details"]["reason"] == "spec_validation_source_changed"

            current_revision, reused_key = await spec_validation_payload("low-quality")
            reused = await transition("spec", "ready-to-start", "validate", "native-key-reused", current_revision,
                                      spec_validation=reused_key)
            assert reused.isError
            reused_error = reused.structuredContent["error"]

            current_revision, current_validation = await spec_validation_payload(
                "current-quality", decomposition=decomposition_payload(),
            )
            validated = await transition("spec", "ready-to-start", "validate", "current-quality", current_revision,
                                         spec_validation=current_validation)
            assert not validated.isError, validated.content
            assert validated.structuredContent["state"] == "validated"
            assert validated.structuredContent["spec_validation"]["planning_result"] == "ready"
            assert validated.structuredContent["spec_validation"]["decomposition_ids"]
            original_actor = agents["work"]
            for denied_permission in ("spec.validation.read", "spec.evaluations.read"):
                agents["work"] = ActorContext(
                    "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                    permissions=[flag for flag in permissions if flag != denied_permission],
                )
                denied_replay = await transition("spec", "ready-to-start", "validate", "current-quality", current_revision,
                                                 spec_validation=current_validation)
                assert denied_replay.isError, denied_permission
                assert denied_replay.structuredContent["error"]["code"] == "POLICY_BLOCKED"
                denied_recovery = await transition("spec", "ready-to-start", "validate", "denied-native-recovery",
                                                   validated.structuredContent["revision"], spec_validation=current_validation)
                assert denied_recovery.isError, denied_permission
                assert denied_recovery.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            assert rejected.structuredContent["spec_validation"]["decomposition_ids"] == [author_evaluation["id"]]
            withheld = await transition("spec", "ready-to-start", "validate", "low-quality",
                                        low_quality_revision, spec_validation=low_confidence)
            assert withheld.isError
            assert withheld.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            agents["work"] = original_actor
            recovered = await transition("spec", "ready-to-start", "validate", "recover-native-validation",
                                         validated.structuredContent["revision"], spec_validation=current_validation)
            assert {
                "validation_key_conflict": (reused_error["code"], reused_error["retryable"], reused_error["details"]["reason"]),
                "receipt_recovery": (recovered.isError, recovered.structuredContent.get("state")),
            } == {
                "validation_key_conflict": ("CONFLICT", False, "spec_validation_request_changed"),
                "receipt_recovery": (False, "validated"),
            }
            assert recovered.structuredContent == validated.structuredContent
            revision, new_validation = await spec_validation_payload("validated-new-native")
            blocked_new = await transition("spec", "ready-to-start", "validate", "validated-new-request",
                                           revision, spec_validation=new_validation)
            assert blocked_new.isError
            assert blocked_new.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            assert blocked_new.structuredContent["error"]["details"]["reason"] == "spec_validation_gate_not_ready"
            planned = await transition("spec", "ready-to-start", "start", "start-from-review")
            assert not planned.isError, planned.content
            assert planned.structuredContent["state"] == "in_progress"
            assert planned.structuredContent["revision"] == (await guide("spec", "ready-to-start"))["transition_revision"]
            replay = await transition("spec", "ready-to-start", "validate", "recover-native-validation",
                                      validated.structuredContent["revision"], spec_validation=current_validation)
            assert not replay.isError and replay.structuredContent == recovered.structuredContent
            async with factory.begin() as session:
                spec = await session.get(Spec, "ready-to-start")
                assert [(v["head_revision"], v["reviewer_id"]) for v in spec.validations] == [(1, "owner"), (2, "owner")]
                assert spec.created_by == "owner"
                assert [(review["evaluator_id"], review["recommendation"]) for review in spec.evaluations] == [
                    ("owner", "approve"), ("owner", "approve"),
                ]
                assert author_evaluation["id"] in {review["id"] for review in spec.evaluations}
                for request_id in ("native-key-reused", "validated-new-request"):
                    assert await session.get(LiteMutationReceiptRow, (
                        "work", "agent", "owner", "pulse_transition", request_id,
                    )) is None
                first, second = spec.validations
                assert first["pinpoints"][0]["excerpt"] == pinpoint["excerpt"]
                assert first["pinpoints"][0]["anchor_snapshot"]["text"] == pinpoint["excerpt"]
                for field in ("confidence", "clarity", "assertiveness", "decidability", "ambiguity", "recommendation"):
                    assert second[field] == current_validation[field]
                    if field != "recommendation":
                        assert second[f"{field}_justification"] == current_validation[f"{field}_justification"]
                board = await session.get(Board, "work")
                board.settings = {**board.settings, "require_spec_validation": False, "auto_validate": True}

            for kind, identity, expected_state in (
                ("story", "story", "triage"), ("ideation", "idea", "evaluating"), ("refinement", "plan", "evaluating"),
            ):
                evaluated = await transition(kind, identity, "evaluate", f"evaluate-{identity}")
                assert not evaluated.isError, evaluated.content
                assert evaluated.structuredContent["state"] == expected_state
                assert evaluated.structuredContent["revision"] == (await guide(kind, identity))["transition_revision"]
            story_ready = await transition("story", "story", "complete", "triage-complete")
            assert story_ready.structuredContent["state"] == "ready"
            for kind, identity in (("ideation", "idea"), ("refinement", "plan")):
                before = await guide(kind, identity)
                assert all("resource_gate_missing_resources" not in item["reason"] for item in before["pending"])
                denied = await transition(kind, identity, "cancel", f"missing-{identity}")
                assert denied.structuredContent["error"]["code"] == "VALIDATION_ERROR"
                cancelled = await transition(kind, identity, "cancel", f"cancel-{identity}", reason="Revisit scope")
                assert not cancelled.isError, cancelled.content
                assert cancelled.structuredContent["state"] == "cancelled"
                closed = await guide(kind, identity)
                assert closed["completion"] == {"state": "cancelled"}
                assert closed["next_actions"] == []
                draft = await transition(kind, identity, "reopen", f"reopen-{identity}")
                assert draft.structuredContent["state"] == "draft"

            await tool("pulse_relation_save", relation_type="corrects", operation="add", request_id="corrects",
                       source={"type": "bug", "id": "bug"}, target={"type": "task", "id": "task"},
                       expected_revision=1, scenario_ids=["scenario"])
            await move("card", "task", failure="criterion_pending")
            await move("card", "test", failure="scenario_not_run")
            await move("spec", "orphan", failure="criterion_unassigned")
            before = await guide("task", "task")
            blocking_progress = next(g for g in before["gates"] if g["id"] == "card.done.scope_progress")
            assert blocking_progress["origin"] == "lite_scope_progress"
            assert blocking_progress["configuration"] == {
                "implementation_results_required": True,
                "criterion_links_required": True,
                "scenario_results_required": True,
            }
            assert (blocking_progress["enabled"], blocking_progress["result"]) == (True, "fail")
            work_progress = await rest.get("/boards/work/specs/spec/scope-progress", params={"card_id": "task"})
            assert work_progress.status_code == 200, work_progress.text
            assert work_progress.json()["completion_gate"] == blocking_progress
            assert any(item["kind"] == "transition_blocked" and item["reason"].startswith("scope_progress_incomplete:")
                       for item in before["pending"])
            blocked = await transition("task", "task", "complete", "incomplete", before["transition_revision"])
            assert blocked.structuredContent["error"]["details"]["reason"] == "scope_progress_incomplete"
            held, concurrent_replay = await asyncio.gather(
                transition("task", "task", "block", "hold", before["transition_revision"]),
                transition("task", "task", "block", "hold", before["transition_revision"]),
            )
            assert concurrent_replay.structuredContent == held.structuredContent
            assert not held.isError, held.content
            assert held.structuredContent["state"] == "on_hold"
            held_progress = next(gate for gate in held.structuredContent["gates"] if gate["origin"] == "lite_scope_progress")
            assert held_progress["configuration"] == blocking_progress["configuration"]
            resumed = await transition("task", "task", "resume", "resume", held.structuredContent["revision"])
            assert not resumed.isError, resumed.content
            assert resumed.structuredContent["state"] == "in_progress"
            assert resumed.structuredContent["revision"] != before["transition_revision"]
            assert (await transition("task", "task", "block", "hold", before["transition_revision"])).structuredContent == held.structuredContent
            agents["work"] = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local", permissions=["board.read"],
            )
            denied_move = await transition("task", "task", "block", "hold", before["transition_revision"])
            assert denied_move.isError and denied_move.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            agents["work"] = original_actor
            reused = await transition("task", "task", "complete", "hold", before["transition_revision"])
            assert reused.structuredContent["error"]["details"]["reason"] == "request_id_reused"
            same_state_old_revision = await transition("task", "task", "block", "old-hold", before["transition_revision"])
            assert same_state_old_revision.structuredContent["error"]["details"]["reason"] == "transition_revision_changed"
            board_path = "/boards/advisory"
            scoped_path = f"{board_path}/specs/advisory-spec/scope-progress"
            for mode in ("blocking", "advisory"):
                patched = await rest.patch(board_path, json={"settings": {"missing_link_gate": mode}})
                assert patched.status_code == 200, patched.text
                saved = await rest.get(board_path, params={"compact": True})
                assert saved.status_code == 200, saved.text
                assert saved.json()["settings"]["missing_link_gate"] == mode

                preview = await rest.get(f"{board_path}/allowed-transitions", params={
                    "entity_type": "card", "entity_id": "unplanned",
                })
                assert preview.status_code == 200, preview.text
                native_preview = preview.json()
                done_edge = next(edge for edge in native_preview["allowed_transitions"] if edge["to_status"] == "done")
                next_work = await guide("task", "unplanned", "advisory")
                assert next_work["policy"]["missing_link_gate"] == mode
                done_gate = next(gate for gate in next_work["gates"] if gate["id"].startswith("card.done.")
                                 and gate["origin"] == native_preview["source"])
                assert done_gate["origin"] == native_preview["source"]
                assert done_gate["configuration"] == {
                    "registry_gate": done_edge["gate"],
                    "preconditions": done_edge["preconditions"],
                    "policy_compliance": done_edge["policy_compliance"],
                }
                native_card = await rest.get("/cards/unplanned")
                assert native_card.status_code == 200, native_card.text
                reference_context = native_card.json()["missing_link_context"]
                assert reference_context["finding_count"] == 1
                assert reference_context["would_block_done"] == (mode == "blocking")
                reference_gate = next(gate for gate in next_work["gates"] if gate["id"] == "card.done.missing_link_gate")
                assert reference_gate["origin"] == reference_context["authority"]
                assert reference_gate["configuration"] == {"mode": reference_context["mode"]}
                assert reference_gate["scope"] == {"type": "task", "id": "unplanned"}
                assert reference_gate["revision"] == next_work["revision"]
                assert reference_gate["enabled"] is reference_context["would_block_done"]
                assert reference_gate["result"] == ("fail" if mode == "blocking" else "skipped")
                assert "missing-test" not in reference_gate["evaluation_reason"]

                clean_spec = await guide("spec", "advisory-spec", "advisory")
                clean_gate = next(gate for gate in clean_spec["gates"] if gate["id"] == "spec.done.missing_link_gate")
                assert clean_gate["result"] == ("pass" if mode == "blocking" else "skipped")
                progress_gate = next(gate for gate in next_work["gates"] if gate["id"] == "card.done.scope_progress")
                assert progress_gate["origin"] == "lite_scope_progress"
                assert progress_gate["configuration"] == {
                    "implementation_results_required": False,
                    "criterion_links_required": mode == "blocking",
                    "scenario_results_required": False,
                }
                scoped_progress = await rest.get(scoped_path, params={"card_id": "unplanned"})
                assert scoped_progress.status_code == 200, scoped_progress.text
                assert scoped_progress.json()["completion_gate"] == progress_gate
                if mode == "blocking":
                    assert (progress_gate["enabled"], progress_gate["result"]) == (True, "fail")
                    assert done_edge["blocked_reason"].startswith("missing_links_open:")
                    assert done_gate["evaluation_reason"] == done_edge["blocked_reason"]
                    assert done_gate["result"] == "fail" and "transition:done" not in next_work["next_actions"]
                    denied = await rest.post("/cards/unplanned/move", json={"status": "done"})
                    assert denied.status_code == 409, denied.text
                    assert denied.json()["detail"]["code"] == "missing_links_open", denied.text
                    async with factory() as session:
                        unplanned = await session.get(Card, "unplanned")
                        assert unplanned.status == CardStatus.IN_PROGRESS
                        assert unplanned.linked_test_task_ids == ["missing-test"]
                else:
                    assert (progress_gate["enabled"], progress_gate["result"]) == (False, "skipped")
                    assert done_edge["blocked_reason"] is None
                    assert done_gate["result"] in {"pass", "skipped"}
                    actions = next_work["next_actions"]
                    assert actions[0] == "transition:done"
                    assert len(actions) == len(set(actions)) <= 3
                    advisory_item = next(item for item in next_work["pending"] if item["kind"] == "card_without_criteria")
                    assert not advisory_item["blocking"] and advisory_item["next_action"] in actions

            advisory_actor = agents["advisory"]
            agents["advisory"] = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="advisory", realm_id="local",
                permissions=[flag for flag in permissions if flag != "card.tests.read"],
            )
            redacted_guide = await guide("task", "unplanned", "advisory")
            assert all(gate["id"] != "card.done.missing_link_gate" for gate in redacted_guide["gates"])
            agents["advisory"] = advisory_actor

            validation_policy = await rest.patch(board_path, json={"settings": {"require_task_validation": True}})
            assert validation_policy.status_code == 200, validation_policy.text
            validation_guide = await guide("task", "unplanned", "advisory")
            validation_gate = next(gate for gate in validation_guide["gates"] if gate["id"] == "card.done.scope_progress")
            assert validation_gate["configuration"] == {
                "implementation_results_required": False,
                "criterion_links_required": False,
                "scenario_results_required": True,
            }
            assert (validation_gate["enabled"], validation_gate["result"]) == (True, "fail")
            scenario_progress = await rest.get(scoped_path, params={"card_id": "unplanned"})
            assert scenario_progress.status_code == 200, scenario_progress.text
            assert scenario_progress.json()["completion_gate"] == validation_gate
            assert scenario_progress.json()["snapshot_id"] != scoped_progress.json()["snapshot_id"]
            assert any(item["kind"] == "card_without_scenarios" and item["blocking"] for item in validation_guide["pending"])
            restored = await rest.patch(board_path, json={"settings": {"require_task_validation": False}})
            assert restored.status_code == 200, restored.text
            await move("card", "unplanned")

            report_guide = await guide("task", "task")
            report_arguments = {
                "board_id": "work", "card_id": "task", "request_id": "implementation",
                "expected_revision": report_guide["revision"], "expected_spec_revision": report_guide["spec_revision"],
                "criterion_results": [{"criterion_id": "result", "status": "done"}],
            }
            reported = await tool("pulse_report_progress", **report_arguments)
            reported_progress = next(gate for gate in reported["next"]["gates"] if gate["origin"] == "lite_scope_progress")
            assert reported_progress["configuration"] == blocking_progress["configuration"]
            assert any(gate["origin"] == "relational_source" for gate in reported["next"]["gates"])
            assert any(gate["origin"] == "relational_source" for gate in held.structuredContent["gates"])
            agents["work"] = ActorContext(
                "owner", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                permissions=[flag for flag in permissions if flag != "card.tests.read"],
            )
            denied_report_replay = await mcp.call_tool_mcp("pulse_report_progress", report_arguments)
            denied_hold_replay = await transition("task", "task", "block", "hold", before["transition_revision"])
            for denied_replay in (denied_report_replay, denied_hold_replay):
                assert denied_replay.isError
                assert denied_replay.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            agents["work"] = original_actor
            assert (await tool("pulse_report_progress", **report_arguments)) == reported
            await report("bug", "bug", "regression-only",
                         scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 1}])
            assert (await bug_completion_preview())["blocked_reason"].startswith("scope_progress_incomplete:")
            await move("card", "bug", failure="criterion_pending")
            await report("bug", "bug", "repair", criterion_results=[{"criterion_id": "repair", "status": "done"}])
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                await uow.begin_write()
                spec = await session.get(Spec, "spec")
                spec.test_scenarios = [{**scenario, "then": "It is saved with the new property"}]
                spec.version += 1
                await session.flush()
                await _record_subject(session, board="work", kind=PolicyEntityType.SPEC, identity="spec", change="scenario-edit")
                await uow.commit()

            ready_task = await guide("task", "planned-task")
            assert "transition:in_progress" in ready_task["next_actions"]
            assert ready_task["completion"] == {"state": "pending"}
            assert "report_scenario_result" not in ready_task["next_actions"]

            stale = await guide("test", "test")
            assert any(item["kind"] == "scenario_stale" and item["blocking"] for item in stale["pending"])
            await move("card", "test", failure="scenario_stale")
            await move("card", "task", failure="scenario_stale")
            await report("bug", "bug", "current-pass",
                         scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2}])
            await move("card", "task")
            await move("card", "test")
            assert (await bug_completion_preview())["blocked_reason"] is None
            bug_before = await guide("bug", "bug")
            assert "transition:done" in bug_before["next_actions"]
            assert bug_before["completion"] == {"state": "ready"}
            done_bug = await transition("bug", "bug", "complete", "done-bug", bug_before["transition_revision"])
            assert not done_bug.isError, done_bug.content
            assert done_bug.structuredContent["state"] == "done"
            bug_after = await guide("bug", "bug")
            assert bug_after["completion"] == {"state": "confirmed"}
            assert bug_after["phase"] == "closed"
            assert bug_after["pending"] == bug_after["next_actions"] == []
            assert (await transition("bug", "bug", "complete", "done-bug", bug_before["transition_revision"])).structuredContent == done_bug.structuredContent

            spec_before = await guide("spec", "spec")
            original_guide = lite_mcp_transition._guide

            async def malformed_output(*args, **kwargs):
                output = await original_guide(*args, **kwargs)
                return {**output, "gates": None}

            with monkeypatch.context() as context:
                context.setattr(lite_mcp_transition, "_guide", malformed_output)
                rejected = await transition("spec", "spec", "complete", "final-spec", spec_before["transition_revision"])
                assert rejected.isError
            async with factory() as session:
                assert (await session.get(Spec, "spec")).status == SpecStatus.IN_PROGRESS
                assert await session.get(LiteMutationReceiptRow, (
                    "work", "agent", "owner", "pulse_transition", "final-spec",
                )) is None
                assert not (await session.scalars(select(DomainEventRow.id).where(
                    DomainEventRow.event_type == "spec.moved",
                    DomainEventRow.payload_json["spec_id"].as_string() == "spec",
                ))).all()
            done_spec = await transition("spec", "spec", "complete", "final-spec", spec_before["transition_revision"])
            assert not done_spec.isError, done_spec.content
            assert done_spec.structuredContent["state"] == "done"
            assert done_spec.structuredContent["revision"] == (await guide("spec", "spec"))["transition_revision"]

        async with factory() as session:
            assert await session.scalar(select(CardDeliveryEvidenceRecordRow.id)) is None
            for identity in ("task", "test", "bug", "unplanned"):
                card = await session.get(Card, identity)
                assert card.status == CardStatus.DONE and not card.conclusions
            assert (await session.get(Spec, "orphan")).status == SpecStatus.IN_PROGRESS
    finally:
        await runtime.engine.dispose()
