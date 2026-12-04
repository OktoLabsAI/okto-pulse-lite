"""test_scenario CRUD + NC-9 service gate (spec 6f1e75bf, item #1).

Covers the 7 TC cards / 10 scenarios:

- TC-1 (ts_0547ae44, ts_92e31fdb): leaf single-source + anti-cycle import.
- TC-2 (ts_5d2e7aa5, ts_f25daf3d): update_spec NC-9 gate (transition + new + skip).
- TC-3 (ts_4e5c1170, ts_57e928b8): update_test_scenario body/clear/no-status +
  evidence invalidation on semantic edit (cosmetic preserves).
- TC-4 (ts_3b602216): content-lock on update + delete.
- TC-5 (ts_9de4528d): delete cascade — no orphan in Card.test_scenario_ids.
- TC-6 (ts_29836555): status guard — in_progress allowed, validated/done blocked
  unless a linked executable test card is carrying post-lock evidence.
- TC-7 (ts_144b47eb): scoped status path (no update_spec, no content-lock,
  preserves non-target scenarios) + REST endpoint.
"""

from __future__ import annotations

import ast
import inspect
import logging
import uuid

import pytest
from native_subject_testing import record_native_subject_authority
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pulse_lite.api import auth_deps as _auth_mod
from core.infra.database import get_db
from sqlalchemy_test_models import Board, Card, CardStatus, CardType, Spec, SpecStatus
from core.models.schemas import (
    CardMove,
    SpecUpdate,
    TestScenarioWrite as ScenarioWrite,
)
from core.services.main import CardService, SpecService
from core.services.resource_gate import ResourceGateService
from core.services.test_scenario_lifecycle import StatusNotMutableError

USER = "tsl-user"
# Historical direct test pointer used to exercise edit and rejection paths.
_VALID_EVIDENCE = {
    "test_file_path": "tests/test_test_scenario_lifecycle.py",
    "test_function": "test_lifecycle_evidence",
    "last_run_at": "2026-01-01T00:00:00",
    "output_snippet": "1 passed",
}


@pytest.fixture
def issued_scenario_evidence(db_factory, tmp_path):
    from core.domain.verification_currentness import VerificationScope, canonical_scenario_sha256
    from core.ports.test_evidence import (
        register_test_evidence_write_verifier,
        reset_test_evidence_write_verifier_for_tests,
    )
    from core.ports.verification_currentness import (
        VerificationReservationRequest,
        register_verification_currentness_store_factory,
        reset_verification_currentness_store_factory_for_tests,
    )
    from core.services.test_scenario_lifecycle import compute_test_scenario_semantic_sha256
    from pulse_lite.adapters.external_test_runner import SCHEMA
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

    ledger = CommunityEvidenceLedger(evidence_root=tmp_path / "scenario-evidence")

    async def issue(spec_id, scenario_id, *, actor_kind="user"):
        async with db_factory() as db:
            spec = await db.get(Spec, spec_id)
            scenario = next(item for item in spec.test_scenarios if item["id"] == scenario_id)
            digest = compute_test_scenario_semantic_sha256(
                board_id=spec.board_id, spec_id=spec_id, scenario=scenario,
                acceptance_criteria=spec.acceptance_criteria,
            )
            scope = VerificationScope(
                board_id=spec.board_id, spec_id=spec_id, spec_edition=spec.edition, scenario_id=scenario_id,
            )
            method = scenario.get("verification_method") or "automated_test"
            # The Core fixture seeds Specs directly. Add the initial subject
            # state normally populated by the Community schema's triggers.
            db.add(VerificationScenarioStateRow(
                **scope.model_dump(), generation=1, scenario_sha256=canonical_scenario_sha256(digest),
                verification_method=method,
            ))
            expected_version = spec.version
            await db.commit()

        reservation = await CommunityVerificationReservationPort(db_factory).reserve(
            VerificationReservationRequest(
                scope, canonical_scenario_sha256(digest), method, USER, actor_kind, expected_version,
            )
        )
        basis = {
            "source_ref": "fixture://scenario-lifecycle",
            "revision": "a" * 40,
            "runner_ref": "pytest-scenario-lifecycle",
            "test_ids": ["test_scenario_lifecycle.fixture_observation"],
        }
        addressed = {
            "board_id": scope.board_id, "spec_id": scope.spec_id,
            "scenario_id": scope.scenario_id, "scenario_sha256": digest,
        }
        manifest = {
            "schema_version": SCHEMA, "purpose": "test_scenario_evidence", **addressed,
            "execution_basis": basis,
        }
        raw, reference = _persist_inline_manifest(manifest, ledger=ledger)

        def observe(*_):
            return ProductExecutionObservation(
                "scenario-lifecycle-observation", "passed",
                ({"name": "scenario", "expected": "ready", "observed": "ready", "status": "passed"},),
                "2026-07-14T15:00:00Z",
            )

        return await _execute_validated_manifest_and_build_evidence_v2(
            manifest=raw, canonical_ref=reference, normalized_manifest=manifest,
            **addressed, status="passed", actor_id=USER, executor=observe, ledger=ledger,
            environment="pytest", execution_basis=basis, verification_context=reservation.context,
        )

    register_verification_currentness_store_factory(CommunityVerificationCurrentnessStore)
    register_test_evidence_write_verifier(CommunityTestEvidenceWriteVerifier(ledger=ledger))
    yield issue
    reset_test_evidence_write_verifier_for_tests()
    reset_verification_currentness_store_factory_for_tests()


