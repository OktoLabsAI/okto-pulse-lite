"""Native structured Spec writes over the packaged REST routes."""

import asyncio
import hashlib
import json
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.domain.enums import IdeationStatus, RefinementStatus, SpecStatus
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.quality_assessment import register_quality_assessment_preflight_reader
from pulse_lite.adapters.mcp_auth import CommunityMcpAuthenticator
from pulse_lite.adapters.sqlalchemy_models import (
    Agent, AgentBoard, Board, Ideation, IdeationQAItem, QualityAssessmentReceiptRow, QualityFindingRow,
    QualityProposedQuestionRow, Refinement, RefinementQAItem, Spec,
)
from pulse_lite.adapters.sqlalchemy_quality_assessment import CommunitySqlAlchemyQualityAssessmentPreflightReader
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.specs import router

from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports


@pytest.mark.asyncio
@pytest.mark.parametrize("subject_type", ["ideation", "refinement"])
async def test_ambiguity_assessment_replays_and_materializes_questions_once(validation_transports, subject_type):
    _, rest, actor, sessions, _ = validation_transports
    register_quality_assessment_preflight_reader(CommunitySqlAlchemyQualityAssessmentPreflightReader(sessions))
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        db.add(Ideation(
            id="assess-ideation", board_id="work", title="Clarify delivery", created_by=actor.actor_id,
            status=IdeationStatus.EVALUATING, edition=2, version=3,
        ))
        await db.flush()
        db.add(Refinement(
            id="assess-refinement", ideation_id="assess-ideation", board_id="work",
            title="Clarify delivery details", created_by=actor.actor_id,
            status=RefinementStatus.REVIEW, edition=2, version=3,
        ))
    subject_id = f"assess-{subject_type}"
    plural = {"ideation": "ideations", "refinement": "refinements"}[subject_type]
    path = f"/api/v1/{plural}/{subject_id}/quality-assessments"
    fence = {
        "idempotency_key": "ambiguity-first", "expected_subject_version": 3,
        "expected_subject_edition": 2, "expected_head_revision": 0,
    }
    finding = {
        "finding_key": "visible-state", "category_code": "functional_scope_behavior",
        "severity": "high", "confidence": 0.9, "deterministic": False, "title": "Clarify the visible state",
        "detail": "Name the visible state after opening the item.",
        "anchor": {"anchor_type": "whole_artifact"},
    }
    question = {
        "client_key": "q-visible", "question": "Which state is shown?",
        "question_type": "open", "finding_keys": [finding["finding_key"]],
    }
    assessment = {
        "score": 2, "summary": "One behavior remains unclear.",
        "findings": [finding], "proposed_questions": [question],
    }
    payload = {"assessment_kind": "ambiguity", **fence, "assessment": assessment}
    response = await rest.post(path, json=payload)
    assert response.status_code == 201, response.text
    receipt = response.json()
    assert receipt == {"result_id": receipt["result_id"], "subject_edition": 2, "status": "accepted"}
    native = json.loads(await native_mcp.okto_pulse_record_ambiguity_assessment.fn(
        board_id="work", subject_type=subject_type, subject_id=subject_id, **fence, **assessment,
    ))
    assert native == {"outcome": "success", "data": receipt}, native
    repeat = await rest.post(path, json=payload)
    assert repeat.status_code == 201 and repeat.json() == receipt
    for changed_fields in ({"score": 3}, {"findings": [{**finding, "detail": "A different finding."}]}):
        changed = await rest.post(path, json={**payload, "assessment": {**assessment, **changed_fields}})
        assert changed.status_code == 409
        assert changed.json()["detail"]["details"]["reason_code"] == "assessment_idempotency_conflict"
    stale = await rest.post(path, json={**payload, "idempotency_key": "ambiguity-stale"})
    assert stale.status_code == 409
    assert stale.json()["detail"]["details"]["reason_code"] == "assessment_subject_version_conflict"
    subject = await rest.get(path.removesuffix("/quality-assessments"))
    assert subject.status_code == 200, subject.text
    stale_head = await rest.post(path, json={
        **payload, "idempotency_key": "ambiguity-stale-head", "expected_subject_version": subject.json()["version"],
    })
    assert stale_head.status_code == 409
    assert stale_head.json()["detail"]["details"]["reason_code"] == "assessment_head_revision_conflict"

    async with sessions() as db:
        db.info["realm_scope"] = RealmScope.local()
        row, = (await db.scalars(select(QualityAssessmentReceiptRow).where(
            QualityAssessmentReceiptRow.subject_id == subject_id,
        ))).all()
        assert row.id == receipt["result_id"] and row.created_by == actor.actor_id
        proposal, = (await db.scalars(select(QualityProposedQuestionRow).where(
            QualityProposedQuestionRow.receipt_id == row.id,
        ))).all()
        qa_model = IdeationQAItem if subject_type == "ideation" else RefinementQAItem
        materialized, = (await db.scalars(select(qa_model))).all()
        assert materialized.id == proposal.qa_id
        assert materialized.question == proposal.question == question["question"]
        assert materialized.asked_by == actor.actor_id and materialized.answer is None


