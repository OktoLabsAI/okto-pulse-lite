import pytest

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