async def _seed_spec(
    db_factory,
    *,
    status: SpecStatus = SpecStatus.DRAFT,
    scenarios: list | None = None,
    acs: list | None = None,
    skip_evidence: bool = False,
    locked: bool = False,
    card_scenarios: list | None = None,
    card_status: CardStatus = CardStatus.NOT_STARTED,
) -> tuple[str, str, str]:
    """Seed a board + spec (and optionally one card linking ``card_scenarios``)."""
    board_id = f"board-{uuid.uuid4()}"
    spec_id = str(uuid.uuid4())
    card_id = str(uuid.uuid4())
    async with db_factory() as db:
        settings = {"skip_test_evidence_global": True} if skip_evidence else {}
        db.add(Board(id=board_id, name="TSL", owner_id=USER, settings=settings))
        spec_kwargs = dict(
            id=spec_id,
            board_id=board_id,
            title="S",
            status=status,
            created_by=USER,
            functional_requirements=[{"id": "fr_one", "text": "FR1"}],
            acceptance_criteria=acs
            if acs is not None
            else [{"id": "ac_one", "text": "AC one", "status": "active"}],
            test_scenarios=[{"scenario_type": "integration", **item} for item in (scenarios or [])],
            architecture_adoption={"contract_version": "architecture-adoption/v1", "board_id": board_id, "spec_id": spec_id, "adopted_in_edition": 1, "actor_id": USER, "inherited_resource_ids": []},
        )
        if locked:
            spec_kwargs["validations"] = [{"id": "val_x", "outcome": "success"}]
            spec_kwargs["current_validation_id"] = "val_x"
        db.add(Spec(**spec_kwargs))
        if card_scenarios is not None:
            db.add(
                Card(
                    id=card_id,
                    board_id=board_id,
                    spec_id=spec_id,
                    title="T",
                    status=card_status,
                    card_type=CardType.TEST,
                    created_by=USER,
                    test_scenario_ids=card_scenarios,
                )
            )
        await record_native_subject_authority(db)
        # Scenarios are separate version-fenced policy subjects in the native
        # contract; their authority is not inferred from the parent Spec.
        from datetime import datetime, timezone
        from pulse_lite.adapters.sqlalchemy_semantic_guideline_assessment import (
            CommunitySqlAlchemySemanticGuidelineAssessment,
        )
        from core.domain.guideline_policy import PolicyEntityType
        from core.domain.quality_canonicalization import canonical_sha256
        adapter = CommunitySqlAlchemySemanticGuidelineAssessment(db)
        for scenario in scenarios or []:
            await adapter.record_semantic_subject_mutation(
                board_id=board_id, entity_type=PolicyEntityType.TEST_SCENARIO,
                subject_id=scenario["id"], actor_id=USER,
                idempotency_key=f"native-scenario-fixture:{spec_id}:{scenario['id']}",
                request_digest=canonical_sha256(scenario),
                changed_at=datetime.now(timezone.utc),
            )
        await db.commit()
    return board_id, spec_id, card_id


async def _mark_card_resources_na(db, board_id: str, card_id: str) -> None:
    service = ResourceGateService(db)
    for resource_type in ("architecture", "mockup", "knowledge_base"):
        await service.mark_not_applicable(
            board_id,
            "card",
            card_id,
            resource_type,
            USER,
            justification=f"{resource_type} is intentionally not applicable in this lifecycle test.",
            source_channel="ui",
        )


# ====================================================================
# TC-1 — leaf single-source + anti-cycle import
# ====================================================================


