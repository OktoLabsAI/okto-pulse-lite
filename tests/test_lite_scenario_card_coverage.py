from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.domain.enums import CardStatus, CardType
from core.services import main


@pytest.mark.parametrize("card_type", [CardType.NORMAL, CardType.TEST, CardType.BUG])
async def test_spec_planning_coverage_accepts_scenarios_linked_to_active_cards(monkeypatch, card_type):
    card = SimpleNamespace(id="card-1", status=CardStatus.IN_PROGRESS, card_type=card_type)
    list_cards = AsyncMock(return_value=[card])
    monkeypatch.setattr(main, "_application_list", list_cards)
    spec = SimpleNamespace(
        id="spec-1", board_id="board-1", title="A spec", skip_test_coverage=False,
        test_scenarios=[{"title": "A scenario", "linked_task_ids": ["card-1"]}],
    )
    await main.CardService(object()).check_test_coverage(spec, None)
    list_cards.assert_awaited_once()
    assert main._apf("board_id", "eq", "board-1") in list_cards.call_args.kwargs["filters"]


@pytest.mark.parametrize("status,archived", [(CardStatus.CANCELLED, False), (CardStatus.DONE, True)])
async def test_spec_planning_coverage_still_rejects_inactive_links(monkeypatch, status, archived):
    card = SimpleNamespace(id="card-1", status=status, archived=archived)
    monkeypatch.setattr(main, "_application_list", AsyncMock(return_value=[card]))
    spec = SimpleNamespace(
        id="spec-1", board_id="board-1", title="A spec", skip_test_coverage=False,
        test_scenarios=[{"title": "A scenario", "linked_task_ids": ["card-1"]}],
    )
    with pytest.raises(ValueError, match="no linked active cards"):
        await main.CardService(object()).check_test_coverage(spec, None)


async def test_active_task_scenario_reference_counts_without_a_test_card(monkeypatch):
    task = SimpleNamespace(
        id="task-1", spec_id="spec-1", status=CardStatus.IN_PROGRESS,
        card_type=CardType.NORMAL, test_scenario_ids=["scenario-1"],
    )
    monkeypatch.setattr(main, "_application_list", AsyncMock(return_value=[task]))
    spec = SimpleNamespace(
        id="spec-1", board_id="board-1", title="A spec", skip_test_coverage=False,
        test_scenarios=[{"id": "scenario-1", "title": "A scenario"}],
    )
    await main.CardService(object()).check_test_coverage(spec, None)
