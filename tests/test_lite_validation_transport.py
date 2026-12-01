import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import func, select, text

from core.application.use_cases.base import ActorContext
from core.domain.enums import BugSeverity, CardStatus, CardType, SpecStatus
from core.domain.guideline_policy import PolicyEntityType
from core.domain.realm import RealmScope
from core.domain.spec_planning import SpecPlanningManifest
from core.mcp import server as native_mcp
from core.models.schemas import project_task_validation_public
from core.ports.relational_application import register_relational_application_adapter
from core.ports.validation_cycle import register_validation_cycle_reader
from pulse_lite.adapters.composition import configure_community_kg_registry
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import (
    Board, Card, LiteMutationReceiptRow, Spec, SpecValidationOperationReceiptRow,
)
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.adapters.sqlalchemy_validation_cycle import CommunitySqlAlchemyValidationCycleReader
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.router import api_router
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from spec_validation_fixtures import native_validation
from test_lite_completion import _record_subject
from test_lite_mcp_spec_children import _draft_spec
from test_spec_planning_lint_parity import _validation_payload


@pytest.fixture
async def validation_transports(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'validation.db'}")
    factory = runtime.session_factory
    await initialize_current_schema(runtime.engine, current_schema_contract())
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"),
        kg_embedding_mode="stub", kg_embedding_dim=8,
    )
    register_community_relational_effects(settings=settings)
    configure_community_kg_registry(factory, settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    register_validation_cycle_reader(CommunitySqlAlchemyValidationCycleReader(factory))

    principal = await LocalAuthProvider().authenticate(None)
    current = ActorContext(
        principal.subject, "mcp", actor_kind="agent", board_id="work", realm_id="local",
        permissions=_BOARD_OPERATIONS,
    )
    uow_factory = CommunityUnitOfWorkFactory(factory)

    async def authorize(board_id):
        return current if board_id == current.board_id else None

    app = FastAPI()
    app.include_router(api_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=uow_factory)
    app.dependency_overrides[get_current_principal] = lambda: principal
    agent = SimpleNamespace(agent_id=principal.subject, agent_name=principal.claims["name"],
                            realm_id="local", permissions=None)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=agent))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uow_factory)

    def validation(identity, edition, **fields):
        return native_validation(identity, edition, board_id="work", spec_id="spec", **fields)

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Validation", owner_id=principal.subject, realm_id="local", settings={
                    "require_full_context_for_critical_actions": False, "reviewer_separation_mode": "off",
                }),
                Board(id="other", name="Other", owner_id=principal.subject, realm_id="local"),
            ])
            await session.flush()
            spec = _draft_spec(
                current, "spec", edition=2, current_validation_id="current",
                validations=[
                    validation("before", 1, is_current=False, created_at="2026-10-01T12:00:00Z"),
                    validation("previous", 1, is_current=False, created_at="2026-10-02T12:00:00Z"),
                    validation("current", 2, head_revision=2, created_at="2026-10-03T12:00:00Z"),
                ],
            )
            session.add_all([
                spec,
                Card(id="task", board_id="work", title="Validation subject",
                     status=CardStatus.VALIDATION, created_by=principal.subject),
                Card(id="foreign", board_id="other", title="Foreign subject", created_by=principal.subject),
            ])
            await session.flush()
            await _record_subject(session, board="work", kind=PolicyEntityType.CARD, identity="task", change="seed")
            task = await session.get(Card, "task")
            version = task.policy_version
        async with (
            Client(build_lite_mcp_host(authorize, lambda actor: uow_factory(actor=actor))) as mcp,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as rest,
        ):
            yield mcp, rest, current, factory, version
    finally:
        await runtime.engine.dispose()