def test_leaf_exports_and_local_copies_removed():
    # ts_0547ae44
    import core.mcp.server as server
    import core.services.main as main
    import core.services.test_scenario_lifecycle as leaf

    for name in (
        "EVIDENCE_REQUIRED_KEYS",
        "GATED_STATUSES",
        "VALID_SCENARIO_STATUSES",
        "SEMANTIC_FIELDS",
        "COSMETIC_FIELDS",
        "validate_test_scenario_evidence",
        "scenario_has_required_evidence",
        "require_test_scenario_status_mutable",
    ):
        assert hasattr(leaf, name), name

    # The duplicated copies are gone from their old homes.
    assert not hasattr(server, "_validate_evidence")
    assert not hasattr(server, "_EVIDENCE_REQUIRED_KEYS")
    assert not hasattr(main, "_test_scenario_has_required_evidence")


def test_services_main_does_not_import_mcp_server():
    # ts_92e31fdb — no inverted dependency services -> mcp.server
    import core.services.main as main

    tree = ast.parse(inspect.getsource(main))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
    offenders = [m for m in imported if m and m.startswith("core.mcp")]
    assert offenders == [], f"services.main must not import mcp: {offenders}"


# ====================================================================
# TC-2 — update_spec is not a scenario lifecycle writer
# ====================================================================


def test_write_schema_closes_test_scenario_status_taxonomy():
    scenario = ScenarioWrite(id="ts_closed", title="Closed taxonomy")
    assert scenario.model_dump()["status"] == "draft"

    with pytest.raises(ValueError):
        ScenarioWrite(
            id="ts_unknown",
            title="Unknown status",
            status="invented",
        )


async def test_update_spec_rejects_gated_without_evidence_transition_and_new(
    db_factory,
):
    # ts_5d2e7aa5
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}]
    )
    # (A) transition ready -> passed without evidence
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(
            ValueError,
            match="test_scenario_status_requires_scoped_update",
        ):
            await svc.update_spec(
                spec_id,
                USER,
                SpecUpdate(
                    test_scenarios=[{"id": "ts_a", "title": "A", "status": "passed"}]
                ),
            )
    # (B) NEW scenario already passed without evidence (no old_s)
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(
            ValueError,
            match="test_scenario_status_requires_scoped_update",
        ):
            await svc.update_spec(
                spec_id,
                USER,
                SpecUpdate(
                    test_scenarios=[
                        {"id": "ts_a", "title": "A", "status": "ready"},
                        {"id": "ts_new", "title": "New", "status": "passed"},
                    ]
                ),
            )


async def test_update_spec_rejects_board_wide_test_scenario_identity_conflict(
    db_factory,
):
    board_id, first_spec_id, _card_id = await _seed_spec(
        db_factory,
        scenarios=[{"id": "ts_unique", "title": "First", "status": "ready"}],
    )
    second_spec_id = str(uuid.uuid4())
    async with db_factory() as db:
        db.add(
            Spec(
                id=second_spec_id,
                board_id=board_id,
                title="Second",
                status=SpecStatus.DRAFT,
                created_by=USER,
                functional_requirements=[{"id": "fr_one", "text": "FR1"}],
                acceptance_criteria=[
                    {"id": "ac_two", "text": "AC two", "status": "active"}
                ],
                test_scenarios=[],
            )
        )
        await db.commit()

    async with db_factory() as db:
        with pytest.raises(ValueError, match="test_scenario_identity_conflict"):
            await SpecService(db).update_spec(
                second_spec_id,
                USER,
                SpecUpdate(
                    test_scenarios=[
                        {
                            "id": "ts_unique",
                            "title": "Conflicting",
                            "status": "ready",
                        }
                    ]
                ),
            )

        first = await db.get(Spec, first_spec_id)
        second = await db.get(Spec, second_spec_id)
        assert first is not None
        assert second is not None
        assert second.test_scenarios == []


async def test_update_spec_rejects_duplicate_scenario_ids_inside_candidate(
    db_factory,
):
    _board_id, spec_id, _card_id = await _seed_spec(db_factory, scenarios=[])
    async with db_factory() as db:
        with pytest.raises(ValueError, match="test_scenario_identity_conflict"):
            await SpecService(db).update_spec(
                spec_id,
                USER,
                SpecUpdate(
                    test_scenarios=[
                        {"id": "ts_dup", "title": "One", "status": "ready"},
                        {"id": "ts_dup", "title": "Two", "status": "ready"},
                    ]
                ),
            )


async def test_update_spec_rejects_gated_transition_even_with_evidence(db_factory):
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}]
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(
            ValueError,
            match="test_scenario_status_requires_scoped_update",
        ):
            await svc.update_spec(
                spec_id,
                USER,
                SpecUpdate(
                    test_scenarios=[
                        {
                            "id": "ts_a",
                            "title": "A",
                            "status": "passed",
                            "evidence": _VALID_EVIDENCE,
                        }
                    ]
                ),
            )


