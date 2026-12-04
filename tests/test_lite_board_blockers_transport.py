from datetime import datetime, timedelta, timezone
import json

import pytest
from sqlalchemy import update

from core.domain.enums import CardStatus, SpecStatus
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.services import analytics_service
from pulse_lite.adapters.sqlalchemy_models import Card, CardDependency

from test_lite_validation_transport import validation_transports
from test_spec_validation_lifecycle_gate import _new_spec


@pytest.mark.asyncio
async def test_board_blockers_preserve_native_categories_filters_and_visibility(validation_transports, monkeypatch):
    mcp, rest, actor, factory, _ = validation_transports
    now = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)

    class AnalyticsClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz is not None else now.replace(tzinfo=None)

    monkeypatch.setattr(analytics_service, "_dt", AnalyticsClock)
    old = now - timedelta(hours=96)
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec_fields = {"board_id": "work", "created_by": actor.actor_id, "edition": 1, "version": 1}
        session.add_all([
            _new_spec(
                **spec_fields, id="approved", title="Spec awaiting an assessment", status=SpecStatus.APPROVED,
                test_scenarios=[{
                    "id": "uncovered", "title": "Check coverage", "status": "ready",
                    "given": "A published policy", "when": "Opening a report", "then": "Blockers appear",
                    "scenario_type": "integration",
                }],
            ),
            _new_spec(**spec_fields, id="prerequisite", title="Prerequisite", status=SpecStatus.DRAFT),
            _new_spec(**spec_fields, id="unplanned", title="Spec without Cards", status=SpecStatus.IN_PROGRESS),
        ])
        card_fields = {"board_id": "work", "created_by": actor.actor_id}
        session.add_all([
            Card(**card_fields, id="paused", title="Paused", status=CardStatus.ON_HOLD, updated_at=old),
            Card(**card_fields, id="stale", title="Needs an update", status=CardStatus.IN_PROGRESS, updated_at=old),
            Card(
                **card_fields, id="rejected", title="Review required rework", status=CardStatus.REJECTED, updated_at=old,
                current_rejection_kind="task_validation", current_rejection_code="task_validation_failed",
                current_rejection_summary="The review found an incomplete implementation.",
            ),
            Card(**card_fields, id="archived", title="Archived", status=CardStatus.IN_PROGRESS, updated_at=old,
                 archived=True),
        ])
        await session.flush()
        session.add(CardDependency(card_id="stale", depends_on_id="paused"))

    prerequisite = await rest.post("/api/v1/boards/work/specs/approved/dependencies", json={
        "prerequisite_spec_id": "prerequisite", "expected_spec_version": 1, "expected_spec_edition": 1,
        "idempotency_key": "analytics-dependency",
    })
    assert prerequisite.status_code == 201, prerequisite.text
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        await session.execute(update(Card).where(Card.id == "stale").values(updated_at=old))

    path = "/api/v1/boards/work/analytics/blockers"
    scope = {"board_id": "work", "target_type": "board", "target_id": "work"}
    ordinary = await mcp.call_tool_mcp("pulse_next", scope)
    assert not ordinary.isError, ordinary.content
    assert "board_blockers" not in ordinary.structuredContent

    async def compare(**selectors):
        response = await rest.get(path, params=selectors)
        assert response.status_code == 200, response.text
        native = json.loads(await native_mcp.okto_pulse_list_blockers.fn(board_id="work", **selectors))
        assert response.json() == native
        result = await mcp.call_tool_mcp("pulse_next", {**scope, "board_blockers": selectors})
        assert not result.isError, result.content
        assert result.structuredContent == {**ordinary.structuredContent, "board_blockers": native}
        return native

    default = await compare()
    assert default["stale_hours_threshold"] == 72
    assert default["filter_type"] is None
    assert default["summary"] == dict.fromkeys((
        "dependency_blocked", "on_hold", "rework_required", "stale", "spec_pending_validation",
        "spec_no_cards", "spec_dependency_blocked", "uncovered_scenario",
    ), 1)
    assert default["total"] == len(default["blockers"]) == 8
    by_kind = {item["type"]: item for item in default["blockers"]}
    assert by_kind["dependency_blocked"]["evidence"]["blocking_cards"] == [
        {"id": "paused", "title": "Paused", "status": "on_hold"},
    ]
    assert by_kind["spec_dependency_blocked"]["evidence"]["blocking_specs"][0]["id"] == "prerequisite"
    assert by_kind["uncovered_scenario"]["scenario_id"] == "uncovered"
    assert by_kind["rework_required"]["card_id"] == "rejected"
    assert by_kind["stale"]["evidence"]["age_hours"] == 96
    later = await compare(stale_hours=120, filter_type="stale")
    assert later["blockers"] == [] and later["summary"] == {}
    selected = await compare(stale_hours=4, filter_type="spec_dependency_blocked")
    assert selected["blockers"] == [by_kind["spec_dependency_blocked"]]
    assert await compare(filter_type="") == default
    unknown = await compare(filter_type="future_category")
    assert unknown["filter_type"] == "future_category" and unknown["total"] == 0

    for payload in (
        {**scope, "board_blockers": {"stale_hours": 0}},
        {**scope, "board_blockers": {"unlisted_option": True}},
        {**scope, "target_type": "spec", "target_id": "spec", "board_blockers": {}},
    ):
        invalid = await mcp.call_tool_mcp("pulse_next", payload)
        assert invalid.isError and invalid.structuredContent["error"]["code"] == "VALIDATION_ERROR"
    foreign = await mcp.call_tool_mcp("pulse_next", {**scope, "target_id": "other", "board_blockers": {}})
    assert foreign.isError and foreign.structuredContent["error"]["code"] == "NOT_FOUND"
    actor.permissions = tuple(flag for flag in actor.permissions if flag != "card.validation.read")
    redacted = await mcp.call_tool_mcp("pulse_next", {
        **scope, "board_blockers": {"filter_type": "rework_required"},
    })
    assert not redacted.isError, redacted.content
    reported, = redacted.structuredContent["board_blockers"]["blockers"]
    assert reported == {
        **by_kind["rework_required"],
        "reason": "A governed completion attempt requires rework",
        "evidence": {},
    }
