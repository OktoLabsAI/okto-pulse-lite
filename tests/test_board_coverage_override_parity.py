"""Board coverage overrides act independently at the native planning gates."""

import pytest
from sqlalchemy import select

from core.domain.realm import RealmScope
from core.ports import test_evidence
from core.services.main import SpecService
from pulse_lite.adapters.sqlalchemy_models import ActivityLog, Board, Spec, VerificationAcceptanceRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.adapters.test_evidence import CommunityEvidenceLedger, CommunityTestEvidenceWriteVerifier
from test_spec_planning_lint_parity import (
    _record_lint, _validation_payload, composition_client, current_manifest, db_factory,
)
from test_spec_planning_resource_parity import _state
from test_spec_validation_native_gate import ACTOR, USER_ID, _decomposition_submit_data

__all__ = ["composition_client", "db_factory"]


COVERAGE_RULES = (
    ("skip_test_coverage_global", "test_card_coverage", "test scenario(s)"),
    ("skip_rules_coverage_global", "business_coverage", "functional requirement(s)"),
    ("skip_trs_coverage_global", "technical_coverage", "technical requirement(s)"),
    ("skip_contract_coverage_global", "contract_coverage", "API contract(s)"),
    ("skip_ir_coverage_global", "integration_coverage", "integration requirement(s)"),
    ("skip_or_coverage_global", "observability_coverage", "observability requirement(s)"),
)


@pytest.mark.asyncio
@pytest.mark.parametrize("quality_enabled", [False, True], ids=["direct-move", "validation-submit"])
async def test_board_coverage_overrides_preserve_other_blockers_and_can_be_reenabled(
    composition_client, db_factory, quality_enabled,
):
    client, spec_id, _ = composition_client
    async with db_factory() as db:
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            spec = await db.get(Spec, spec_id)
            board_id = spec.board_id
            spec.functional_requirements = [{"id": "fr_notes", "text": "Persist a planning note."}]
            spec.technical_requirements = [{"id": "tr_notes", "text": "Store the note atomically."}]
            spec.api_contracts = [{"id": "api_notes", "method": "POST", "path": "/notes"}]
            spec.integration_requirements = [{"id": "ir_notes", "title": "Sync notes"}]
            spec.observability_requirements = [{"id": "or_notes", "title": "Track note writes"}]
            spec.test_scenarios = [{"id": "ts_notes", "title": "Save a planning note"}]
            if quality_enabled:
                spec.acceptance_criteria = [{"id": "ac_notes", "text": "The note can be retrieved."}]
            await SpecService(db).submit_spec_evaluation(
                spec_id, USER_ID, "Planning reviewer", _decomposition_submit_data(),
            )
            await uow.commit()
    if quality_enabled:
        await _record_lint(db_factory, board_id, spec_id, findings=())

    board_path = f"/api/v1/boards/{board_id}"
    spec_path = f"/api/v1/specs/{spec_id}"
    target = f"{spec_path}/validation" if quality_enabled else f"{spec_path}/move"
    checks = {field: False for field, _, _ in COVERAGE_RULES}
    saved = client.patch(board_path, json={"settings": {"require_spec_validation": quality_enabled, **checks}})
    assert saved.status_code == 200, saved.text

    # Start with all blockers, turn off one at a time, then restore the last
    # blocker before clearing it again and successfully advancing the same Spec.
    patches = [{}, *({field: True} for field, _, _ in COVERAGE_RULES)]
    last_override = COVERAGE_RULES[-1][0]
    patches.extend(({last_override: False}, {last_override: True}))
    for step, patch in enumerate(patches):
        if patch:
            saved = client.patch(board_path, json={"settings": patch})
            assert saved.status_code == 200, saved.text
        checks.update(patch)
        persisted = client.get(board_path)
        assert persisted.status_code == 200, persisted.text
        settings = persisted.json()["settings"]
        assert {field: settings[field] for field in checks} == checks
        assert settings["require_spec_validation"] is quality_enabled

        async with db_factory() as db:
            spec = await db.get(Spec, spec_id)
            board = await db.get(Board, board_id)
            readiness = await SpecService(db).get_planning_readiness(
                spec, board, can_read=lambda _: True, can_act=lambda _: True,
            )
            components = {item.key: item for item in readiness.components}
            for field, key, diagnostic in COVERAGE_RULES:
                component = components[key]
                if checks[field]:
                    assert (component.state, component.mode) == ("ready", "off"), component
                else:
                    assert (component.state, component.mode) == ("blocked", "blocking"), component
                    assert diagnostic in component.message
            if quality_enabled:
                ac = components["acceptance_coverage"]
                assert ac.state == ("ready" if checks["skip_test_coverage_global"] else "blocked")
                payload = {
                    **_validation_payload(),
                    "expected_spec_version": spec.version,
                    "expected_planning_manifest": await current_manifest(db, spec_id),
                    "idempotency_key": f"board-coverage-override-{step}",
                }
            else:
                payload = {"status": "validated"}

        before = await _state(db_factory, spec_id)
        first_blocker = next((components[key] for field, key, _ in COVERAGE_RULES if not checks[field]), None)
        preview = client.get(f"{board_path}/allowed-transitions", params={"entity_type": "spec", "entity_id": spec_id})
        assert preview.status_code == 200, preview.text
        transition = next(item for item in preview.json()["allowed_transitions"] if item["to_status"] == "validated")
        if first_blocker:
            assert first_blocker.message in transition["blocked_reason"], transition
        elif quality_enabled:
            assert "spec_validation_required" in transition["blocked_reason"], transition
        else:
            assert transition["blocked_reason"] is None, transition
        assert await _state(db_factory, spec_id) == before

        # The first all-off step and final restoration exercise identical
        # policy. Advance only on the final step, after checking reversibility.
        if first_blocker is None and step != len(patches) - 1:
            continue
        result = client.post(target, json=payload)
        if first_blocker:
            assert result.status_code == (409 if quality_enabled else 400), result.text
            detail = result.json()["detail"]
            if quality_enabled:
                assert detail["code"] == "spec_validation_gate_not_ready"
                blocker = components["acceptance_coverage"] if step == 0 else first_blocker
                assert detail["message"] == blocker.message, detail
            else:
                assert detail == first_blocker.message, detail
            assert await _state(db_factory, spec_id) == before
        else:
            assert result.status_code == (201 if quality_enabled else 200), result.text
            assert (await _state(db_factory, spec_id))[0] == "validated"