async def test_update_spec_skip_flag_does_not_bypass_scoped_status_writer(
    db_factory,
    caplog,
):
    # ts_f25daf3d
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        skip_evidence=True,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with caplog.at_level(logging.INFO, logger="okto_pulse.spec.test_scenario"):
            with pytest.raises(
                ValueError,
                match="test_scenario_status_requires_scoped_update",
            ):
                await svc.update_spec(
                    spec_id,
                    USER,
                    SpecUpdate(
                        test_scenarios=[
                            {"id": "ts_a", "title": "A", "status": "passed"}
                        ]
                    ),
                )
    assert not any("evidence_gate_skipped" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("evidence", [None, {"last_run_at": "2026-10-01T12:00:00Z", "output_snippet": "passed"}])
async def test_unchanged_persisted_invalid_evidence_cannot_bypass_current_gate(db_factory, evidence):
    original = {"id": "ts_a", "title": "A", "status": "passed", "scenario_type": "integration", "evidence": evidence}
    _, spec_id, _ = await _seed_spec(db_factory, scenarios=[original])
    async with db_factory() as db:
        with pytest.raises(ValueError, match="evidence_required"):
            await SpecService(db).update_spec(spec_id, USER, SpecUpdate(test_scenarios=[original]))
        await db.commit()
    async with db_factory() as db:
        assert (await SpecService(db).get_spec(spec_id)).test_scenarios == [original]


# ====================================================================
# TC-3 — update_test_scenario (body / clear / no-status / invalidation)
# ====================================================================


def test_update_test_scenario_does_not_accept_status():
    # ts_4e5c1170 — status is structurally absent from the handler
    sig = inspect.signature(SpecService.update_test_scenario)
    assert "status" not in sig.parameters


async def test_update_test_scenario_edits_body_and_clears(db_factory):
    # ts_4e5c1170
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        scenarios=[
            {
                "id": "ts_a",
                "title": "A",
                "status": "ready",
                "given": "old g",
                "notes": "keep?",
                "linked_criteria": ["ac_one"],
            }
        ],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.update_test_scenario(
            spec_id,
            USER,
            "ts_a",
            given="new g",
            title="A2",
            clear=["notes", "linked_criteria"],
        )
    assert set(result["updated_fields"]) == {
        "given",
        "title",
        "notes",
        "linked_criteria",
    }
    async with db_factory() as db:
        svc = SpecService(db)
        spec = await svc.get_spec(spec_id)
    sc = spec.test_scenarios[0]
    assert sc["given"] == "new g" and sc["title"] == "A2"
    assert sc["notes"] == "" and sc["linked_criteria"] == []
    assert sc["status"] == "ready"  # omitted/untouched field preserved
    assert sc.get("when", "") == ""  # never-set field stays absent/empty


async def test_update_test_scenario_resolves_linked_criteria(db_factory):
    # ts_4e5c1170 — reuse resolve_linked_criteria_to_ids
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}]
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(ValueError, match="unresolved_criteria"):
            await svc.update_test_scenario(spec_id, USER, "ts_a", linked_criteria=["0"])
        assert not (await svc.get_spec(spec_id)).test_scenarios[0].get("linked_criteria")
        await svc.update_test_scenario(spec_id, USER, "ts_a", linked_criteria=["ac_one"])
        spec = await svc.get_spec(spec_id)
    assert spec.test_scenarios[0]["linked_criteria"] == ["ac_one"]


async def test_last_criterion_removal_survives_delayed_event_and_queue_preparation(db_factory):
    """The event wakes the owner; the worker reads the latest relational links."""
    from sqlalchemy import select
    from sqlalchemy_test_models import ConsolidationQueue, DomainEventRow
    from core.application.processors.consolidation import _prepare_deterministic_projection
    from core.events.handlers.consolidation_enqueuer import ConsolidationEnqueuer
    from core.events.types import SpecSemanticChanged
    from core.ports.structured_spec import register_structured_spec_store
    from pulse_lite.adapters.sqlalchemy_structured_spec import CommunitySqlAlchemyStructuredSpecStore

    # This exercises the current worker, including architecture classification
    # reads. The narrow CRUD fake does not implement that projection contract.
    register_structured_spec_store(CommunitySqlAlchemyStructuredSpecStore())

    board_id, spec_id, _ = await _seed_spec(db_factory,
        scenarios=[{'id': 'ts_a', 'title': 'A', 'status': 'ready', 'linked_criteria': []}])
    async with db_factory() as db:
        await SpecService(db).update_test_scenario(spec_id, USER, 'ts_a', linked_criteria=['ac_one'])
    async with db_factory() as db:
        old_row = (await db.execute(select(DomainEventRow).where(
            DomainEventRow.board_id == board_id,
            DomainEventRow.event_type == 'spec.semantic_changed',
        ))).scalar_one()
        delayed = SpecSemanticChanged(board_id=board_id, actor_id=USER,
            event_id=old_row.id, occurred_at=old_row.occurred_at, **old_row.payload_json)
    async with db_factory() as db:
        await SpecService(db).update_test_scenario(spec_id, USER, 'ts_a', clear=['linked_criteria'])
    async with db_factory() as db:
        # Deliver the addition event only after the removal committed. Neither
        # the event payload nor a retained proposal may resurrect the old link.
        await ConsolidationEnqueuer().handle(delayed, db)
        await db.commit()
    async with db_factory() as db:
        queued = (await db.execute(select(ConsolidationQueue).where(
            ConsolidationQueue.board_id == board_id,
            ConsolidationQueue.artifact_type == 'spec',
            ConsolidationQueue.artifact_id == spec_id,
        ))).scalar_one()
        assert queued.status == 'pending'
        prepared = await _prepare_deterministic_projection(db, queued)
        assert isinstance(prepared, tuple)
        result, _artifact = prepared
        owned = [intent for intent in result.relational_projection_active_set_intents
            if intent.namespace == 'scenario_criteria']
        assert len(owned) == 1 and owned[0].owner_id == spec_id
        assert owned[0].active_edges == ()
        assert not any(edge.edge_type == 'tests' for edge in result.edges)
        assert queued.status == 'pending'  # Preparation is not graph commit or ACK.


