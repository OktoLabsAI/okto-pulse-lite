"""Evidence V2 reuse across status, whole-spec, card gates."""

from __future__ import annotations

import uuid
from datetime import datetime, UTC
from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import CommunitySqlAlchemySemanticGuidelineAssessment
from core.domain.guideline_policy import PolicyEntityType
from core.domain.quality_canonicalization import canonical_sha256
from core.domain.verification_currentness import VerificationScope, canonical_scenario_sha256
from native_subject_testing import record_native_subject_authority

import pytest
from sqlalchemy.orm.attributes import flag_modified

from sqlalchemy_test_models import (
    Board,
    Card,
    CardStatus,
    CardType,
    Spec,
    SpecStatus,
)
from core.models.schemas import CardMove, SpecUpdate
from core.ports.relational_application import require_relational_application_adapter
from core.ports.test_evidence import (
    TestEvidenceWriteVerification as EvidenceWriteVerification,
    register_test_evidence_write_verifier,
    reset_test_evidence_write_verifier_for_tests,
)
from core.ports.verification_currentness import (
    VerificationReservationRequest,
    register_verification_currentness_store_factory,
    reset_verification_currentness_store_factory_for_tests,
)
from core.services.gate_contracts import GateContractError
from core.services.main import CardService, SpecService
from core.services.resource_gate import ResourceGateService
from core.services.test_scenario_lifecycle import (
    compute_execution_attestation_sha256,
    compute_test_scenario_semantic_sha256,
)
from pulse_lite.adapters.external_test_runner import SCHEMA
from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore
from pulse_lite.adapters.sqlalchemy_models import VerificationScenarioStateRow
from pulse_lite.adapters.sqlalchemy_verification_currentness import (
    CommunityVerificationCurrentnessStore,
    CommunityVerificationReservationPort,
)
from pulse_lite.adapters.test_evidence import (
    CommunityEvidenceLedger,
    CommunityTestEvidenceWriteVerifier,
    ProductExecutionObservation,
    _execute_validated_manifest_and_build_evidence_v2,
    _persist_inline_manifest,
)


ACTOR = "evidence-v2-gate-agent"


class _TrustedEditionVerifier:
    def __init__(self) -> None:
        self.calls = []

    def verify(self, **_request):  # noqa: ANN003, ANN201
        self.calls.append(_request)
        evidence = _request.get("evidence") or {}
        if evidence.get("execution_receipt") == "unregistered-receipt":
            return EvidenceWriteVerification(
                False, ("evidence_v2.receipt_not_registered",)
            )
        if evidence.get("execution_receipt") == "semantic-bound-receipt":
            attestation = evidence.get("execution_attestation") or {}
            if attestation.get("scenario_sha256") != _request.get(
                "scenario_sha256"
            ):
                return EvidenceWriteVerification(
                    False, ("evidence_v2.scenario_semantic_binding_mismatch",)
                )
        return EvidenceWriteVerification(True)


@pytest.fixture(autouse=True)
def _trusted_edition_verifier():
    verifier = _TrustedEditionVerifier()
    register_test_evidence_write_verifier(verifier)
    yield verifier
    reset_test_evidence_write_verifier_for_tests()


