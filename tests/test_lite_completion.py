import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace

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
from core.domain.execution_plan import resolve_spec_execution_plan
from core.models.schemas import SpecMove
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.realm import RealmScope
from core.ports.authentication import Principal
from core.ports.permission_policy import registered_permission_flags
from core.ports.relational_application import register_relational_application_adapter
from core.ports.test_evidence import register_test_evidence_write_verifier, register_test_verification_report_issuer
from core.ports.verification_currentness import register_verification_reservation_port
from core.services.checklist import ChecklistService
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_checklist import CommunitySqlAlchemyChecklist
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, CardDependency, CardDeliveryEvidenceRecordRow, DomainEventRow, Ideation, LiteMutationReceiptRow,
    Refinement, Spec, Story, Topic,
)
from pulse_lite.adapters.sqlalchemy_resource_gate_service import CommunitySqlAlchemyResourceGateAdapter
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.adapters.sqlalchemy_verification_currentness import CommunityVerificationReservationPort
from pulse_lite.adapters.test_evidence import (
    CommunityEvidenceLedger, CommunityTestEvidenceWriteVerifier, CommunityTestVerificationReportIssuer,
)
from pulse_lite.api import allowed_transitions as transitions_api
from pulse_lite.api import boards as boards_api
from pulse_lite.api import cards as cards_api, ideations as ideations_api, refinements as refinements_api, specs as specs_api
from pulse_lite.api import scope_progress as scope_progress_api
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_progress, lite_mcp_transition, lite_spec_knowledge_review
from pulse_lite.inbound.lite_mcp_planning import read_execution_planning, repair_arguments, validation_work
from pulse_lite.inbound.lite_mcp_validation import _lint
from pulse_lite.adapters.sqlalchemy_consolidation import CommunitySqlAlchemyConsolidationPersistence
from core.application.processors.deterministic_kg import DeterministicWorker, _spec_child_ref

from test_lite_mcp_spec_children import _draft_spec
from test_spec_planning_lint_parity import _record_lint, _validation_payload, decomposition_payload
from verification_report_fixtures import report as verification_report