async def test_update_test_scenario_unresolved_criteria_fails_closed(db_factory):
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}]
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(ValueError, match="unresolved_criteria"):
            await svc.update_test_scenario(
                spec_id, USER, "ts_a", linked_criteria=["ghost"]
            )


async def test_ambiguous_criteria_edit_preserves_persisted_scenario_and_evidence(db_factory):
    from copy import deepcopy

    original = {
        "id": "ts_a", "title": "Original", "status": "passed",
        "scenario_type": "integration",
        "linked_criteria": ["ac_one"], "evidence": dict(_VALID_EVIDENCE),
    }
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[deepcopy(original)],
        acs=[{"id": "ac_one", "text": "Repeated"}, {"id": "ac_two", "text": "Repeated"}],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(ValueError, match="unresolved_criteria"):
            await svc.update_test_scenario(
                spec_id, USER, "ts_a", title="Must not persist", linked_criteria=["Repeated"]
            )
        # Commit explicitly: rejection must not leave a partially dirty entity.
        await db.commit()
    async with db_factory() as db:
        persisted = await SpecService(db).get_spec(spec_id)
        assert persisted.test_scenarios == [original]


async def test_semantic_edit_invalidates_evidence_cosmetic_preserves(db_factory):
    # ts_57e928b8
    base = {
        "id": "ts_a",
        "title": "A",
        "status": "passed",
        "given": "g",
        "evidence": dict(_VALID_EVIDENCE),
    }
    # (A) semantic edit (given) invalidates
    _b, spec_id, _c = await _seed_spec(db_factory, scenarios=[dict(base)])
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.update_test_scenario(spec_id, USER, "ts_a", given="changed")
        assert result["evidence_invalidated"] is True
        spec = await svc.get_spec(spec_id)
    sc = spec.test_scenarios[0]
    assert sc["status"] == "ready" and not sc.get("evidence")

    # (B) cosmetic edit (title) preserves status + evidence
    _b2, spec_id2, _c2 = await _seed_spec(db_factory, scenarios=[dict(base)])
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.update_test_scenario(
            spec_id2, USER, "ts_a", title="A-renamed"
        )
        assert result["evidence_invalidated"] is False
        spec = await svc.get_spec(spec_id2)
    sc = spec.test_scenarios[0]
    assert (
        sc["status"] == "passed"
        and sc["evidence"]["last_run_at"] == _VALID_EVIDENCE["last_run_at"]
    )


# ====================================================================
# TC-4 — content-lock on update + delete
# ====================================================================


async def test_draft_reopen_allows_update_and_delete_after_previous_validation(
    db_factory,
):
    # Returning to Draft starts a new human validation cycle. Historical
    # validation rows cannot keep semantic authoring locked.
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.DRAFT,
        locked=True,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.update_test_scenario(
            spec_id, USER, "ts_a", title="updated in draft"
        )
        assert result["updated_fields"] == ["title"]
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.delete_test_scenario(spec_id, USER, "ts_a")
        assert result["scenario_id"] == "ts_a"


# ====================================================================
# TC-5 — delete cascade (no orphan)
# ====================================================================