@pytest.fixture
def issue_current_evidence(db_factory, tmp_path, _trusted_edition_verifier):
    ledger = CommunityEvidenceLedger(evidence_root=tmp_path / "evidence")
    register_verification_currentness_store_factory(CommunityVerificationCurrentnessStore)

    async def issue(spec_id, scenario_id, *, outcome):
        async with db_factory() as db:
            spec = await db.get(Spec, spec_id)
            scenario = next(item for item in spec.test_scenarios if item["id"] == scenario_id)
            scope = VerificationScope(board_id=spec.board_id, spec_id=spec_id,
                                      spec_edition=spec.edition, scenario_id=scenario_id)
            digest = compute_test_scenario_semantic_sha256(
                board_id=spec.board_id, spec_id=spec_id, scenario=scenario,
                acceptance_criteria=spec.acceptance_criteria,
            )
            scenario_sha256 = canonical_scenario_sha256(digest)
            # The Core fixture seeds Specs through ORM metadata without the
            # runtime trigger that initializes scenario currentness state.
            db.add(VerificationScenarioStateRow(
                **scope.model_dump(), generation=1, scenario_sha256=scenario_sha256,
                verification_method="automated_test",
            ))
            request = VerificationReservationRequest(
                scope, scenario_sha256, "automated_test", ACTOR, "user", spec.version,
            )
            await db.commit()
        reservation = await CommunityVerificationReservationPort(db_factory).reserve(request)

        scope_fields = dict(board_id=scope.board_id, spec_id=spec_id,
                            scenario_id=scenario_id, scenario_sha256=digest)
        basis = dict(source_ref="fixture://evidence-v2-gates", revision="a" * 40,
                     runner_ref="pytest-evidence-v2-gates", test_ids=["evidence-v2.runtime-output"])
        manifest = dict(schema_version=SCHEMA, purpose="test_scenario_evidence",
                        **scope_fields, execution_basis=basis)
        raw, reference = _persist_inline_manifest(manifest, ledger=ledger)

        def observe(*_):
            return ProductExecutionObservation(
                f"run-{scenario_id}", outcome,
                (dict(name="runtime-output", expected="v0.3.0",
                      observed="v0.3.0" if outcome == "passed" else "unexpected", status=outcome),),
                "2026-07-14T15:00:00Z",
            )

        evidence = await _execute_validated_manifest_and_build_evidence_v2(
            manifest=raw, canonical_ref=reference, normalized_manifest=manifest,
            **scope_fields, status=outcome, actor_id=ACTOR, executor=observe, ledger=ledger,
            environment="pytest", execution_basis=basis, verification_context=reservation.context,
        )
        register_test_evidence_write_verifier(CommunityTestEvidenceWriteVerifier(ledger=ledger))
        return evidence

    yield issue
    reset_verification_currentness_store_factory_for_tests()


def _evidence(
    scenario_id: str,
    *,
    runtime: bool = True,
    outcome: str = "passed",
    receipt: str = "opaque-installation-receipt",
    scenario_sha256: str = "sha256:" + "c" * 64,
) -> dict:
    manifest_ref = "manifests/evidence-v2-gates.json"
    attestation = {
        "schema_version": 2,
        "run_id": f"run-{scenario_id}",
        "executed_at": "2026-07-14T15:00:00Z",
        "scenario_id": scenario_id,
        "scenario_sha256": scenario_sha256,
        "outcome": outcome,
        "product_runtime_exercised": runtime,
        "manifest_sha256": "sha256:" + "b" * 64,
        "assertions": [
            {
                "name": "runtime-output",
                "expected": "v0.3.0",
                "observed": "v0.3.0" if outcome == "passed" else "unexpected",
                "status": outcome,
            }
        ],
        "provenance": {
            "producer": "okto-pulse-community",
            "producer_version": "0.3.0",
            "adapter": "pulse_lite.adapters.test_evidence",
            "environment": "pytest",
        },
    }
    attestation["attestation_sha256"] = compute_execution_attestation_sha256(
        attestation, manifest_ref=manifest_ref
    )
    return {
        "evidence_class": "mcp_replay_manifest",
        "manifest_ref": manifest_ref,
        "execution_attestation": attestation,
        "execution_receipt": receipt,
    }


async def _seed(db_factory, *, scenario_status: str = "ready", evidence=None):
    token = uuid.uuid4().hex
    board_id = f"board-v2-{token}"
    spec_id = f"spec-v2-{token}"
    scenario_id = f"ts-v2-{token}"
    async with db_factory() as db:
        db.add(Board(id=board_id, name="Evidence V2", owner_id=ACTOR, settings={}))
        db.add(
            Spec(
                id=spec_id,
                board_id=board_id,
                title="Evidence V2",
                status=SpecStatus.IN_PROGRESS,
                created_by=ACTOR,
                architecture_adoption={"contract_version": "architecture-adoption/v1", "board_id": board_id, "spec_id": spec_id, "adopted_in_edition": 1, "actor_id": ACTOR, "inherited_resource_ids": []},
                functional_requirements=[{"id": "fr1", "text": "FR1"}],
                acceptance_criteria=[{"id": "ac1", "text": "runtime is real"}],
                test_scenarios=[
                    {
                        "id": scenario_id,
                        "title": "runtime evidence",
                        "scenario_type": "integration",
                        "status": scenario_status,
                        "linked_criteria": ["ac1"],
                        **({"evidence": evidence} if evidence is not None else {}),
                    }
                ],
            )
        )
        await record_native_subject_authority(db)
        await db.commit()
    async with db_factory() as db:
        await CommunitySqlAlchemySemanticGuidelineAssessment(db).record_semantic_subject_mutation(
            board_id=board_id, entity_type=PolicyEntityType.TEST_SCENARIO,
            subject_id=scenario_id, actor_id=ACTOR,
            idempotency_key=f"scenario-fixture:{scenario_id}",
            request_digest=canonical_sha256({"scenario_id": scenario_id}),
            changed_at=datetime.now(UTC),
        )
        await db.commit()
    return board_id, spec_id, scenario_id


