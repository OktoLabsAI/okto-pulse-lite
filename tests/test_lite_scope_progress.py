import pytest

from core.application.lite_scope_progress import ProgressObservation, resolve_authored_progress_scope
from core.domain.scope_progress import CriterionProgress, ScenarioProgress, project_scope_progress


def test_spec_counts_orphan_criteria_and_deduplicates_shared_current_scenarios():
    result = project_scope_progress(
        criteria=[
            CriterionProgress("c1", frozenset({"task1"}), True),
            CriterionProgress("c2", frozenset({"task1"}), False),
            CriterionProgress("c3", frozenset(), False),
        ],
        scenarios=[
            ScenarioProgress("shared", frozenset({"task1"}), "passed", 3, 3),
            ScenarioProgress("shared", frozenset({"task2"}), "passed", 3, 3),
            ScenarioProgress("edited", frozenset({"task1"}), "passed", 2, 1),
        ],
        active_card_ids={"task1", "task2"},
    )
    assert (result.implementation.completed, result.implementation.total, result.implementation.percent) == (1, 3, 33)
    assert (result.validation.completed, result.validation.total, result.validation.percent) == (1, 2, 50)
    assert {"criterion_unassigned", "card_without_criteria", "scenario_stale"} <= {
        item.kind for item in result.pending
    }


def test_card_scope_keeps_its_progress_when_a_different_card_adds_work():
    existing = CriterionProgress("c1", frozenset({"task1"}), True)
    added = CriterionProgress("c2", frozenset({"task2"}), False)
    kwargs = dict(criteria=[existing, added], scenarios=[], active_card_ids={"task1", "task2"})

    spec = project_scope_progress(**kwargs)
    card = project_scope_progress(**kwargs, card_id="task1")

    assert spec.implementation.percent == 50
    assert card.implementation.percent == 100
    assert card.validation.percent == "unknown"


@pytest.mark.parametrize("state", ["failed", "blocked", "not_run", "stale"])
def test_only_passed_scenarios_count(state):
    result = project_scope_progress(
        criteria=[],
        scenarios=[ScenarioProgress("s", frozenset({"task1"}), state, 1, 1)],
        active_card_ids={"task1"},
    )
    assert result.validation.percent == 0
    assert result.implementation.percent == "unknown"


def test_conflicting_projections_of_one_scenario_fail_closed():
    with pytest.raises(ValueError, match="Inconsistent scenario progress"):
        project_scope_progress(
            criteria=[],
            scenarios=[
                ScenarioProgress("shared", frozenset({"task1"}), "passed", 3, 3),
                ScenarioProgress("shared", frozenset({"task2"}), "failed", 3, 3),
            ],
            active_card_ids={"task1", "task2"},
        )


def test_authored_scope_preserves_shared_results_and_marks_changed_scenario_stale():
    criterion = {"id": "criterion", "text": "Save the result", "linked_task_ids": ["task"]}
    scenario = {
        "id": "scenario", "given": "An open card", "when": "I save the result",
        "then": "It remains visible", "linked_criteria": ["criterion"], "linked_task_ids": ["bug"],
    }
    source = {"board_id": "board", "spec_id": "spec", "card_scenarios": {"task": ["scenario"], "bug": []}}
    original = resolve_authored_progress_scope(**source, criteria=[criterion], scenarios=[scenario])
    observations = {
        ("criterion", "criterion"): ProgressObservation("task", original.criteria["criterion"].digest, "done"),
        ("scenario", "scenario"): ProgressObservation("bug", original.scenarios["scenario"].digest, "passed"),
    }
    for card_id in (None, "task", "bug"):
        selected = original.project(observations, card_id=card_id)
        assert (selected.validation.completed, selected.validation.total) == (1, 1)

    new_criterion = {"id": "additional", "text": "Show the saved result"}
    extended = resolve_authored_progress_scope(
        **source, criteria=[criterion, new_criterion], scenarios=[{**scenario, "title": "Editorial change"}],
    ).project(observations)
    assert extended.implementation.percent == 50
    assert extended.validation.percent == 100

    edited = resolve_authored_progress_scope(
        **source, criteria=[criterion], scenarios=[{**scenario, "then": "It includes the author's name"}],
    ).project(observations)
    assert edited.validation.percent == 0
    assert any(item.kind == "scenario_stale" for item in edited.pending)

    reassigned = resolve_authored_progress_scope(
        **source, criteria=[{**criterion, "linked_task_ids": ["task", "bug"]}], scenarios=[scenario],
    ).project(observations)
    assert reassigned.implementation.percent == 0
    assert any(item.kind == "criterion_ownership_ambiguous" for item in reassigned.pending)