async def test_delete_test_scenario_cascade_no_orphan(db_factory):
    # ts_9de4528d
    board_id, spec_id, card_id = await _seed_spec(
        db_factory,
        scenarios=[
            {"id": "ts_a", "title": "A", "status": "ready"},
            {"id": "ts_b", "title": "B", "status": "ready"},
        ],
        card_scenarios=["ts_a", "ts_b"],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        result = await svc.delete_test_scenario(spec_id, USER, "ts_a")
    assert result["cards_unlinked"] == [card_id]
    async with db_factory() as db:
        svc = SpecService(db)
        spec = await svc.get_spec(spec_id)
        card = await db.get(Card, card_id)
    assert [s["id"] for s in spec.test_scenarios] == ["ts_b"]
    assert card.test_scenario_ids == ["ts_b"]  # no orphan


async def test_delete_test_scenario_not_found(db_factory):
    _b, spec_id, _c = await _seed_spec(
        db_factory, scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}]
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(ValueError, match="scenario_not_found"):
            await svc.delete_test_scenario(spec_id, USER, "ts_ghost")


async def test_delete_spec_removes_only_its_scenario_ids_from_surviving_card(
    db_factory,
):
    _board_id, spec_id, card_id = await _seed_spec(
        db_factory,
        scenarios=[
            {"id": "ts_a", "title": "A", "status": "ready"},
            {"id": "ts_b", "title": "B", "status": "ready"},
        ],
        card_scenarios=["ts_a", "foreign_scenario", "ts_b"],
    )

    async with db_factory() as db:
        assert await SpecService(db).delete_spec(spec_id, USER)
        await db.commit()

    async with db_factory() as db:
        card = await db.get(Card, card_id)
        assert card is not None
        assert card.spec_id is None
        assert card.test_scenario_ids == ["foreign_scenario"]


# ====================================================================
# TC-6 — status guard (in_progress allowed, locked specs need executable test card)
# ====================================================================


async def test_status_allowed_in_progress_blocked_validated_done(db_factory, issued_scenario_evidence):
    # ts_29836555
    scenarios = [{"id": "ts_a", "title": "A", "status": "ready"}]

    # in_progress (locked by a passed validation) — still allowed, proving the
    # guard is by STATUS and NOT the content-lock.
    _b, ip_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.IN_PROGRESS,
        locked=True,
        scenarios=list(scenarios),
    )
    evidence = await issued_scenario_evidence(ip_id, "ts_a")
    async with db_factory() as db:
        svc = SpecService(db)
        res = await svc.set_test_scenario_status(
            ip_id, USER, "ts_a", "passed", evidence, actor_kind="user",
        )
        assert res["new_status"] == "passed"

    for blocked_status in (SpecStatus.VALIDATED, SpecStatus.DONE):
        _b, sid, _c = await _seed_spec(
            db_factory, status=blocked_status, scenarios=list(scenarios)
        )
        async with db_factory() as db:
            svc = SpecService(db)
            with pytest.raises(StatusNotMutableError):
                await svc.set_test_scenario_status(
                    sid, USER, "ts_a", "passed", _VALID_EVIDENCE
                )


@pytest.mark.parametrize("locked_status", [SpecStatus.VALIDATED, SpecStatus.DONE])
async def test_status_allowed_on_locked_spec_when_scenario_has_executable_test_card(
    db_factory,
    locked_status: SpecStatus,
    issued_scenario_evidence,
):
    # Regression for post-lock / post-done regression evidence: status changes
    # are operational evidence, not semantic spec edits, but only after a real
    # test card is linked and has entered execution/review.
    board_id, spec_id, card_id = await _seed_spec(
        db_factory,
        status=locked_status,
        locked=locked_status == SpecStatus.VALIDATED,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
        card_scenarios=["ts_a"],
        card_status=CardStatus.VALIDATION,
    )
    evidence = await issued_scenario_evidence(spec_id, "ts_a")
    async with db_factory() as db:
        svc = SpecService(db)
        res = await svc.set_test_scenario_status(
            spec_id, USER, "ts_a", "passed", evidence, actor_kind="user",
        )
        assert res["new_status"] == "passed"

    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        card = await db.get(Card, card_id)
        scenario = next(sc for sc in spec.test_scenarios if sc["id"] == "ts_a")
        assert scenario["status"] == "passed"
        assert scenario["evidence"] == evidence
        assert spec.status == locked_status
        if locked_status == SpecStatus.VALIDATED:
            assert spec.current_validation_id == "val_x"
        assert card.test_scenario_ids == ["ts_a"]