@pytest.mark.asyncio
async def test_card_conclusions_and_regression_scenario_selection_across_transports(validation_transports):
    _, rest, actor, factory, _ = validation_transports
    linked = {
        "id": "ts_existing", "title": "Keep the delivery status", "given": "A saved item",
        "when": "It opens", "then": "The status is shown", "linked_task_ids": ["regression-origin"],
    }
    kept = {**linked, "id": "ts_keep", "title": "Keep the item", "linked_task_ids": []}
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add(_draft_spec(actor, "regression-spec", test_scenarios=[linked, kept]))
        await session.flush()
        session.add(Card(
            id="regression-origin", board_id="work", spec_id="regression-spec", title="Display status",
            test_scenario_ids=["ts_existing"], created_by=actor.actor_id,
        ))
        session.add(Card(
            id="regression-affected", board_id="work", spec_id="regression-spec", title="Retain the item",
            test_scenario_ids=["ts_keep"], created_by=actor.actor_id,
        ))
        await session.flush()
        session.add(Card(
            id="regression-bug", board_id="work", spec_id="regression-spec", title="Restore the saved state",
            origin_task_id="regression-origin", card_type=CardType.BUG, severity=BugSeverity.MAJOR,
            status=CardStatus.DONE, created_by=actor.actor_id, expected_behavior="Saved status remains visible",
            observed_behavior="Status was hidden", steps_to_reproduce="Reopen the item", action_plan="Restore the label",
            conclusions=[{
                "text": "Restored the status label", "author_id": actor.actor_id, "created_at": "2026-10-01T12:00:00Z",
                "completeness": 100, "completeness_justification": "Label visible again",
                "drift": 0, "drift_justification": "Kept the same state", "source": "move_to_done",
                "impact_evidence": {"invalid_legacy_block": True},
            }],
        ))

    bug_path = "/api/v1/cards/regression-bug"
    stored = await rest.get(bug_path)
    assert stored.status_code == 200, stored.text
    old_conclusions = json.loads(await native_mcp.okto_pulse_get_task_conclusions.fn(
        board_id="work", card_id="regression-bug",
    ))
    assert old_conclusions["conclusions"][0]["impact_evidence"] is None
    assert {field: stored.json()[field] for field in old_conclusions} == old_conclusions
    preview_path = bug_path + "/regression-scenario-candidates"
    for selected, params in (
        (None, {}),
        (["ts_existing", "ts_keep"], {"candidate_scenario_ids": ["ts_existing", "ts_keep"]}),
        ([], {"candidate_scenario_ids": ""}),
    ):
        preview = await rest.get(preview_path, params={"board_id": "work", **params})
        assert preview.status_code == 200, preview.text
        legacy = json.loads(await native_mcp.okto_pulse_resolve_bug_regression_scenarios.fn(
            board_id="work", bug_id="regression-bug", candidate_scenario_ids=selected,
        ))
        assert preview.json() == legacy
        if selected is None:
            assert [item["scenario_id"] for item in legacy["eligible_scenarios"]] == ["ts_existing"]
        if selected == []:
            assert legacy["eligible_scenarios"] == legacy["rejected_scenarios"] == []
    affected = await rest.get(preview_path, params={
        "board_id": "work", "affected_task_ids": " regression-affected ", "candidate_scenario_ids": ["ts_keep"],
    })
    native_affected = json.loads(await native_mcp.okto_pulse_resolve_bug_regression_scenarios.fn(
        board_id="work", bug_id="regression-bug", affected_task_ids=["regression-affected"],
        candidate_scenario_ids=["ts_keep"],
    ))
    assert affected.status_code == 200 and affected.json() == native_affected
    assert [item["scenario_id"] for item in native_affected["eligible_scenarios"]] == ["ts_keep"]

    spec_path = "/api/v1/specs/regression-spec"
    current = await rest.get(spec_path)
    assert current.status_code == 200, current.text
    scope = current.json()
    remove_scenario = {
        "test_scenarios": [scenario for scenario in scope["test_scenarios"] if scenario["id"] != "ts_existing"],
        "expected_spec_version": scope["version"], "expected_scenario_snapshot": scope["scenario_snapshot"],
    }
    stale = await rest.patch(spec_path, json={**remove_scenario, "expected_scenario_snapshot": "0" * 64})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "scenario_snapshot_conflict"
    unchanged = await rest.get("/api/v1/cards/regression-origin")
    assert unchanged.json()["test_scenario_ids"] == ["ts_existing"]
    saved = await rest.patch(spec_path, json=remove_scenario)
    assert saved.status_code == 200, saved.text
    assert [scenario["id"] for scenario in saved.json()["test_scenarios"]] == ["ts_keep"]
    origin = await rest.get("/api/v1/cards/regression-origin")
    assert origin.json()["test_scenario_ids"] == []