async def _record_subject(session, *, board, kind, identity, change):
    key = f"completion-fixture:{identity}:{change}"
    await CommunitySqlAlchemySemanticGuidelineAssessment(session).record_semantic_subject_mutation(
        board_id=board, entity_type=kind, subject_id=identity, actor_id="owner", idempotency_key=key,
        request_digest=canonical_sha256({"fixture": key}), changed_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_validation_distinguishes_criterion_ownership_from_stale_requirement_contributions():
    tasks = ["task-engine", "task-interactions"]
    requirement = {
        "id": "tr-engine", "text": "Keep the engine sections independent.", "linked_task_ids": tasks,
        "verification": {"mode": "explicit", "required_profiles": ["technical"]},
        "implementation_plan": {"contributions": [{"card_id": tasks[0], "scope": "whole_requirement"}]},
    }
    criterion = {
        "id": "ac-sections", "text": "The engine exposes the sections independently.", "linked_task_ids": tasks,
        "verification_profile": "technical",
        "requirement_links": [{"requirement_type": "technical_requirement", "requirement_id": requirement["id"]}],
    }
    spec = SimpleNamespace(id="spec", board_id="work", version=5, **{field: [] for _, field in COLLECTIONS})
    spec.technical_requirements = [requirement]
    spec.acceptance_criteria = [criterion]
    spec.test_scenarios = []
    cards = [
        {"id": task, "board_id": "work", "spec_id": "spec", "card_type": "normal",
         "status": "not_started", "archived": False, "test_scenario_ids": []}
        for task in tasks
    ]

    async def read_plan(subject):
        return resolve_spec_execution_plan(spec=subject, cards=cards, admitted_methods=frozenset({"automated_test"}))

    async def work():
        plan = await read_execution_planning(spec, SimpleNamespace(read_execution_plan=read_plan), can_read=lambda _: True)
        return {item["action"]: item for item in validation_work(spec, [], plan.gaps, inputs=())}

    report = await work()
    owner = report["resolve_criterion_task_ownership"]
    assert "delivery_inventory_allocation_unresolved" in owner["reason_codes"]
    assert all(task in owner["instruction"] for task in tasks)
    assert owner["fields"] == ["patch.linked_task_ids"]
    assert repair_arguments(spec, owner)["criterion_id"] == criterion["id"]
    assert "link_criterion_to_task" not in report
    contribution = report["sync_requirement_contributions"]
    assert "implementation_contribution_links_changed" in contribution["reason_codes"]
    assert contribution["fields"] == ["patch.implementation_plan"]
    assert repair_arguments(spec, contribution)["requirement_id"] == requirement["id"]

    criterion["linked_task_ids"] = tasks[:1]
    requirement["implementation_plan"]["contributions"].append({
        "card_id": tasks[1], "scope": "selected_criteria", "criterion_ids": [criterion["id"]],
        "summary": "Implement the interaction boundary for the engine sections.",
    })
    repaired = await work()
    assert "resolve_criterion_task_ownership" not in repaired
    assert "sync_requirement_contributions" not in repaired

    criterion.pop("linked_task_ids")
    requirement["linked_task_ids"] = tasks[:1]
    requirement.pop("implementation_plan")
    verification = requirement.pop("verification")
    spec.test_scenarios = [{
        "id": "scenario-sections", "title": "Engine sections", "given": "The engine is loaded",
        "when": "A section is requested", "then": "The section is independent",
        "verification_method": "automated_test", "linked_criteria": [criterion["id"]],
    }]
    blocked = await work()
    assert "configure_requirement_verification" in blocked
    assert "link_criterion_to_task" not in blocked
    requirement["verification"] = verification
    assert "link_criterion_to_task" not in await work()


def test_lite_lint_recommends_one_correction_per_concrete_requirement_defect():
    spec = SimpleNamespace(
        id="spec-lint", board_id="work", version=1,
        functional_requirements=[{"id": "fr-marker", "text": "TODO: to be defined"}],
        acceptance_criteria=[{"id": "ac-wording", "text": "Use the rotation controls"}],
        technical_requirements=[{"id": "tr-empty", "text": ""}],
    )
    lint, actionable = _lint(spec, SimpleNamespace(settings={"lint_languages": ["en"]}))

    assert any(finding.anchor.anchor_ref == "ac-wording" for finding in lint.findings)
    assert any(finding.rule_code == "requirement_localized_placeholder" for finding in lint.findings)
    assert [finding["source_ref"] for finding in actionable] == [
        {"type": "technical_requirement", "id": "tr-empty"},
        {"type": "functional_requirement", "id": "fr-marker"},
    ]
    assert all(finding["title"] and finding["remediation"] for finding in actionable)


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
    ledger = CommunityEvidenceLedger(evidence_root=tmp_path / "test-evidence")
    register_verification_reservation_port(CommunityVerificationReservationPort(factory))
    register_test_evidence_write_verifier(CommunityTestEvidenceWriteVerifier(ledger=ledger))
    register_test_verification_report_issuer(CommunityTestVerificationReportIssuer(ledger=ledger))
    permissions = [
        "test_scenario.interact_in.draft", "test_scenario.interact_in.ready", "test_scenario.interact_in.passed",
        "board.read", "card.entity.read", "spec.entity.read", "card.entity.manage_dependencies",
        "card.entity.context_read", "card.tests.read", "spec.tests.read", "spec.rules.read", "kg.power.natural",
        "spec.contracts.read", "spec.integration_requirements.read", "spec.observability_requirements.read",
        "card.conclusion.read", "card.conclusion.write", "spec.tests.execute",
        "card.move.in_progress_to_validation", "card.move.validation_to_in_progress",
        "card.validation.submit", "card.validation.read",
        "card.move.in_progress_to_done", "spec.move.in_progress_to_done", "card.move.not_started_to_in_progress",
        "card.move.not_started_to_started", "card.move.started_to_in_progress",
        "card.move.in_progress_to_on_hold", "card.move.on_hold_to_in_progress", "spec.move.review_to_in_progress",
        "spec.move.draft_to_in_progress", "spec.move.draft_to_validated", "spec.move.validated_to_in_progress",
        "spec.validation.submit", "spec.evaluations.submit", "spec.validation.read", "spec.evaluations.read",
        "spec.quality.read", "spec.quality.assess", "spec.checklist.read",
        "spec.checklist.execute", "spec.entity.edit_fields",
        "spec.entity.manage_dependencies",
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
                "when": "It changes", "then": "It is saved", "linked_criteria": ["result"], "linked_task_ids": ["task"],
                "verification_method": "inspection"}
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
                }],
                acceptance_criteria=[{
                    "id": "ac-plan", "text": "The result is visible",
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
            assert start_edge["blocked_reason"].startswith("spec_validation_gate_required:")
            assert "validate_spec" in review_guide["next_actions"]
            assert planned_task["work"]["criteria"] == [{"id": "ac-plan", "text": "The result is visible", "status": "pending"}]
            assert [item["id"] for item in planned_task["work"]["scenarios"]] == ["scenario-plan"]

            missing_review = await transition("spec", "ready-to-start", "start", "start-without-review", revision)
            assert missing_review.isError
            assert missing_review.structuredContent["error"]["details"]["reason"] == "spec_validation_gate_required"

            async with factory.begin() as session:
                legacy_card = await session.get(Card, "planned-test")
                legacy_card.test_scenario_ids = []

            dashboard = await rest.post("/specs/ready-to-start/validation-report", json={"request_id": "dashboard-preview"})
            assert dashboard.status_code == 200, dashboard.text
            combined = dashboard.json()["validation_report"]
            assert combined == (await guide("spec", "ready-to-start"))["validation_report"]
            assert combined["review_required"]
            assert combined["assessment_required"]
            assert combined["submission"]["arguments"] == {
                "board_id": "work", "entity_ref": {"type": "spec", "id": "ready-to-start"},
                "action": "validate", "expected_revision": combined["transition_revision"],
                "validation": {"expected_planning_manifest": combined["planning_manifest"]},
            }
            assert {row["id"] for row in combined["review_scope"]["scenarios"]} == {"scenario-plan"}
            assert any(row["source_ref"]["type"] == "acceptance_criterion" and row["task_ids"]
                       for row in combined["review_scope"]["obligations"])
            assert "pending" not in combined
            assert {(item["kind"], tuple(item["fields"])) for item in combined["remaining_work"]} == {
                ("evidence", ("validation.findings",)), ("evidence", ("validation.qualitative_assessment",)),
            }
            checks = {item["key"]: item for item in combined["checks"]}
            assert checks["curated_checklist"]["mode"] == "off"
            assert checks["execution_plan"]["state"] == "ready"
            assert combined["requirement_lint"]["evaluated_rule_count"] > 0
            assert combined["requirement_lint"]["actionable_findings"] == []

            human = specs_api.RESTAdapterContract.actor("owner")
            quality = {
                dimension: {"score": 10 if dimension == "ambiguity" else 90,
                            "justification": "The saved result and its visibility are specified in the criterion and scenario."}
                for dimension in combined["qualitative_review"]["thresholds"]
            }
            async with factory() as session, CommunityUnitOfWork(session, actor=human) as uow:
                await uow.begin_write()
                with monkeypatch.context() as sandbox:
                    sandbox.setattr(uow, "commit", uow.prepare_mutation_result)
                    findings_only = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="findings-without-ratings", expected_revision=combined["transition_revision"],
                            validation={"expected_planning_manifest": combined["planning_manifest"], "findings": []},
                        ), user_id="owner", uow=uow,
                    )
                    assert findings_only["state"] == "draft"
                    assert findings_only["validation_report"]["assessment_required"]
                    ambiguous = {**quality, "ambiguity": {**quality["ambiguity"], "score": 45}}
                    failed = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="ratings-fail-ambiguity", expected_revision=findings_only["revision"],
                            validation={"expected_planning_manifest": findings_only["validation_report"]["planning_manifest"],
                                        "qualitative_assessment": ambiguous},
                        ), user_id="owner", uow=uow,
                    )
                    assert failed["state"] == "draft"
                    qualitative_review = failed["validation_report"]["qualitative_review"]
                    assert qualitative_review["outcome"] == "fail"
                    assert qualitative_review["failing_dimensions"] == ["ambiguity"]
                    dimensions = {row["dimension"]: row for row in qualitative_review["dimension_results"]}
                    assert set(dimensions) == set(quality)
                    assert dimensions["ambiguity"]["outcome"] == "fail"
                    assert dimensions["ambiguity"]["comparison"] == "maximum"
                    assert dimensions["ambiguity"]["justification"] == ambiguous["ambiguity"]["justification"]
                    assert "competing readings" in dimensions["ambiguity"]["remediation"]
                    assert dimensions["confidence"]["outcome"] == "pass"
                    assert dimensions["confidence"]["remediation"] is None
                    unconfigured = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="conclude-without-checklist", expected_revision=failed["revision"],
                            validation={"expected_planning_manifest": failed["validation_report"]["planning_manifest"],
                                        "qualitative_assessment": quality},
                        ), user_id="owner", uow=uow,
                    )
                assert unconfigured["state"] == "validated"
                preview = await specs_api.run_spec_validation(
                    "ready-to-start", specs_api.SpecValidationReportRequest(request_id="read-post-validation"),
                    user_id="owner", uow=uow,
                )
                post_validation = preview["validation_report"]
                checks = {check["key"]: check for check in post_validation["checks"]}
                assert checks["spec_review"]["native_result"] == "review_recorded"
                assert checks["curated_checklist"]["mode"] == "off"
                assert post_validation["qualitative_review"]["dimensions"] == quality
                assert post_validation["qualitative_review"]["outcome"] == "pass"
                assert {row["outcome"] for row in post_validation["qualitative_review"]["dimension_results"]} == {"pass"}
                assert post_validation["requirement_lint"]["evaluated_rule_count"] > 0
                cycle = await uow.spec_validation_cycle(
                    subject=await session.get(Spec, "ready-to-start"), can=lambda _: True, include_planning=True,
                )
                assert cycle.validation_summary.verdict == "validated"
                await uow.rollback()

            async with factory() as session, CommunityUnitOfWork(session, actor=human) as uow:
                await uow.begin_write()
                prior = await session.get(Spec, "orphan")
                prior_decision = {"id": "prior-choice", "title": "Prior approach", "rationale": "The older constraint applied."}
                prior.decisions = [prior_decision]
                current = await session.get(Spec, "ready-to-start")
                current.decisions = [{
                    "id": "new-choice", "title": "Current approach", "rationale": "Apply the current constraint.",
                    "verification": {"obligation_refs": ["fr:fr-plan"]},
                }]
                prior_ref = _spec_child_ref(prior.id, "decision", prior_decision)
                await uow.prepare_mutation_result()

                async def graph_candidates(*args, **kwargs):
                    spec = await session.get(Spec, "ready-to-start")
                    return [(spec.decisions[0], "contradiction", ("old", "Prior approach", "", prior_ref))]

                with monkeypatch.context() as sandbox:
                    sandbox.setattr(lite_spec_knowledge_review, "_run_board_query", graph_candidates)
                    sandbox.setattr(uow, "commit", uow.prepare_mutation_result)
                    outcome = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(request_id="knowledge-preview"),
                        user_id="owner", uow=uow,
                    )
                    knowledge_report = outcome["validation_report"]
                    finding, = knowledge_report["knowledge_review"]["findings"]
                    assert finding["kind"] == "contradiction" and finding["prior"]["source_ref"] == prior_ref
                    assert any(item["action"] == "resolve_knowledge_finding" for item in knowledge_report["remaining_work"])
                    fixed = await specs_api.run_spec_validation(
                        "ready-to-start", specs_api.SpecValidationReportRequest(
                            request_id="guided-knowledge-resolution", expected_revision=outcome["revision"],
                            validation={
                                "expected_planning_manifest": knowledge_report["planning_manifest"], "findings": [],
                                "qualitative_assessment": quality,
                                "knowledge_resolutions": [{"finding_id": finding["id"], "action": "supersede",
                                                           "rationale": "The existing constraint was removed."}],
                            },
                        ), user_id="owner", uow=uow,
                    )
                    assert fixed["state"] == "validated"
                    assert fixed["validation_report"]["knowledge_review"]["findings"][0]["resolution"]["action"] == "supersede"
                    snapshot = await CommunitySqlAlchemyConsolidationPersistence().load_projection_inputs(
                        session, board_id="work", artifact_type="spec", artifact_id="ready-to-start",
                    )
                    assert snapshot.spec_knowledge_relations == (
                        (finding["decision_id"], prior_ref, "supersede", "The existing constraint was removed."),
                    )
                    artifact = await session.get(Spec, "ready-to-start")
                    worker = DeterministicWorker().process_spec({
                        "id": artifact.id, "title": artifact.title, "decisions": artifact.decisions,
                        "knowledge_relations": snapshot.spec_knowledge_relations,
                    })
                    assert any(edge.edge_type == "supersedes" and edge.to_candidate_id == f"kgref:Decision:{prior_ref}"
                               for edge in worker.edges)
                    coexistence = DeterministicWorker().process_spec({
                        "id": artifact.id, "title": artifact.title, "decisions": artifact.decisions,
                        "knowledge_relations": [(finding["decision_id"], prior_ref, "coexist", "Different deployment contexts.")],
                    })
                    note, = [node for node in coexistence.nodes if node.title == "Decision coexistence"]
                    related = [edge for edge in coexistence.edges if edge.to_candidate_id == note.candidate_id]
                    assert len(related) == 2 and {edge.edge_type for edge in related} == {"relates_to"}
                await uow.rollback()

            async with factory() as session, CommunityUnitOfWork(session, actor=human) as uow:
                await uow.begin_write()
                adapter = CommunitySqlAlchemyChecklist(session)
                binding = ChecklistService().prepare_binding(
                    board_id="work", mode=ChecklistMode.BLOCKING, current_binding=None,
                )
                await ChecklistService().apply_binding(binding, previous_binding=None, persistence=adapter)

                async def validate(request_id, prior=None, **fields):
                    report = prior["validation_report"] if prior else None
                    args = {} if report is None else {
                        "expected_revision": prior["revision"],
                        "validation": {"expected_planning_manifest": report["planning_manifest"], **fields},
                    }
                    with monkeypatch.context() as sandbox:
                        sandbox.setattr(uow, "commit", uow.prepare_mutation_result)
                        return await specs_api.run_spec_validation(
                            "ready-to-start", specs_api.SpecValidationReportRequest(request_id=request_id, **args),
                            user_id="owner", uow=uow,
                        )

                preview = await validate("pending-checklist")
                checklist_preview = preview["validation_report"]
                assert {item["item_id"] for item in checklist_preview["checklist_items"]} == set(SPECIFY_CHECKLIST_ITEM_IDS)
                for item in checklist_preview["checklist_items"]:
                    assert item["allowed_outcomes"] == ["pass", "fail"] + (["not_applicable"] if item["allow_na"] else [])
                action = next(row for row in checklist_preview["remaining_work"] if row["check"] == "curated_checklist")
                assert action["fields"] == ["validation.checklist"]
                assert "checklist_items" in action["instruction"] and "anchor" in action["instruction"]
                finding = {
                    "detail": "The test never checks that the result is visible.",
                    "remediation": "Assert the visibility after opening the saved value.",
                    "severity": "blocking", "source_ref": {"type": "scenario", "id": "scenario-plan"},
                }
                blocked = await validate("save-review-first", preview, findings=[finding])
                assert blocked["state"] == "draft"
                assert blocked["revision"] != preview["revision"]
                assert (blocked["validation_report"]["planning_manifest"]["subject_revision"] >
                        preview["validation_report"]["planning_manifest"]["subject_revision"])
                fresh = await validate("read-recorded-review")
                assert fresh["validation_report"]["review_findings"] == [finding]
                assert not fresh["validation_report"]["review_required"]

                checklist = [
                    {"item_id": item["item_id"], "outcome": item["allowed_outcomes"][0],
                     "anchor": f"spec://ready-to-start/{item['item_id']}"}
                    for item in fresh["validation_report"]["checklist_items"]
                ]
                cleared = await validate("complete-checklist", fresh, checklist=checklist)
                assert cleared["state"] == "draft"
                assert any(item["instruction"] == finding["remediation"]
                           for item in cleared["validation_report"]["remaining_work"])
                finalized = await validate("complete-review", cleared, findings=[], qualitative_assessment=quality)
                assert finalized["state"] == "validated", finalized
                assert finalized["validation_report"]["remaining_work"] == []
                started = await uow.services.specs.move_spec(
                    "ready-to-start", "owner", SpecMove(status=SpecStatus.IN_PROGRESS),
                )
                assert started.status == SpecStatus.IN_PROGRESS
                await uow.rollback()

            async with factory.begin() as session:
                adapter = CommunitySqlAlchemyChecklist(session)
                binding = ChecklistService().prepare_binding(board_id="work", mode=ChecklistMode.OFF, current_binding=None)
                await ChecklistService().apply_binding(binding, previous_binding=None, persistence=adapter)
                board = await session.get(Board, "work")
                board.settings = {**board.settings, "require_spec_validation": True}
            evaluations = await tool("pulse_read", target_type="spec", target_id="ready-to-start", profile="evaluations")
            review = await transition("spec", "ready-to-start", "submit_evaluation", "author-evaluation",
                                      evaluations["revision"], evaluation=decomposition_payload())
            assert not review.isError, review.content
            author_evaluation = review.structuredContent["spec_evaluation"]["evaluation"]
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

            async with factory.begin() as session:
                predecessor = _draft_spec(agents["work"], "spec-predecessor")
                predecessor.status = SpecStatus.IN_PROGRESS
                session.add(predecessor)
            draft = await guide("spec", "ready-to-start")
            await tool(
                "pulse_relation_save", relation_type="precedes", operation="add", request_id="spec-precedence",
                source={"type": "spec", "id": "spec-predecessor"}, target={"type": "spec", "id": "ready-to-start"},
                expected_revision=draft["spec_revision"], expected_edition=draft["spec_edition"],
            )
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
            waiting_spec = await guide("spec", "ready-to-start")
            assert waiting_spec["lifecycle"] == "validated"
            assert "start_execution" not in waiting_spec
            assert waiting_spec["next_step"]["state"] == "blocked"
            assert any(row["reason"].startswith("spec_dependencies_incomplete:") for row in waiting_spec["pending"])
            async with factory.begin() as session:
                (await session.get(Spec, "spec-predecessor")).status = SpecStatus.DONE
            validated_guide = await guide("spec", "ready-to-start")
            assert validated_guide["lifecycle"] == "validated"
            assert validated_guide["phase"] == "planning"
            assert validated_guide["next_step"]["arguments"]["action"] == "start"
            assert validated_guide["start_execution"]["arguments"] == {
                "board_id": "work", "entity_ref": {"type": "spec", "id": "ready-to-start"},
                "action": "start", "expected_revision": validated_guide["transition_revision"],
            }
            planned = await transition("spec", "ready-to-start", "start", "start-from-review")
            assert not planned.isError, planned.content
            assert planned.structuredContent["state"] == "in_progress"
            next_spec = await guide("spec", "ready-to-start")
            assert planned.structuredContent["revision"] == next_spec["transition_revision"]
            assert next_spec["next_work"]["target"] == {"type": "task", "id": "planned-task"}
            assert next_spec["next_work"]["action"] == "start"
            assert next_spec["next_step"]["tool"] == "pulse_next"
            assert next_spec["next_step"]["arguments"]["target_id"] == "planned-task"
            assert next_spec["next_work"]["next_step"]["arguments"]["action"] == "start"
            assert [scenario["id"] for scenario in next_spec["next_work"]["scenarios"]] == ["scenario-plan"]
            async with factory.begin() as session:
                session.add(CardDependency(id="verify-order", card_id="planned-task", depends_on_id="task"))
            runner = {
                "runner_ref": "product-project", "source_ref": "external:product",
                "test_selector": "tests/pulse/ready-to-start/test_scenarios.py::PulseScenarios.test_scenario_plan",
            }

            async def project_runner(board_id, spec_id, scenario_ids, actor):
                return ({"scenario-plan": [runner]} if "scenario-plan" in scenario_ids else {}), False

            with monkeypatch.context() as sandbox:
                sandbox.setattr(lite_mcp_progress, "_external_runners", project_runner)
                waiting_task = await guide("task", "planned-task")
                assert waiting_task["next_step"]["state"] == "blocked"
                assert waiting_task["work"]["prerequisites"] == [
                    {"id": "task", "title": "Implement", "status": "in_progress"},
                ]
                assert waiting_task["work"]["scenarios"][0]["external_runners"] == [runner]
                blocked_work = await guide("spec", "ready-to-start")
                assert "next_work" not in blocked_work
                assert blocked_work["work_blockers"]
                assert blocked_work["next_step"]["state"] == "blocked"
                async with factory.begin() as session:
                    (await session.get(Card, "task")).status = CardStatus.DONE

                ready_task = await guide("task", "planned-task")
                next_work = (await guide("spec", "ready-to-start"))["next_work"]
                assert next_work["target"] == ready_task["target"]
                assert next_work["prerequisites"][0]["status"] == "done"
                assert next_work["scenarios"][0]["external_runners"] == [runner]
                start = ready_task["next_step"]
                assert next_work["next_step"] == start
                assert start["tool"] == "pulse_transition" and start["arguments"]["action"] == "start"
                assert start["arguments"]["expected_revision"] == ready_task["transition_revision"]
            async with factory.begin() as session:
                (await session.get(Card, "task")).status = CardStatus.IN_PROGRESS
                await session.delete(await session.get(CardDependency, "verify-order"))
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
                board.settings = {
                    **board.settings, "require_spec_validation": False, "auto_validate": True,
                    "require_task_validation": False,
                }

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
            pause_blocked = await transition("task", "task", "block", "missing-checkpoint", before["transition_revision"])
            assert pause_blocked.isError
            assert pause_blocked.structuredContent["error"]["details"]["reason"] == "card_checkpoint_required"
            assert before["work"]["reporting"]["arguments"]["expected_revision"] == before["revision"]
            assert "finalization" not in before["work"]["reporting"]
            premature_review = await transition("task", "task", "validate", "validation-before-verification",
                report={"conclusion": "Implementation is still being verified.", "completeness": 50,
                        "completeness_justification": "Only part of the work is ready.",
                        "drift": 0, "drift_justification": "The plan is unchanged."})
            assert premature_review.isError
            assert premature_review.structuredContent["error"]["details"]["reason"] == "scope_progress_incomplete"
            checkpoint = {
                "material_change": "unknown",
                "source_state": {"workspace_state": "dirty", "recoverability": "external_workspace"},
                "impact_delta": {"files": [{"repo": "community", "path": "src/save.py",
                                            "change_kind": "modified", "note": "Implement save"}]},
                "remaining": "Resume in save-worktree and run the inspection.",
            }
            saved = await report("task", "task", "first-checkpoint", summary="Added save validation.", checkpoint=checkpoint)
            checkpoint_id = saved["committed_results"]["checkpoint_id"]
            assert saved["next"]["work"]["resume"]["latest_checkpoint"]["id"] == checkpoint_id
            before = saved["next"]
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
            resumed_work = (await guide("task", "task"))["work"]
            assert resumed_work["resume"]["latest_checkpoint"]["remaining"] == checkpoint["remaining"]
            assert resumed_work["resume"]["accumulated_impact"]["files"][0]["path"] == "src/save.py"
            checkpoint_view = await rest.get("/boards/work/specs/spec/scope-progress", params={"card_id": "task"})
            assert checkpoint_view.json()["latest_checkpoint"]["id"] == checkpoint_id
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
            assert "confirm lifecycle=in_progress before implementing" in ready_task["work"]["reporting"]["implementation"]
            premature = await mcp.call_tool_mcp("pulse_report_progress", {
                "board_id": "work", "card_id": "planned-task", "request_id": "before-start",
                "expected_revision": ready_task["revision"], "expected_spec_revision": ready_task["spec_revision"],
                "summary": "Initial implementation.", "criterion_results": [{"criterion_id": "ac-plan", "status": "done"}],
            })
            assert premature.isError
            assert premature.structuredContent["error"]["details"]["reason"] == "progress_requires_active_task"
            still_ready = await guide("task", "planned-task")
            assert still_ready["revision"] == ready_task["revision"]
            assert still_ready["metrics"]["implementation"]["completed"] == 0
            start = still_ready["next_step"]
            assert start["tool"] == "pulse_transition"
            started_task = await mcp.call_tool_mcp(start["tool"], {
                **start["arguments"], "request_id": "start-before-implementation",
            })
            assert not started_task.isError, started_task.structuredContent
            assert (await guide("task", "planned-task"))["lifecycle"] == "in_progress"

            stale = await guide("test", "test")
            assert any(item["kind"] == "scenario_stale" and item["blocking"] for item in stale["pending"])
            await move("card", "test", failure="scenario_stale")
            await move("card", "task", failure="scenario_stale")
            await report("bug", "bug", "current-pass",
                         scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2}])
            await move("card", "task", failure="scenario_evidence_required")
            without_proof = await rest.get("/boards/work/specs/spec/scope-progress", params={"card_id": "task"})
            assert without_proof.json()["validation"]["completed"] == 1
            assert without_proof.json()["verified"]["completed"] == 0
            await report("bug", "bug", "repair-checkpoint", summary="Corrected save behavior.", checkpoint=checkpoint)
            proof = verification_report()
            proof["observed_at"] = datetime.now(timezone.utc).isoformat()
            proof["observations"][0]["criterion_id"] = "result"
            verified = await report("bug", "bug", "verify-current-pass",
                scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2,
                                   "verification": {"report": proof}}])
            evidence_id = verified["committed_results"]["scenarios"][0]["verification_id"]
            assert verified["committed_results"]["scenarios"][0]["verification_status"] == "passed"
            assert verified["next"]["metrics"]["verified"]["completed"] == 1
            assert verified["next"]["work"]["scenarios"][0]["verification_id"] == evidence_id
            with_proof = await rest.get("/boards/work/specs/spec/scope-progress", params={"card_id": "task"})
            assert with_proof.json()["verified"]["completed"] == 1
            board_progress = await rest.get("/boards/work/specs/spec/scope-progress",
                                            params={"include_card_implementation": True, "limit": 1})
            assert board_progress.status_code == 200, board_progress.text
            assert board_progress.json()["card_verification"]["task"] == with_proof.json()["verified"]
            assert next(item for item in with_proof.json()["items"] if item["id"] == "scenario")["verification_id"] == evidence_id
            changed_file = {"repo": "external:pilot-game", "path": "src/game.js", "change_kind": "modified"}
            await report("task", "task", "later-change", summary="Adjusted validation message.", checkpoint={
                **checkpoint, "impact_delta": {"files": [changed_file]},
            })
            await move("card", "task", failure="scenario_evidence_required")
            later = await guide("task", "task")
            assert later["metrics"]["verified"]["completed"] == 0
            assert later["work"]["scenarios"][0]["verification_status"] == "stale"
            stale_pending = next(item for item in later["pending"] if item["kind"] == "scenario_evidence_required")
            assert proof["observed_at"] in stale_pending["reason"]
            assert "material checkpoint" in stale_pending["reason"]
            stale_proof = {**proof, "report_id": "resubmit-before-change"}
            stale_receipt = await report("bug", "bug", "resubmit-old-observation",
                scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2,
                                   "verification": {"report": stale_proof}}])
            assert stale_receipt["committed_results"]["scenarios"][0]["verification_status"] == "stale"
            assert stale_receipt["next"]["metrics"]["verified"]["completed"] == 0
            proof["report_id"] = "report-after-change"
            proof["observed_at"] = datetime.now(timezone.utc).isoformat()
            reread = await report("bug", "bug", "reverify-current-pass",
                scenario_results=[{"scenario_id": "scenario", "status": "passed", "validated_revision": 2,
                                   "verification": {"report": proof}}])
            assert reread["next"]["metrics"]["verified"]["completed"] == 1
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                await uow.begin_write()
                spec = await session.get(Spec, "spec")
                original_required = spec.require_task_validation
                board = await session.get(Board, "work")
                original_settings = board.settings
                board.settings = {**original_settings, "impact_evidence_mode": "require"}
                spec.require_task_validation = True
                spec.validation_min_completeness = 90
                await uow.commit()
            handoff_report = {"conclusion": "Implemented and verified the current behavior.",
                              "completeness": 75, "completeness_justification": "Some work remains.",
                              "drift": 0, "drift_justification": "Followed the plan."}
            handoff_guide = await guide("task", "task")
            assert "transition:validation" in handoff_guide["next_actions"]
            assert "transition:done" not in handoff_guide["next_actions"]
            handoff = handoff_guide["work"]["reporting"]["finalization"]
            assert handoff["arguments"]["action"] == "validate"
            assert handoff["thresholds"]["min_completeness"] == 90
            assert handoff["impact"] == {"required": True, "source": "checkpoint"}
            assert changed_file["repo"] in {
                row["repo"] for row in handoff_guide["work"]["resume"]["accumulated_impact"]["files"]
            }
            direct_done = await transition("task", "task", "complete", "bypass-review", report={
                **handoff_report, "completeness": 100, "completeness_justification": "All applicable work is complete.",
            })
            assert direct_done.isError
            assert direct_done.structuredContent["error"]["details"]["reason"] == "task_validation_required"
            too_low = await transition("task", "task", "validate", "low-score", report=handoff_report)
            assert too_low.isError
            assert too_low.structuredContent["error"]["details"]["reason"] == "task_handoff_scores_outside_policy"
            assert (await guide("task", "task"))["lifecycle"] == "in_progress"
            accepted = await transition("task", "task", "validate", "verified-handoff",
                report={**handoff_report, "completeness": 100, "completeness_justification": "Verified the planned work."})
            assert not accepted.isError, accepted.content
            in_review = await guide("task", "task")
            assert in_review["lifecycle"] == "validation"
            assert "transition:review_task" in in_review["next_actions"]
            assert in_review["next_step"]["arguments"]["action"] == "review_task"
            assert in_review["next_step"]["required_fields"] == ["request_id", "task_validation"]
            async with factory() as session:
                card = await session.get(Card, "task")
                assert changed_file in card.conclusions[-1]["impact_evidence"]["files"]
            assert "transition:in_progress" not in in_review["next_actions"]
            assert in_review["metrics"]["verified"]["completed"] == 1
            assessment = {
                "confidence": 100, "confidence_justification": "I checked the current implementation and results.",
                "estimated_completeness": 100, "completeness_justification": "All applicable criteria have implementation and verification.",
                "estimated_drift": 0, "drift_justification": "The verified implementation matches the planned behavior.",
                "general_justification": "The criterion and every linked scenario have current passing proof.",
                "recommendation": "approve",
            }
            reviewed = await transition("task", "task", "review_task", "review-current-task",
                                        in_review["transition_revision"], task_validation=assessment)
            assert not reviewed.isError, reviewed.content
            assert reviewed.structuredContent["state"] == "done"
            assert reviewed.structuredContent["task_review"]["outcome"] == "success"
            assert (await transition("task", "task", "review_task", "review-current-task",
                in_review["transition_revision"], task_validation=assessment)).structuredContent == reviewed.structuredContent
            async with factory() as session, CommunityUnitOfWork(session, actor=agents["work"]) as uow:
                await uow.begin_write()
                spec = await session.get(Spec, "spec")
                spec.require_task_validation = original_required
                spec.validation_min_completeness = None
                board = await session.get(Board, "work")
                board.settings = original_settings
                await uow.commit()
            await move("card", "test")
            assert (await bug_completion_preview())["blocked_reason"] is None
            bug_before = await guide("bug", "bug")
            assert "transition:done" in bug_before["next_actions"]
            assert bug_before["completion"] == {"state": "ready"}
            final = bug_before["work"]["reporting"]["finalization"]
            assert final["arguments"] == {"board_id": "work", "entity_ref": {"type": "bug", "id": "bug"},
                                          "action": "complete", "expected_revision": bug_before["transition_revision"]}
            incomplete_report = await transition("bug", "bug", "complete", "missing-final-report", bug_before["transition_revision"])
            assert incomplete_report.isError
            detail = incomplete_report.structuredContent["error"]["details"]
            assert detail["reason"] == "card_completion_report_required"
            assert set(detail["missing_fields"]) == set(final["report_fields"])
            score_report = {"conclusion": "Adjusted save validation and reverified the saved item.",
                            "completeness": 100, "completeness_justification": "Both save criteria are satisfied.",
                            "drift": 0, "drift_justification": "The change stayed within the original save flow."}
            done_bug = await transition("bug", "bug", "complete", "done-bug", bug_before["transition_revision"],
                                        report=score_report)
            assert not done_bug.isError, done_bug.content
            assert done_bug.structuredContent["state"] == "done"
            bug_after = await guide("bug", "bug")
            assert bug_after["completion"] == {"state": "confirmed"}
            assert bug_after["phase"] == "closed"
            assert bug_after["work"]["completion_report"]["completeness"] == 100
            assert bug_after["work"]["completion_report"]["drift"] == 0
            bug_progress = await rest.get("/boards/work/specs/spec/scope-progress", params={"card_id": "bug"})
            assert bug_progress.json()["latest_completion_report"] == bug_after["work"]["completion_report"]
            assert bug_after["pending"] == bug_after["next_actions"] == []
            assert (await transition("bug", "bug", "complete", "done-bug", bug_before["transition_revision"],
                                     report=score_report)).structuredContent == done_bug.structuredContent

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
            def reject_legacy_cognitive_gate(*args, **kwargs):
                raise AssertionError("Lite completion must not ask the agent to settle the old queue")

            from core.services import main as native_services

            with monkeypatch.context() as context:
                context.setattr(native_services, "_evaluate_cognitive_closeout_or_raise", reject_legacy_cognitive_gate)
                done_spec = await transition("spec", "spec", "complete", "final-spec", spec_before["transition_revision"])
            assert not done_spec.isError, done_spec.content
            assert done_spec.structuredContent["state"] == "done"
            assert done_spec.structuredContent["revision"] == (await guide("spec", "spec"))["transition_revision"]

        async with factory() as session:
            assert set(await session.scalars(select(CardDeliveryEvidenceRecordRow.id))) >= {checkpoint_id}
            for identity in ("task", "test", "bug", "unplanned"):
                card = await session.get(Card, identity)
                assert card.status == CardStatus.DONE
                if identity == "bug":
                    assert card.conclusions[-1]["completeness"] == 100
                    assert card.conclusions[-1]["drift"] == 0
                elif identity == "task":
                    assert [entry["source"] for entry in card.conclusions] == ["move_to_validation"]
                    assert len(card.validations) == 1
                else:
                    assert not card.conclusions
            assert (await session.get(Spec, "orphan")).status == SpecStatus.IN_PROGRESS
    finally:
        await runtime.engine.dispose()