async def test_status_still_blocked_on_done_spec_when_test_card_not_executable(
    db_factory,
):
    _b, spec_id, _card_id = await _seed_spec(
        db_factory,
        status=SpecStatus.DONE,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
        card_scenarios=["ts_a"],
        card_status=CardStatus.NOT_STARTED,
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(StatusNotMutableError):
            await svc.set_test_scenario_status(
                spec_id, USER, "ts_a", "passed", _VALID_EVIDENCE
            )


async def test_done_spec_test_card_can_record_evidence_then_move_done(
    db_factory, issued_scenario_evidence, monkeypatch,
):
    # Regression for the observed catch-22: a done spec's residual/regression
    # test card must be closable without reopening the spec when the scenario is
    # already linked to that executable test card.
    board_id, spec_id, card_id = await _seed_spec(
        db_factory,
        status=SpecStatus.DONE,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
        card_scenarios=["ts_a"],
        card_status=CardStatus.VALIDATION,
    )
    evidence = await issued_scenario_evidence(spec_id, "ts_a")
    from core.ports.relational_application import require_relational_application_adapter
    from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore

    monkeypatch.setattr(
        type(require_relational_application_adapter()), "lite_progress_completion",
        lambda _adapter, session: CommunityLiteProgressStore(session), raising=False,
    )
    async with db_factory() as db:
        await _mark_card_resources_na(db, board_id, card_id)
        store = CommunityLiteProgressStore(db)
        before_revision = await store.card_revision(board_id=board_id, card_id=card_id)
        await SpecService(db).set_test_scenario_status(
            spec_id,
            USER,
            "ts_a",
            "passed",
            evidence,
            actor_kind="user",
        )
        assert await store.card_revision(board_id=board_id, card_id=card_id) == before_revision + 1
        scope = await store.authored_scope(board_id=board_id, spec_id=spec_id)
        progress = await store.project(scope, board_id=board_id, spec_id=spec_id, card_id=card_id)
        assert (progress.validation.completed, progress.validation.total) == (1, 1)
        board_source, = [source async for source in store.board_spec_progress(board_id)]
        assert board_source.progress.validation == progress.validation
        moved = await CardService(db).move_card(
            card_id,
            USER,
            CardMove(
                status=CardStatus.DONE,
                conclusion="Residual test evidence was recorded against the locked spec scenario.",
                completeness=100,
                completeness_justification="Scenario status and evidence are complete.",
                drift=0,
                drift_justification="No deviation from the original test reconciliation scope.",
            ),
        )
        assert moved.status == CardStatus.DONE

    async with db_factory() as db:
        spec = await db.get(Spec, spec_id)
        scenario = next(sc for sc in spec.test_scenarios if sc["id"] == "ts_a")
        assert scenario["status"] == "passed"
        assert scenario["evidence"] == evidence
        assert spec.status == SpecStatus.DONE


async def test_native_and_declared_scenario_progress_follow_current_scope(db_factory, issued_scenario_evidence):
    from core.application.use_cases.base import ActorContext
    from pulse_lite.adapters.sqlalchemy_lite_progress import CommunityLiteProgressStore

    board_id, spec_id, card_id = await _seed_spec(
        db_factory,
        status=SpecStatus.IN_PROGRESS,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
        card_scenarios=["ts_a"],
        card_status=CardStatus.IN_PROGRESS,
    )
    evidence = await issued_scenario_evidence(spec_id, "ts_a")
    async with db_factory() as db:
        store = CommunityLiteProgressStore(db)
        scope = await store.authored_scope(board_id=board_id, spec_id=spec_id)
        declared = {
            "actor": ActorContext(USER, "service", actor_kind="user"),
            "board_id": board_id, "spec_id": spec_id, "card_id": card_id,
            "kind": "scenario", "item_id": "ts_a", "subject_digest": scope.scenarios["ts_a"].digest,
        }
        await store.record_result(**declared, result={"status": "failed"})
        await db.commit()

        await SpecService(db).set_test_scenario_status(
            spec_id, USER, "ts_a", "passed", evidence, actor_kind="user",
        )
        progress = await store.project(scope, board_id=board_id, spec_id=spec_id)
        assert progress.validation.completed == 1

        await store.record_result(**declared, result={"status": "failed"})
        await db.commit()
        progress = await store.project(scope, board_id=board_id, spec_id=spec_id)
        assert progress.validation.completed == 0
        assert next(item for item in progress.items if item.kind == "scenario").status == "failed"
        source, = [item async for item in store.board_spec_progress(board_id)]
        assert source.progress == progress

        spec = await db.get(Spec, spec_id)
        spec.test_scenarios = [dict(spec.test_scenarios[0], given="New conditions require a new observation")]
        await db.commit()
        changed = await store.authored_scope(board_id=board_id, spec_id=spec_id)
        progress = await store.project(changed, board_id=board_id, spec_id=spec_id)
        assert progress.validation.completed == 0
        assert next(item for item in progress.items if item.kind == "scenario").status == "stale"


async def test_status_rejects_gated_without_evidence(db_factory):
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.APPROVED,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    async with db_factory() as db:
        svc = SpecService(db)
        with pytest.raises(ValueError, match="evidence_required"):
            await svc.set_test_scenario_status(spec_id, USER, "ts_a", "passed", None)


# ====================================================================
# TC-7 — scoped status path + REST endpoint
# ====================================================================


async def test_status_path_does_not_call_update_spec(db_factory, monkeypatch, issued_scenario_evidence):
    # ts_144b47eb — scoped path bypasses update_spec AND the content-lock.
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.IN_PROGRESS,
        locked=True,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    evidence = await issued_scenario_evidence(spec_id, "ts_a")
    async with db_factory() as db:
        svc = SpecService(db)

        async def _boom(*a, **k):
            raise AssertionError("status path must not call update_spec")

        monkeypatch.setattr(SpecService, "update_spec", _boom)
        res = await svc.set_test_scenario_status(
            spec_id, USER, "ts_a", "passed", evidence, actor_kind="user",
        )
        assert res["new_status"] == "passed"


async def test_status_path_preserves_non_target_scenarios(db_factory, issued_scenario_evidence):
    # ts_144b47eb — non-target scenarios stay semantically identical.
    other = {
        "id": "ts_y",
        "scenario_type": "integration",
        "title": "Y",
        "status": "ready",
        "given": "g",
        "when": "w",
        "then": "t",
    }
    _b, spec_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.APPROVED,
        scenarios=[{"id": "ts_x", "title": "X", "status": "ready"}, dict(other)],
    )
    evidence = await issued_scenario_evidence(spec_id, "ts_x")
    async with db_factory() as db:
        svc = SpecService(db)
        await svc.set_test_scenario_status(
            spec_id, USER, "ts_x", "passed", evidence, actor_kind="user",
        )
    async with db_factory() as db:
        svc = SpecService(db)
        spec = await svc.get_spec(spec_id)
    by_id = {s["id"]: s for s in spec.test_scenarios}
    assert by_id["ts_x"]["status"] == "passed"
    assert by_id["ts_y"] == other  # untouched, byte-for-byte