@pytest.mark.asyncio
async def test_status_and_whole_spec_paths_reject_same_runtime_false(db_factory, issue_current_evidence):
    board_id, spec_id, scenario_id = await _seed(db_factory)
    bad = _evidence(scenario_id, runtime=False)
    async with db_factory() as db:
        service = SpecService(db)
        with pytest.raises(ValueError, match="product_runtime_not_exercised"):
            await service.set_test_scenario_status(
                spec_id, ACTOR, scenario_id, "passed", bad
            )

    # Whole-Spec semantic writes are Draft-only. Put the fixture in Draft so
    # this assertion still reaches the narrower scoped-scenario invariant.
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        spec.status = SpecStatus.DRAFT
        await record_native_subject_authority(db, rows=[spec], revision="draft")
        await db.commit()

    async with db_factory() as db:
        service = SpecService(db)
        with pytest.raises(
            ValueError,
            match="test_scenario_status_requires_scoped_update",
        ):
            await service.update_spec(
                spec_id,
                ACTOR,
                SpecUpdate(
                    test_scenarios=[
                        {
                            "id": scenario_id,
                            "title": "runtime evidence",
                            "status": "passed",
                            "linked_criteria": ["ac1"],
                            "evidence": bad,
                        }
                    ]
                ),
            )

    # A valid attestation follows the same path and persists losslessly.
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        spec.status = SpecStatus.IN_PROGRESS
        await record_native_subject_authority(db, rows=[spec], revision="execution")
        await db.commit()

    good = await issue_current_evidence(spec_id, scenario_id, outcome="passed")
    async with db_factory() as db:
        result = await SpecService(db).set_test_scenario_status(
            spec_id, ACTOR, scenario_id, "passed", good, actor_kind="user",
        )
        assert result["new_status"] == "passed"
        assert result["verification_current"] is True
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        assert spec.test_scenarios[0]["evidence"] == good


@pytest.mark.asyncio
async def test_direct_service_write_fails_closed_without_edition_verifier(db_factory):
    _board_id, spec_id, scenario_id = await _seed(db_factory)
    reset_test_evidence_write_verifier_for_tests()
    async with db_factory() as db:
        with pytest.raises(ValueError, match="concrete_verifier_not_configured"):
            await SpecService(db).set_test_scenario_status(
                spec_id,
                ACTOR,
                scenario_id,
                "passed",
                _evidence(scenario_id),
            )


@pytest.mark.asyncio
async def test_whole_spec_semantic_edit_cannot_replay_old_receipt(db_factory):
    board_id, spec_id, scenario_id = await _seed(db_factory)
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        scenario = spec.test_scenarios[0]
        old_digest = compute_test_scenario_semantic_sha256(
            board_id=board_id,
            spec_id=spec_id,
            scenario=scenario,
            acceptance_criteria=list(spec.acceptance_criteria or []),
        )
        old_evidence = _evidence(
            scenario_id,
            receipt="semantic-bound-receipt",
            scenario_sha256=old_digest,
        )
        scenario["status"] = "passed"
        scenario["evidence"] = old_evidence
        # Exercise semantic-evidence binding beneath the outer Draft-only
        # authoring fence instead of contradicting that lifecycle contract.
        spec.status = SpecStatus.DRAFT
        flag_modified(spec, "test_scenarios")
        await record_native_subject_authority(db, rows=[spec], revision="draft")
        await db.commit()

    async with db_factory() as db:
        with pytest.raises(ValueError, match="scenario_semantic_binding_mismatch"):
            await SpecService(db).update_spec(
                spec_id,
                ACTOR,
                SpecUpdate(
                    test_scenarios=[
                        {
                            "id": scenario_id,
                            "title": "runtime evidence",
                            "status": "passed",
                            "given": "a new precondition invalidates the old run",
                            "linked_criteria": ["ac1"],
                            "evidence": old_evidence,
                        }
                    ]
                ),
            )