@pytest.mark.asyncio
async def test_lite_agent_records_current_ideation_ambiguity_and_completes(validation_transports):
    mcp, rest, actor, sessions, _ = validation_transports
    subject_id = "lite-ambiguity"
    owner = actor.actor_id
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        board = await db.get(Board, "work")
        board.settings = {**board.settings, "require_ideation_ambiguity_gate": True, "max_ideation_ambiguity": 1}
        db.add(Agent(
            id="lite-assessor", name="Local Agent", api_key="fixture",
            api_key_hash=hashlib.sha256(b"assessment-fixture").hexdigest(), created_by=owner,
        ))
        db.add(Ideation(
            id=subject_id, board_id="work", title="Confirm retry behavior", created_by=owner,
            status=IdeationStatus.DRAFT, edition=1, version=1,
        ))
        await db.flush()
        db.add(AgentBoard(agent_id="lite-assessor", board_id="work", granted_by=owner))
    actor.actor_id = "lite-assessor"

    async def next_step():
        reply = await mcp.call_tool_mcp("pulse_next", {
            "board_id": "work", "target_type": "ideation", "target_id": subject_id,
        })
        assert not reply.isError, reply.content
        return reply.structuredContent

    async def transition(action, revision, key, **fields):
        return await mcp.call_tool_mcp("pulse_transition", {
            "board_id": "work", "entity_ref": {"type": "ideation", "id": subject_id},
            "action": action, "expected_revision": revision, "request_id": key, **fields,
        })

    path = f"/api/v1/ideations/{subject_id}/qa"
    question = await rest.post(path, json={
        "question": "When should retry run?", "question_type": "choice", "allow_free_text": True,
        "choices": [{"id": "delay", "label": "After a delay", "recommended": True},
                    {"id": "now", "label": "Immediately"}],
    })
    assert question.status_code == 201, question.text
    question_step = (await next_step())["next_step"]
    assert question_step["tool"] == "pulse_read" and question_step["arguments"]["profile"] == "questions"
    answer = await rest.post(path + f"/{question.json()['id']}/answer", json={
        "selected": ["delay"], "answer": "Use a 2 second delay.",
    })
    assert answer.status_code == 200, answer.text
    draft = await next_step()
    evaluate = draft["next_transition"]
    assert evaluate["arguments"]["action"] == "evaluate"
    evaluating = await mcp.call_tool_mcp(evaluate["tool"], {
        **evaluate["arguments"], "request_id": "start-evaluating",
    })
    assert not evaluating.isError, evaluating.content
    pending = await next_step()
    assert pending["next_actions"][0] == "transition:record_ambiguity"
    assert "transition:done" not in pending["next_actions"]
    early = await transition("complete", pending["transition_revision"], "early-done")
    assert early.isError and early.structuredContent["error"]["details"]["reason"] == "ambiguity_assessment_missing"
    assert "action=record_ambiguity" in early.structuredContent["error"]["message"]

    data = {"ambiguity_assessment": {
        "score": 0, "summary": "The answer sets a 2 second retry delay.",
        "scope": {
            "domains": 1, "domains_justification": "The consumer owns retry behavior.",
            "dependencies": 2, "dependencies_justification": "Uses the queue and a timer.",
        },
    }}
    command = pending["next_transition"]
    assert command["arguments"]["action"] == "record_ambiguity"
    assert command["required_fields"] == ["request_id", "ambiguity_assessment"]
    recorded = await mcp.call_tool_mcp(command["tool"], {
        **command["arguments"], "request_id": "submitted", **data,
    })
    assert not recorded.isError, recorded.content
    assert recorded.structuredContent["state"] == "evaluating"
    receipt = recorded.structuredContent["ambiguity_assessment"]
    assert receipt["status"] == "accepted" and receipt["subject_edition"] == 1
    replay = await transition("record_ambiguity", pending["transition_revision"], "submitted", **data)
    assert not replay.isError and replay.structuredContent == recorded.structuredContent
    stale = await transition("record_ambiguity", pending["transition_revision"], "stale", **data)
    assert stale.isError and stale.structuredContent["error"]["code"] == "CONFLICT"

    reviewed = await next_step()
    assert "transition:done" in reviewed["next_actions"]
    ambiguity, = (g for g in reviewed["gates"] if g["id"] == "ideation.done.ambiguity")
    assert ambiguity["result"] == "pass"
    complete = reviewed["next_transition"]
    assert complete["arguments"]["action"] == "complete"
    completed = await mcp.call_tool_mcp(complete["tool"], {
        **complete["arguments"], "request_id": "finish",
    })
    assert not completed.isError, completed.content
    assert completed.structuredContent["state"] == "done"
    async with sessions() as db:
        db.info["realm_scope"] = RealmScope.local()
        assessments = (await db.scalars(select(QualityAssessmentReceiptRow).where(
            QualityAssessmentReceiptRow.subject_id == subject_id,
        ))).all()
        assert [item.id for item in assessments] == [receipt["result_id"]]
        assert assessments[0].created_by == actor.actor_id
        ideation = await db.get(Ideation, subject_id)
        assert ideation.scope_assessment["domains"] == 1
        assert ideation.scope_assessment["dependencies"] == 2
        assert ideation.scope_assessment["ambiguity"] == assessments[0].score == 0
        assert ideation.complexity.value == "medium"