async def test_exact_status_replay_skips_persistence(db_factory, monkeypatch):
    """An exact operational replay must not invalidate policy compliance."""
    _board_id, spec_id, _card_id = await _seed_spec(
        db_factory,
        status=SpecStatus.APPROVED,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )

    async def _unexpected_commit(_db):
        raise AssertionError("an exact replay must not persist or commit")

    monkeypatch.setattr(
        "core.services.main._application_commit",
        _unexpected_commit,
    )
    async with db_factory() as db:
        result = await SpecService(db).set_test_scenario_status(
            spec_id,
            USER,
            "ts_a",
            "ready",
            None,
        )
        assert result["old_status"] == result["new_status"] == "ready"


@pytest_asyncio.fixture
async def rest_client(db_factory):
    from pulse_lite.api.specs import router as specs_router

    _b, approved_id, _c = await _seed_spec(
        db_factory,
        status=SpecStatus.APPROVED,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    _b2, validated_id, _c2 = await _seed_spec(
        db_factory,
        status=SpecStatus.VALIDATED,
        scenarios=[{"id": "ts_a", "title": "A", "status": "ready"}],
    )
    app = FastAPI()
    app.include_router(specs_router, prefix="/api/v1")

    async def _override_db():
        async with db_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[_auth_mod.require_user] = lambda: USER
    app.dependency_overrides[_auth_mod.get_realm_id] = lambda: "local"
    return TestClient(app), approved_id, validated_id


async def test_rest_status_endpoint_gate_and_scoped(rest_client, issued_scenario_evidence):
    # ts_144b47eb — REST PATCH rejects passed without evidence (422), accepts with.
    client, spec_id, _validated = rest_client
    base = f"/api/v1/specs/{spec_id}/scenarios/ts_a/status"

    resp = client.patch(base, json={"status": "passed"})
    assert resp.status_code == 422, resp.text

    evidence = await issued_scenario_evidence(spec_id, "ts_a", actor_kind="human")
    resp = client.patch(base, json={"status": "passed", "evidence": evidence})
    assert resp.status_code == 200, resp.text
    assert resp.json()["scenario"]["status"] == "passed"


def test_rest_status_endpoint_blocks_validated(rest_client):
    # ts_29836555 / ts_144b47eb — arbitrary status change on a validated spec
    # with no executable linked test card → 409.
    client, _approved, validated_id = rest_client
    resp = client.patch(
        f"/api/v1/specs/{validated_id}/scenarios/ts_a/status",
        json={"status": "passed", "evidence": _VALID_EVIDENCE},
    )
    assert resp.status_code == 409, resp.text