@pytest.mark.asyncio
async def test_board_evidence_override_audits_a_status_without_publishing_verified_evidence(
    composition_client, db_factory, monkeypatch, tmp_path,
):
    verifier = CommunityTestEvidenceWriteVerifier(ledger=CommunityEvidenceLedger(evidence_root=tmp_path / "evidence"))
    monkeypatch.setattr(test_evidence, "resolve_test_evidence_write_verifier", lambda: verifier)
    client, fixture_id, _ = composition_client
    async with db_factory() as db:
        board_id = (await db.get(Spec, fixture_id)).board_id
    board_path = f"/api/v1/boards/{board_id}"
    created = client.post(f"{board_path}/specs", json={
        "title": "Scoped scenario evidence override",
        "delivery_context": "greenfield",
        "test_scenarios": [
            {"id": "ts_plain", "title": "Read a note", "status": "ready"},
            {"id": "ts_declared", "title": "Verify the note", "status": "ready",
             "verification_method": "automated_test"},
        ],
    })
    assert created.status_code == 201, created.text
    spec_id = created.json()["id"]
    async with db_factory() as db:
        original_bound_scenario = (await db.get(Spec, spec_id)).test_scenarios[1]
    scenario_path = f"/api/v1/specs/{spec_id}/scenarios"
    payload = {"status": "passed"}
    payload_path = f"{scenario_path}/ts_plain/status"
    before = await _state(db_factory, spec_id)
    required = client.patch(payload_path, json=payload)
    assert required.status_code == 422, required.text
    assert required.json()["detail"].startswith("evidence_required:")
    assert await _state(db_factory, spec_id) == before

    saved = client.patch(board_path, json={"settings": {"skip_test_evidence_global": True}})
    assert saved.status_code == 200, saved.text
    bypass = client.patch(payload_path, json=payload)
    assert bypass.status_code == 200, bypass.text
    result = bypass.json()["result"]
    assert result["new_status"] == "passed"
    assert result["evidence_gate_skipped"] is True
    assert result["evidence_verification_status"] == "bypassed"
    assert result["evidence_provided"] is False
    assert "accepted_result_id" not in result

    declared = client.patch(f"{scenario_path}/ts_declared/status", json=payload)
    assert declared.status_code == 422, declared.text
    assert declared.json()["detail"] == "verification_evidence_authenticated_result_required"
    async with db_factory() as db:
        persisted = await db.get(Spec, spec_id)
        plain, bound = persisted.test_scenarios
        assert plain["status"] == "passed" and plain.get("evidence") is None
        assert bound == original_bound_scenario
        audit, = (await db.scalars(select(ActivityLog).where(
            ActivityLog.board_id == board_id,
            ActivityLog.action == "test_scenario_status_changed",
            ActivityLog.details["spec_id"].as_string() == spec_id,
        ))).all()
        assert audit.actor_id == USER_ID
        assert audit.details["scenario_id"] == "ts_plain"
        assert audit.details["evidence_verification_status"] == "bypassed"
        assert audit.details["evidence_provided"] is False
        acceptance = await db.scalar(select(VerificationAcceptanceRow).where(
            VerificationAcceptanceRow.spec_id == spec_id,
        ))
        assert acceptance is None