@pytest.mark.asyncio
async def test_spec_validation_cycle_and_history_across_transports(validation_transports):
    mcp, rest, actor, _, _ = validation_transports
    scope = {"board_id": "work", "target_type": "spec", "target_id": "spec"}
    native_scope = {"board_id": "work", "spec_id": "spec"}
    ordinary = await mcp.call_tool_mcp("pulse_next", scope)
    assert not ordinary.isError, ordinary.content
    assert "validation_cycle" not in ordinary.structuredContent

    async def cycle(**selectors):
        response = await rest.get("/api/v1/specs/spec/validation-cycle", params=selectors)
        assert response.status_code == 200, response.text
        legacy = json.loads(await native_mcp.okto_pulse_get_spec_validation_cycle.fn(**native_scope, **selectors))
        assert legacy == {"outcome": "success", "data": response.json()}
        result = await mcp.call_tool_mcp("pulse_next", {**scope, "validation_cycle": selectors})
        assert not result.isError, result.content
        assert result.structuredContent == {**ordinary.structuredContent, "validation_cycle": response.json()}
        return response.json()

    default = await cycle()
    assert default["previous_results"] == []
    assert "planning_readiness" not in default
    assert default["planning_manifest"]["edition"] == 2
    assert default["submission_fence"]["expected_head_revision"] == 2
    assert default["current_result"]["result_id"] == "current"
    first = await cycle(include_previous=True, offset=0, limit=1, include_planning=True)
    second = await cycle(include_previous=True, offset=1, limit=1)
    assert first["previous_result_count"] == second["previous_result_count"] == 2
    assert [item["result_id"] for item in first["previous_results"]] == ["previous"]
    assert [item["result_id"] for item in second["previous_results"]] == ["before"]
    assert first["planning_readiness"]["components"]
    assert first["validation_summary"]["edition"] == 2
    for state, offset in (("all", 1), ("previous", 1), ("current", 0)):
        page = dict(lifecycle_state=state, offset=offset, limit=1)
        response = await rest.get("/api/v1/specs/spec/validations", params=page)
        assert response.status_code == 200, response.text
        native = json.loads(await native_mcp.okto_pulse_list_spec_validations.fn(**native_scope, **page))
        assert response.json() == native
        assert len(native["validations"]) == 1 and native["validations"][0]["active"] == (state == "current")

    invalid = await mcp.call_tool_mcp("pulse_next", {**scope, "validation_cycle": {"limit": 101}})
    assert invalid.isError and invalid.structuredContent["error"]["code"] == "VALIDATION_ERROR"
    local_permissions = actor.permissions
    actor.permissions = tuple(flag for flag in local_permissions if flag != "spec.validation.read")
    redacted = await mcp.call_tool_mcp("pulse_next", {
        **scope, "validation_cycle": {"include_previous": True, "include_planning": True},
    })
    assert not redacted.isError, redacted.content
    cycle_result = redacted.structuredContent["validation_cycle"]
    assert "spec_validation" not in cycle_result["visible_sections"]
    assert {"planning_manifest", "submission_fence", "current_result", "previous_results"}.isdisjoint(cycle_result)

    actor.permissions = tuple(flag for flag in local_permissions if flag != "guidelines.assessments.read")
    restricted = await mcp.call_tool_mcp("pulse_next", {
        **scope, "validation_cycle": {"include_planning": True},
    })
    assert not restricted.isError, restricted.content
    cycle_result = restricted.structuredContent["validation_cycle"]
    assert "policy_compliance" not in cycle_result["visible_sections"]
    policy = next(item for item in cycle_result["planning_readiness"]["components"] if item["key"] == "policy_compliance")
    assert policy["state"] == "unavailable" and policy["reason_codes"] == ["read_access_required"]
    assert cycle_result["validation_summary"]["exception_count"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("scope_kind", "scope_id"), [("spec", "spec"), ("board", "work")])