@pytest.mark.asyncio
async def test_card_done_reauthenticates_persisted_v2(
    db_factory, _trusted_edition_verifier
):
    board_id, spec_id, scenario_id = await _seed(db_factory)
    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        spec.test_scenarios[0]["status"] = "passed"
        spec.test_scenarios[0]["evidence"] = _evidence(
            scenario_id, receipt="unregistered-receipt"
        )
        flag_modified(spec, "test_scenarios")
        card = Card(
            id=f"card-{uuid.uuid4().hex}",
            board_id=board_id,
            spec_id=spec_id,
            title="Evidence test card",
            status=CardStatus.IN_PROGRESS,
            card_type=CardType.TEST,
            test_scenario_ids=[scenario_id],
            created_by=ACTOR,
        )
        db.add(card)
        await record_native_subject_authority(db)
        await db.commit()
        card_id = card.id
        resource_gate = ResourceGateService(db)
        for resource_type in ("architecture", "mockup", "knowledge_base"):
            await resource_gate.mark_not_applicable(
                board_id,
                "card",
                card_id,
                resource_type,
                ACTOR,
                justification=f"{resource_type} is not applicable to this gate test.",
                source_channel="ui",
            )
        with pytest.raises(GateContractError):
            await CardService(db).move_card(
                card_id,
                ACTOR,
                CardMove(
                    status=CardStatus.DONE,
                    conclusion="The card cannot close with unverified evidence.",
                    completeness=100,
                    completeness_justification="Implementation is otherwise complete.",
                    drift=0,
                    drift_justification="No scope drift.",
                ),
            )
        assert _trusted_edition_verifier.calls
        assert _trusted_edition_verifier.calls[-1]["actor_id"] is None
        assert _trusted_edition_verifier.calls[-1]["scenario_sha256"].startswith(
            "sha256:"
        )


@pytest.mark.asyncio
async def test_failed_test_execution_can_finish_without_claiming_product_passed(
    db_factory, issue_current_evidence, monkeypatch,
):
    monkeypatch.setattr(
        type(require_relational_application_adapter()), "lite_progress_completion",
        lambda _adapter, session: CommunityLiteProgressStore(session), raising=False,
    )
    board_id, spec_id, scenario_id = await _seed(db_factory)
    card_id = f"card-failed-{uuid.uuid4().hex}"
    async with db_factory() as db:
        db.add(Card(
            id=card_id, board_id=board_id, spec_id=spec_id,
            title="Report a real failure", status=CardStatus.IN_PROGRESS,
            card_type=CardType.TEST, test_scenario_ids=[scenario_id], created_by=ACTOR,
        ))
        await record_native_subject_authority(db)
        await db.commit()
        gate = ResourceGateService(db)
        for resource_type in ("architecture", "mockup"):
            await gate.mark_not_applicable(
                board_id, "card", card_id, resource_type, ACTOR,
                justification="Isolated test of result reporting, no UI/design work.",
                source_channel="ui",
            )
        await db.commit()
    failed_evidence = await issue_current_evidence(spec_id, scenario_id, outcome="failed")
    async with db_factory() as db:
        result = await SpecService(db).set_test_scenario_status(
            spec_id, ACTOR, scenario_id, "failed", failed_evidence, actor_kind="user",
        )
        assert result["new_status"] == "failed"
        assert result["verification_current"] is True
        move = CardMove(
            status=CardStatus.DONE,
            conclusion="Execution finished; observed failure remains unresolved.",
            completeness=100, completeness_justification="Test execution/report complete.",
            drift=0, drift_justification="No change to the planned test scope.",
        )
        with pytest.raises(GateContractError) as blocked:
            await CardService(db).move_card(card_id, ACTOR, move)
        assert blocked.value.code == "scope_progress_incomplete"
        assert [item["kind"] for item in blocked.value.details["pending"]] == ["scenario_failed"]
        await db.rollback()

    async with db_factory() as db:
        board = await db.get(Board, board_id)
        assert (await db.get(Card, card_id)).status == CardStatus.IN_PROGRESS
        board.settings = {**board.settings, "delivery_evidence_gate": "advisory"}
        await db.commit()
        await CardService(db).move_card(card_id, ACTOR, move)
        await record_native_subject_authority(db)
        await db.commit()
    async with db_factory() as db:
        assert (await db.get(Card, card_id)).status == CardStatus.DONE
        spec = await db.get(Spec, spec_id)
        assert spec.status == SpecStatus.IN_PROGRESS
        store = CommunityLiteProgressStore(db)
        scope = await store.authored_scope(board_id=board_id, spec_id=spec_id)
        for target in (None, card_id):
            progress = await store.project(scope, board_id=board_id, spec_id=spec_id, card_id=target)
            assert (progress.validation.completed, progress.validation.total) == (0, 1)
            assert [item.kind for item in progress.pending if item.source_type == "scenario"] == ["scenario_failed"]
        assert spec.test_scenarios[0]["status"] == "failed"
        assert spec.test_scenarios[0]["evidence"] == failed_evidence
        assert failed_evidence["execution_attestation"]["outcome"] == "failed"
