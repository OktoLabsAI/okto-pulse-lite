from types import SimpleNamespace

import pytest

from core.services.board_governance import BoardGovernanceService
from core.services.reviewer_separation import evaluate_task_reviewer_separation


def test_existing_self_answering_setting_is_retained_and_admission_is_permitted():
    settings = {"allow_agent_self_answering": False, "require_full_context_for_critical_actions": True}
    resolved = BoardGovernanceService.from_settings(settings)

    assert resolved.allow_agent_self_answering
    assert resolved.require_full_context_for_critical_actions
    assert resolved.settings["allow_agent_self_answering"] is False
    BoardGovernanceService.authorize_qa_answer(settings, asked_by="local-agent", answered_by="local-agent")


@pytest.mark.parametrize("mode, warning", [("off", False), ("warn", True), ("enforce", True)])
def test_same_actor_can_validate_with_original_attribution(mode, warning):
    board = SimpleNamespace(settings={"reviewer_separation_mode": mode})
    card = SimpleNamespace(
        id="task", created_by="local-agent", assignee_id="local-agent",
        conclusions=[{"author_id": "local-agent"}],
    )

    result = evaluate_task_reviewer_separation(board=board, card=card, reviewer_id="local-agent")

    assert result.allowed is True
    assert result.warning is warning
    assert set(result.conflicts) == {"card_creator:task", "card_assignee:task", "card_executor:task"}
    assert board.settings["reviewer_separation_mode"] == mode


def test_validation_preserves_rejection_of_an_incompatible_conclusion():
    card = SimpleNamespace(id="task", conclusions=[{"author": "local-agent"}])
    with pytest.raises(ValueError, match="reviewer_separation_conclusion_invalid"):
        evaluate_task_reviewer_separation(board=None, card=card, reviewer_id="local-agent")
