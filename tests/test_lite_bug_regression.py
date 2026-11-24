from collections.abc import Iterator
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from core.domain.enums import BugSeverity, CardType, SpecStatus
from core.domain.realm import RealmScope
from core.ports.amendment_revision import register_amendment_revision_store
from core.ports.authentication import Principal
from core.ports.permission_policy import registered_permission_flags
from core.ports.relational_application import register_relational_application_adapter
from core.runtime_context import runtime_value_scope, snapshot_runtime_values
from core.services.bug_regression_scenarios import direct_regression_scenario_ready
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_amendment_revision import CommunitySqlAlchemyAmendmentRevisionStore
from pulse_lite.adapters.sqlalchemy_models import Board, Card
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.api import allowed_transitions, auth_deps, boards, cards, deps
from test_spec_validation_lifecycle_gate import _new_spec
from test_spec_validation_native_gate import ACTOR, USER_ID, db_factory

__all__ = ["db_factory"]


@pytest.fixture
def scoped_regression_ports():
    with runtime_value_scope(snapshot_runtime_values()):
        register_amendment_revision_store(CommunitySqlAlchemyAmendmentRevisionStore())
        register_relational_application_adapter(CommunityRelationalApplicationAdapter())
        yield


@pytest.fixture
def bug_transition_client(scoped_regression_ports, db_factory) -> Iterator[TestClient]:
    async def scoped_uow():
        async with db_factory() as db:
            async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
                yield uow

    app = FastAPI()
    app.include_router(boards.router, prefix="/api/v1/boards")
    app.include_router(cards.router, prefix="/api/v1/cards")
    app.include_router(allowed_transitions.router, prefix="/api/v1")
    app.dependency_overrides[deps.get_unit_of_work] = scoped_uow
    app.dependency_overrides[auth_deps.require_user] = lambda: USER_ID
    app.dependency_overrides[auth_deps.get_realm_id] = lambda: "local"
    app.dependency_overrides[auth_deps.require_principal] = lambda: Principal(
        subject=USER_ID, realm_id="local", actor_kind="human",
        claims={"permissions": registered_permission_flags()},
    )
    with TestClient(app) as client:
        yield client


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
    bug_transition_client, db_factory, threshold, severity, enforced, blocked,
):
    client = bug_transition_client
    board_id, spec_id = "threshold-board", "threshold-spec"
    origin_id, bug_id = "threshold-origin", "threshold-bug"
    async with db_factory() as db:
        async with CommunityUnitOfWork(db, actor=ACTOR, realm_scope=RealmScope.local()) as uow:
            db.add(Board(id=board_id, realm_id="local", name="Bug severity Board", owner_id=USER_ID))
            await db.flush()
            db.add(_new_spec(id=spec_id, board_id=board_id, title="Note import", created_by=USER_ID,
                             status=SpecStatus.IN_PROGRESS))
            await db.flush()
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