@pytest.mark.asyncio
async def test_single_ideation_evaluation_keeps_findings_when_the_gate_is_optional(validation_transports):
    mcp, rest, actor, sessions, _ = validation_transports
    subject_id = "single-ideation"
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        board = await db.get(Board, "work")
        board.settings = {**board.settings, "require_ideation_ambiguity_gate": False, "max_ideation_ambiguity": 3}
        db.add(Ideation(
            id=subject_id, board_id="work", title="Define conflict handling", created_by=actor.actor_id,
            status=IdeationStatus.EVALUATING, edition=2, version=3,
        ))
    data = {
        "assessment_kind": "ambiguity", "idempotency_key": "unified-ideation",
        "expected_subject_version": 3, "expected_subject_edition": 2, "expected_head_revision": 0,
        "assessment": {
            "score": 4, "summary": "Conflict handling is unresolved.",
            "scope": {
                "domains": 2, "domains_justification": "Clients and the account service.",
                "dependencies": 1, "dependencies_justification": "Uses one existing dependency.",
            },
            "findings": [{
                "finding_key": "conflict-behavior", "category_code": "functional_scope_behavior",
                "severity": "high", "confidence": 0.9, "deterministic": False,
                "title": "Define conflict handling", "detail": "Specify how conflicting changes are presented.",
                "anchor": {"anchor_type": "whole_artifact"},
            }],
        },
    }
    path = f"/api/v1/ideations/{subject_id}/quality-assessments"
    saved = await rest.post(path, json=data)
    assert saved.status_code == 201, saved.text
    replayed = await rest.post(path, json=data)
    assert replayed.status_code == 201 and replayed.json() == saved.json()
    scope = {**data["assessment"]["scope"], "domains": 3}
    changed = await rest.post(path, json={**data, "assessment": {**data["assessment"], "scope": scope}})
    assert changed.status_code == 409, changed.text

    async def gate():
        reply = await mcp.call_tool_mcp("pulse_next", {
            "board_id": "work", "target_type": "ideation", "target_id": subject_id,
        })
        assert not reply.isError, reply.content
        return next(item for item in reply.structuredContent["gates"] if item["id"] == "ideation.done.ambiguity")

    assert (await gate())["result"] == "skipped"
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        ideation = await db.get(Ideation, subject_id)
        expected = {**data["assessment"]["scope"], "ambiguity": 4, "ambiguity_justification": data["assessment"]["summary"]}
        assert ideation.scope_assessment == expected
        receipt_id = saved.json()["result_id"]
        receipt = await db.get(QualityAssessmentReceiptRow, receipt_id)
        assert receipt.score == ideation.scope_assessment["ambiguity"]
        finding, = (await db.scalars(select(QualityFindingRow).where(QualityFindingRow.receipt_id == receipt_id))).all()
        assert finding.title == "Define conflict handling"
        board = await db.get(Board, "work")
        board.settings = {**board.settings, "require_ideation_ambiguity_gate": True}
    assert (await gate())["configuration"]["reason_code"] == "ambiguity_score_exceeds_threshold"


