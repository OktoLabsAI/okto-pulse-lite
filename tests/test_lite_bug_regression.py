from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from core.domain.enums import BugSeverity, CardType, SpecStatus
from core.domain.realm import RealmScope
from core.services.bug_regression_scenarios import direct_regression_scenario_ready
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_models import Card, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api import cards as cards_api
from pulse_lite.config import CommunitySettings
from test_spec_planning_lint_parity import composition_client, db_factory
from test_spec_validation_native_gate import ACTOR, USER_ID

__all__ = ["composition_client", "db_factory"]


@pytest.fixture
def linked_bug():
    scenario = {
        "id": "scenario-1", "title": "Reproduce the fault", "status": "ready",
        "linked_task_ids": ["task-1"],
    }
    bug = SimpleNamespace(
        id="bug-1", board_id="board-1", spec_id="spec-1", origin_task_id="task-1",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc), test_scenario_ids=["scenario-1"],
    )
    spec = SimpleNamespace(id="spec-1", board_id="board-1", test_scenarios=[scenario])
    task = SimpleNamespace(id="task-1", board_id="board-1", test_scenario_ids=["scenario-1"])
    return bug, spec, task, scenario


def test_direct_regression_allows_entry_without_a_test_card(linked_bug):
    bug, spec, task, _ = linked_bug
    assert direct_regression_scenario_ready(bug_card=bug, spec=spec, origin_task=task, require_passed=False)
    assert not direct_regression_scenario_ready(bug_card=bug, spec=spec, origin_task=task, require_passed=True)


@pytest.mark.parametrize("observed,ready", [("2026-01-01T00:00:00Z", False), ("2026-01-03T00:00:00Z", True)])
def test_direct_regression_completion_requires_a_pass_after_bug_creation(linked_bug, observed, ready):
    bug, spec, task, scenario = linked_bug
    scenario.update(status="passed", evidence={
        "test_file_path": "tests/test_regression.py", "test_function": "test_case",
        "last_run_at": observed, "output_snippet": "1 passed",
    })
    assert direct_regression_scenario_ready(
        bug_card=bug, spec=spec, origin_task=task, require_passed=True,
    ) is ready


def test_direct_regression_refuses_an_unrelated_origin(linked_bug):
    bug, spec, task, scenario = linked_bug
    task.test_scenario_ids = []
    scenario["linked_task_ids"] = []
    assert not direct_regression_scenario_ready(
        bug_card=bug, spec=spec, origin_task=task, require_passed=False,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("threshold,severity,enforced,blocked", [
    ("minor", "minor", True, True),
    ("major", "minor", True, False),
    ("major", "major", True, True),
    ("major", "critical", True, True),
    ("critical", "major", True, False),
    ("critical", "critical", True, True),
    ("major", "critical", False, False),
])
async def test_board_bug_severity_threshold_matches_preview_and_move(
    composition_client, db_factory, tmp_path, threshold, severity, enforced, blocked,
):
    client, spec_id, _ = composition_client
    client.app.include_router(cards_api.router, prefix="/api/v1/cards")
    register_community_relational_effects(settings=CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"), kg_embedding_mode="stub",
    ))
    origin_id, bug_id = "threshold-origin", "threshold-bug"
    async with db_factory() as db:
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            spec = await db.get(Spec, spec_id)
            board_id = spec.board_id
            spec.status = SpecStatus.IN_PROGRESS
            db.add(Card(id=origin_id, board_id=board_id, spec_id=spec_id,
                        title="Origin task", created_by=USER_ID))
            await db.flush()
            db.add(Card(id=bug_id, board_id=board_id, spec_id=spec_id,
                        title="Missing imported note", created_by=USER_ID,
                        card_type=CardType.BUG, origin_task_id=origin_id, severity=BugSeverity(severity),
                        expected_behavior="The note is returned.", observed_behavior="The note was missing."))
            await uow.commit()

    board_path = f"/api/v1/boards/{board_id}"
    policy = {"require_test_task_for_bug": enforced, "bug_test_gate_min_severity": threshold}
    response = client.patch(board_path, json={"settings": policy})
    assert response.status_code == 200, response.text
    saved = client.get(board_path).json()["settings"]
    assert {key: saved[key] for key in policy} == policy
    url = f"/api/v1/cards/{bug_id}"

    preview = client.get(f"{board_path}/allowed-transitions", params={
        "entity_type": "card", "entity_id": bug_id,
    })
    assert preview.status_code == 200, preview.text
    edge = next(item for item in preview.json()["allowed_transitions"] if item["to_status"] == "in_progress")
    if blocked:
        assert edge["blocked_reason"].startswith("missing_regression_test_task:"), edge
    else:
        assert edge["blocked_reason"] is None, edge

    moved = client.post(f"{url}/move", json={"status": "in_progress"})
    if blocked:
        assert moved.status_code == 409, moved.text
        assert moved.json()["detail"]["code"] == "missing_regression_test_task", moved.text
        assert client.get(url).json()["status"] == "not_started"
    else:
        assert moved.status_code == 200, moved.text
        assert client.get(url).json()["status"] == "in_progress"