async def test_spec_validation_fails_closed_without_planning_authority(validation_transports, scope_kind, scope_id):
    mcp, rest, _, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec = await session.get(Spec, "spec")
        spec.status = SpecStatus.REVIEW
        board = await session.get(Board, "work")
        board.settings = {**board.settings, "require_spec_validation": True}
        await session.flush()
        await _record_subject(session, board="work", kind=PolicyEntityType.SPEC, identity="spec", change="seed-review")

    next_args = {"board_id": "work", "target_type": "spec", "target_id": "spec", "validation_cycle": {}}
    current = await mcp.call_tool_mcp("pulse_next", next_args)
    assert not current.isError, current.content
    guide = current.structuredContent
    cycle = guide["validation_cycle"]
    fence = cycle["submission_fence"]
    payload = {
        **_validation_payload(),
        "idempotency_key": "missing-planning-authority",
        "expected_planning_manifest": cycle["planning_manifest"],
        "expected_spec_version": fence["expected_subject_version"],
        "expected_validation_edition": fence["expected_validation_edition"],
        "expected_head_revision": fence["expected_head_revision"],
    }
    spec_path = "/api/v1/specs/spec"
    history = await rest.get(f"{spec_path}/validations")
    assert history.status_code == 200, history.text
    assert len(history.json()["validations"]) == 3

    # Simulate lost revision authority in this disposable fixture.
    async with factory.begin() as session:
        await session.execute(text("DROP TRIGGER validation_revision_no_delete"))
        deleted = await session.execute(text(
            "DELETE FROM validation_source_revisions WHERE scope_kind = :kind AND scope_id = :id"
        ), {"kind": scope_kind, "id": scope_id})
        assert deleted.rowcount == 1

    reason = "spec_planning_manifest_unavailable"
    read = await rest.get(f"{spec_path}/validation-cycle")
    assert read.status_code == 503, read.text
    assert read.json() == {"detail": {"error_code": reason, "retryable": False}}
    native_args = {"board_id": "work", "spec_id": "spec"}
    expected_native = {
        "outcome": "error", "error_code": reason, "code": reason,
        "message": "Planning revision authority is unavailable.", "category": "unavailable", "retryable": False,
    }
    native_read = await native_mcp.okto_pulse_get_spec_validation_cycle.fn(**native_args)
    assert json.loads(native_read) == expected_native

    write = await rest.post(f"{spec_path}/validation", json=payload)
    assert write.status_code == 503, write.text
    assert write.json() == {"detail": expected_native}
    native_payload = {
        **payload,
        "expected_planning_manifest": SpecPlanningManifest.model_validate(cycle["planning_manifest"]),
    }
    native_write = await native_mcp.okto_pulse_submit_spec_validation.fn(**native_args, **native_payload)
    assert json.loads(native_write) == expected_native

    lite_read = await mcp.call_tool_mcp("pulse_next", next_args)
    lite_write = await mcp.call_tool_mcp("pulse_transition", {
        "board_id": "work", "entity_ref": {"type": "spec", "id": "spec"}, "action": "validate",
        "request_id": "missing-planning-authority", "expected_revision": guide["transition_revision"],
        "spec_validation": payload,
    })
    remaining_history = await rest.get(f"{spec_path}/validations")
    assert remaining_history.status_code == 200, remaining_history.text
    assert remaining_history.json() == history.json()
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec = await session.get(Spec, "spec")
        assert (spec.status, spec.version, spec.edition, spec.current_validation_id) == (
            SpecStatus.REVIEW, fence["expected_subject_version"], fence["expected_validation_edition"], "current",
        )
        for receipt in (LiteMutationReceiptRow, SpecValidationOperationReceiptRow):
            assert await session.scalar(select(func.count()).select_from(receipt)) == 0

    for outcome in (lite_read, lite_write):
        assert outcome.isError
        assert outcome.structuredContent == {"error": {
            "code": "CONFLICT", "message": expected_native["message"],
            "details": {"reason": reason}, "retryable": False,
        }}, outcome.content
        assert json.loads(outcome.content[0].text) == outcome.structuredContent