@pytest.mark.asyncio
async def test_project_structure_collection_replays_across_transports(validation_transports):
    _, rest, actor, sessions, _ = validation_transports
    spec_id = "structure-write"
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        db.add(_draft_spec(actor, spec_id, version=1, edition=1))

    path = f"/api/v1/specs/{spec_id}/structured-entities/project_structure_node/__collection__"
    batch = {"operations": [
        {"operation": "create", "payload": {
            "id": "psn_src", "kind": "folder", "name": "src",
            "classification": "as_is", "state": "existing",
        }},
        {"operation": "create", "payload": {
            "id": "psn_docs", "kind": "folder", "name": "docs",
            "classification": "as_is", "state": "existing",
        }},
    ]}
    wire = {"expected_spec_version": 1, "expected_structure_revision": 0, "idempotency_key": "first-batch"}

    async def native(operation, payload, fields):
        return json.loads(await native_mcp.okto_pulse_update_spec_entity.fn(
            board_id="work", spec_id=spec_id, entity_type="project_structure_node",
            operation=operation, payload_json=payload, **fields,
        ))

    original = await native("batch", batch, wire)
    assert original["success"] is True, original
    assert original["spec_version"] == 2 and original["structure_revision"] == 1
    replay = await rest.post(path, json={"operation": "batch", "payload": batch, **wire})
    assert replay.status_code == 200, replay.text
    assert replay.json() == {**original, "replayed": True}

    order = {"ordered_ids": ["psn_docs", "psn_src"]}
    reordered_wire = {"expected_spec_version": 2, "expected_structure_revision": 1, "idempotency_key": "reorder-root"}
    reordered = await rest.post(path, json={"operation": "reorder", "payload": order, **reordered_wire})
    assert reordered.status_code == 200, reordered.text
    assert reordered.json()["structure_revision"] == 2
    assert await native("reorder", order, reordered_wire) == {**reordered.json(), "replayed": True}

    wrong = await rest.post(path, json={
        "operation": "reorder", "payload": {"ordered_ids": ["psn_src", "psn_docs"]}, **reordered_wire,
    })
    assert wrong.status_code == 409 and wrong.json()["detail"]["error_code"] == "idempotency_conflict"
    snapshot = await rest.get(f"/api/v1/boards/work/specs/{spec_id}/project-structure")
    assert snapshot.status_code == 200, snapshot.text
    assert [node["id"] for node in sorted(snapshot.json()["nodes"], key=lambda node: node["position"])] == [
        "psn_docs", "psn_src",
    ]


