import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from core.domain.enums import IdeationStatus, SpecStatus
from core.domain.realm import RealmScope
from core.domain.requirement_lint import external_requirement_lint_rule_capacity_v1
from core.mcp import server as native_mcp
from core.ports.quality_assessment import register_quality_assessment_preflight_reader
from core.telemetry.publish_health import HEALTH_DISABLED, PUBLISH_HEALTH_FIELDS
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Ideation, QualityAssessmentReceiptRow, Spec
from pulse_lite.adapters.sqlalchemy_quality_assessment import CommunitySqlAlchemyQualityAssessmentPreflightReader
from pulse_lite.adapters.storage import CommunityFileSystemStorage
from pulse_lite.adapters.telemetry_composition import register_community_telemetry_runtime
from pulse_lite.api import metrics
from pulse_lite.app import create_app
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings

from test_lite_validation_transport import validation_transports
from test_spec_validation_lifecycle_gate import _new_spec


@pytest.mark.asyncio
async def test_requirement_lint_keeps_native_scale_receipt_and_replay(validation_transports):
    _, rest, actor, factory, _ = validation_transports
    register_quality_assessment_preflight_reader(CommunitySqlAlchemyQualityAssessmentPreflightReader(factory))
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add(_new_spec(
            id="lint-spec", board_id="work", title="Planning review", description="Display delivery status.",
            created_by=actor.actor_id, edition=1, version=1, status=SpecStatus.REVIEW,
            functional_requirements=[{"id": "fr_status", "text": "Display the current delivery status."}],
        ))

    subject = "/api/v1/specs/lint-spec"
    scope = {"board_id": "work", "spec_id": "lint-spec"}
    canonical = await rest.get(subject + "/requirement-lint/preflight")
    assert canonical.status_code == 200, canonical.text
    preflight = canonical.json()
    alias = await rest.get(subject + "/quality-assessments/preflight", params={"assessment_kind": "requirement_lint"})
    assert alias.status_code == 200 and alias.json() == preflight
    native = json.loads(await native_mcp.okto_pulse_get_requirement_lint_preflight.fn(**scope))
    assert native == {"outcome": "success", "data": preflight}
    assert preflight["submission_fence"]["expected_head_revision"] == 0
    default_count = external_requirement_lint_rule_capacity_v1(len(preflight["requirement_anchors"]))
    explicit_count = default_count + 7
    wire = {
        "expected_subject_version": preflight["submission_fence"]["expected_subject_version"],
        "expected_subject_edition": preflight["subject_edition"],
        "expected_head_revision": 0,
        "ruleset_digest": preflight["ruleset_digest"],
        "idempotency_key": "lint-with-count",
    }
    assessment = {
        "score": 1,
        "summary": "One advisory finding from a selected rule set.",
        "findings": [{
            "finding_key": "delivery-status-clarity", "category_code": "functional_scope_behavior",
            "severity": "high", "confidence": 0.95, "deterministic": False,
            "title": "Clarify the visible behavior", "detail": "Describe which delivery state is shown.",
            "anchor": {"anchor_type": "whole_artifact"},
        }],
        "evaluated_rule_count": explicit_count,
    }
    payload = {"assessment_kind": "requirement_lint", **wire, "assessment": assessment}
    write_path = subject + "/requirement-lint"
    response = await rest.post(write_path, json=payload)
    assert response.status_code == 201, response.text
    admitted = response.json()
    assert admitted["subject_edition"] == 1 and admitted["idempotent_replay"] is False
    receipt_id = admitted["result_id"]
    read_path = f"/api/v1/quality-assessment-receipts/{receipt_id}"
    native_replay = json.loads(await native_mcp.okto_pulse_record_requirement_lint.fn(**scope, **wire, **assessment))
    expected_replay = {**admitted, "idempotent_replay": True}
    assert native_replay == {"outcome": "success", "data": expected_replay}
    replay = await rest.post(subject + "/quality-assessments", json=payload)
    assert replay.status_code == 201 and replay.json() == expected_replay

    async def receipt(path, identity):
        found = await rest.get(path)
        assert found.status_code == 200, found.text
        legacy = json.loads(await native_mcp.okto_pulse_get_quality_assessment_receipt.fn(
            board_id="work", receipt_id=identity,
        ))
        assert legacy == {"outcome": "success", "data": found.json()}
        return found.json()

    current = await receipt(read_path, receipt_id)
    assert current["currentness"] == "current"
    assert current["receipt"]["scale"]["maximum"] == explicit_count
    assert current["receipt"]["created_by"] == actor.actor_id
    assert current["receipt"]["score"] == 1
    findings = await rest.get(read_path + "/findings")
    assert findings.status_code == 200, findings.text
    assert [item["finding_key"] for item in findings.json()["items"]] == ["delivery-status-clarity"]

    for invalid_count in (False, 0, 1.5, "7"):
        rejected = await rest.post(write_path, json={
            **payload, "assessment": {**assessment, "evaluated_rule_count": invalid_count},
        })
        assert rejected.status_code == 422, rejected.text
    changed = await rest.post(write_path, json={
        **payload, "assessment": {**assessment, "evaluated_rule_count": explicit_count + 1},
    })
    assert changed.status_code == 409
    conflict = changed.json()["detail"]
    assert conflict["error_code"] == "version_conflict"
    assert conflict["details"]["reason_code"] == "assessment_idempotency_conflict"
    assert conflict["retryable"] is False
    stale = await rest.post(write_path, json={**payload, "idempotency_key": "stale-lint"})
    assert stale.status_code == 409
    assert stale.json()["detail"]["details"]["reason_code"] == "requirement_lint_submission_fence_conflict"

    ordinary = await rest.post(subject + "/quality-assessments", json={
        **payload, "expected_head_revision": 1, "idempotency_key": "lint-legacy-default",
        "assessment": {"score": 0, "summary": "No findings on the follow-up."},
    })
    assert ordinary.status_code == 201, ordinary.text
    new_id = ordinary.json()["result_id"]
    latest = await receipt(f"/api/v1/quality-assessment-receipts/{new_id}", new_id)
    assert latest["receipt"]["scale"]["maximum"] == default_count
    same_edition = await receipt(read_path, receipt_id)
    assert same_edition["currentness"] == "current"
    assert same_edition["receipt"]["scale"]["maximum"] == explicit_count
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        records = (await session.scalars(select(QualityAssessmentReceiptRow).where(
            QualityAssessmentReceiptRow.subject_id == "lint-spec",
        ))).all()
        assert {(item.id, item.scale_maximum) for item in records} == {
            (receipt_id, explicit_count), (new_id, default_count),
        }
        spec = await session.get(Spec, "lint-spec")
        assert (spec.status, spec.version, spec.edition) == (SpecStatus.REVIEW, 1, 1)
    draft = await rest.post(subject + "/move", json={"status": "draft"})
    assert draft.status_code == 200, draft.text
    assert draft.json()["edition"] == 2
    previous = await receipt(read_path, receipt_id)
    assert previous["currentness"] == "previous"
    assert "subject_edition_changed" in previous["stale_reasons"]
    assert previous["receipt"] == current["receipt"]