@pytest.mark.asyncio
async def test_task_validation_submit_and_retained_history_across_transports(validation_transports):
    mcp, rest, actor, factory, version = validation_transports
    scope = {"board_id": "work", "target_type": "task", "target_id": "task"}
    native_scope = {"board_id": "work", "card_id": "task"}
    payload = {
        "expected_subject_version": version, "idempotency_key": "task-review",
        "confidence": 85, "confidence_justification": "One issue was easy to reproduce.",
        "estimated_completeness": 75, "completeness_justification": "The required behavior is missing.",
        "estimated_drift": 12, "drift_justification": "The implementation diverges in one step.",
        "general_justification": "The recorded results show a reproducible issue in the task.",
        "recommendation": "reject",
    }
    submitted = await rest.post("/api/v1/cards/task/validate", json=payload)
    assert submitted.status_code == 201, submitted.text
    record = submitted.json()
    assert record["card_status"] == "rejected" and record["replayed"] is False
    replay = json.loads(await native_mcp.okto_pulse_submit_task_validation.fn(**native_scope, **payload))
    assert replay == {**record, "replayed": True}
    changed = await rest.post("/api/v1/cards/task/validate", json={**payload, "confidence": 99})
    assert changed.status_code == 409, changed.text
    replay = await rest.post("/api/v1/cards/task/validate", json=payload)
    assert replay.status_code == 201 and replay.json() == {**record, "replayed": True}

    validation_id = record["id"]
    fetched = await rest.get(f"/api/v1/cards/task/validations/{validation_id}")
    assert fetched.status_code == 200 and fetched.json() == record
    history = await rest.get("/api/v1/cards/task/validations")
    assert history.status_code == 200 and history.json() == {"card_id": "task", "total": 1, "validations": [record]}
    legacy_list = json.loads(await native_mcp.okto_pulse_list_task_validations.fn(**native_scope))
    assert legacy_list["total"] == 1
    legacy = json.loads(await native_mcp.okto_pulse_get_task_validation.fn(**native_scope, validation_id=validation_id))
    assert legacy == legacy_list["validations"][0]
    assert project_task_validation_public(legacy, card_id="task") == record
    selected = await mcp.call_tool_mcp("pulse_next", {**scope, "validation_id": validation_id})
    assert not selected.isError, selected.content
    assert selected.structuredContent["task_validation"] == record
    assert {"idempotency_key", "request_digest", "response"}.isdisjoint(record)
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        task = await session.get(Card, "task")
        assert len(task.validations) == 1
        assert task.validations[0]["idempotency_key"] == "task-review"
        assert task.validations[0]["response"]["id"] == validation_id

    foreign = await mcp.call_tool_mcp("pulse_next", {**scope, "target_id": "foreign", "validation_id": validation_id})
    assert foreign.isError and foreign.structuredContent["error"]["code"] == "NOT_FOUND"
    actor.permissions = tuple(flag for flag in actor.permissions if flag != "card.validation.read")
    denied = await mcp.call_tool_mcp("pulse_next", {**scope, "validation_id": validation_id})
    assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