@pytest.mark.asyncio
async def test_agent_removes_one_spec_child_in_a_scoped_transaction(validation_transports):
    _, _, actor, sessions, _ = validation_transports
    key = "fixture-structured-remove"
    rules = [
        {"id": f"br_{name}", "title": name, "rule": "display status", "when": "open", "then": "show status"}
        for name in ("one", "two", "keep")
    ]
    decisions = [{"id": "dec_keep", "title": "Keep history", "rationale": "Retain the record.", "status": "active"}]
    cases = [{"id": "api_delete", "method": "GET", "path": "/status"}]
    in_review = _draft_spec(actor, "review-spec", business_rules=rules)
    in_review.status = SpecStatus.REVIEW
    async with sessions.begin() as db:
        db.info["realm_scope"] = RealmScope.local()
        db.add_all([
            in_review,
            _draft_spec(actor, "remove-spec", business_rules=rules, decisions=decisions, api_contracts=cases),
            _draft_spec(actor, "native-spec", business_rules=rules, decisions=decisions, api_contracts=cases),
            _draft_spec(SimpleNamespace(board_id="other", actor_id=actor.actor_id), "foreign-spec", business_rules=rules),
            Agent(id="remover", name="Remover", created_by=actor.actor_id, api_key="fixture-marker",
                  api_key_hash=hashlib.sha256(key.encode()).hexdigest(), is_active=True),
        ])
        await db.flush()
        db.add(AgentBoard(agent_id="remover", board_id="work", granted_by=actor.actor_id))

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.state.runtime_composition = SimpleNamespace(uow_factory=CommunityUnitOfWorkFactory(sessions))
    app.state.code_traceability_authenticator = CommunityMcpAuthenticator(session_factory=sessions, include_permissions=False)
    headers = {"Authorization": f"Bearer {key}"}
    base = "/api/v1/boards/work/specs/remove-spec/structured-entities"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest:
        async def remove(kind, identity):
            response = await rest.delete(f"{base}/{kind}/{identity}", headers=headers)
            assert response.status_code == 200, response.text
            return response.json()

        result = await remove("api_contract", "api_delete")
        native = json.loads(await native_mcp.okto_pulse_remove_spec_entity.fn(
            board_id="work", spec_id="native-spec", target_type="api_contract", entity_id="api_delete",
        ))
        assert result == native and result["remaining"] == 0
        removed = await asyncio.gather(*(remove("business_rule", identity) for identity in ("br_one", "br_two")))
        assert {item["removed"] for item in removed} == {"br_one", "br_two"}
        assert sorted(item["remaining"] for item in removed) == [1, 2]
        revoked = await remove("decision", "dec_keep")
        assert revoked["revoked"] == "dec_keep" and revoked["decision"]["status"] == "revoked"

        absent = await rest.delete(base + "/api_contract/api_delete", headers=headers)
        assert absent.status_code == 404 and absent.json()["detail"]["error_code"] == "entity_not_found"
        for spec_id in ("foreign-spec", "missing"):
            outside = await rest.delete(base.replace("remove-spec", spec_id) + "/business_rule/br_one", headers=headers)
            assert outside.status_code == 404
            assert outside.json()["detail"]["error_code"] == "spec_not_found"
        forbidden = await rest.delete(base.replace("/work/", "/other/") + "/business_rule/br_one", headers=headers)
        assert forbidden.status_code == 404
        locked = await rest.delete(base.replace("remove-spec", "review-spec") + "/business_rule/br_one", headers=headers)
        assert locked.status_code == 409 and locked.json()["detail"]["code"] == "subject_edit_requires_draft"
        assert (await rest.delete(base + "/business_rule/br_keep")).status_code == 401
        assert (await rest.delete(base + "/unknown/br_keep", headers=headers)).status_code == 422

    async with sessions() as db:
        db.info["realm_scope"] = RealmScope.local()
        spec = await db.get(Spec, "remove-spec")
        assert [rule["id"] for rule in spec.business_rules] == ["br_keep"]
        assert spec.api_contracts == []
        assert spec.decisions == [revoked["decision"]]
        review = await db.get(Spec, "review-spec")
        assert [rule["id"] for rule in review.business_rules] == ["br_one", "br_two", "br_keep"]
