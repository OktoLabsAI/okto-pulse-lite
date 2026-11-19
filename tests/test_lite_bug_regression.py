from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from core.services.bug_regression_scenarios import direct_regression_scenario_ready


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