@pytest.mark.asyncio
async def test_ideation_ambiguity_skip_remains_a_fenced_human_operation(validation_transports):
    _, rest, actor, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add(Ideation(id="evaluating", board_id="work", title="Assess scope", created_by=actor.actor_id,
                             status=IdeationStatus.EVALUATING, version=3, edition=2))

    rejected = json.loads(await native_mcp.okto_pulse_set_ideation_ambiguity_gate_skip.fn(
        board_id="work", ideation_id="evaluating", skip_ambiguity_gate=True,
    ))
    assert rejected["code"] == "human_control_required"
    assert rejected["details"]["mutation_allowed"] is False and rejected["details"]["state_changed"] is False
    path = "/api/v1/ideations/evaluating/ambiguity-gate-skip"
    payload = {
        "skip_ambiguity_gate": True, "reason": "The operator reviewed the existing exception.",
        "expected_ideation_edition": 2, "expected_ideation_version": 3,
    }
    stale = await rest.patch(path, json={**payload, "expected_ideation_edition": 1})
    assert stale.status_code == 409 and stale.json()["detail"]["error_code"] == "assessment_subject_edition_conflict"
    changed = await rest.patch(path, json=payload)
    assert changed.status_code == 200, changed.text
    assert changed.json()["skip_ambiguity_gate"] is True
    assert changed.json()["status"] == "evaluating"
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        row = await session.get(Ideation, "evaluating")
        assert row.skip_ambiguity_gate and row.skip_ambiguity_gate_edition == 2
        audit = (await session.scalars(select(ActivityLog).where(
            ActivityLog.action == "ideation.ambiguity_gate_skip_updated",
        ))).one()
        assert audit.actor_id == actor.actor_id and audit.details["reason"] == payload["reason"]
        assert audit.details["edition"] == 2 and audit.details["source"] == "rest"


@pytest.mark.asyncio
async def test_publish_health_uses_the_edition_route_and_the_same_local_projection(tmp_path, monkeypatch):
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), metrics_dir=str(tmp_path / "metrics"), metrics_mode="disabled",
    )
    monkeypatch.setenv("OKTO_PULSE_INSTALL_ID_PATH", str(tmp_path / "install_id"))
    register_community_telemetry_runtime()
    monkeypatch.setattr(metrics, "get_settings", lambda: settings)
    monkeypatch.setattr(native_mcp, "get_settings", lambda: settings)
    agent = SimpleNamespace(id="reader", name="Reader", permissions=("metrics.publish_health.read",))
    monkeypatch.setattr(native_mcp, "_get_authenticated_agent", AsyncMock(return_value=agent))
    app = create_app(
        settings, LocalAuthProvider(), CommunityFileSystemStorage(str(tmp_path / "storage")),
        edition_routers=(metrics.router,),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest:
        response = await rest.get("/api/v1/metrics/publish-health")
    assert response.status_code == 200, response.text
    native = json.loads(await native_mcp.okto_pulse_get_publish_health.fn())
    assert response.json() == native and native["status"] == HEALTH_DISABLED
    assert set(native) == set(PUBLISH_HEALTH_FIELDS)
