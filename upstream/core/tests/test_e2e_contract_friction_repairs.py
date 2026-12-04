from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.services.main import CardService


def _board() -> SimpleNamespace:
    return SimpleNamespace(settings={})


@pytest.mark.asyncio
async def test_not_applicable_api_contract_does_not_block_spec_coverage() -> None:
    spec = SimpleNamespace(
        title="Contract waiver",
        api_contracts=[
            {
                "id": "contract-na",
                "method": "GET",
                "path": "/retired",
                "status": "not_applicable",
                "notes": "Endpoint was retired before implementation.",
                "linked_task_ids": [],
            }
        ],
        skip_contract_coverage=False,
    )

    await CardService(None).check_contract_coverage(spec, _board())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_active_api_contract_still_requires_a_task_and_names_public_tool() -> None:
    spec = SimpleNamespace(
        title="Active contract",
        api_contracts=[
            {
                "id": "contract-active",
                "method": "GET",
                "path": "/health",
                "status": "active",
                "linked_task_ids": [],
            }
        ],
        skip_contract_coverage=False,
    )

    with pytest.raises(ValueError) as exc_info:
        await CardService(None).check_contract_coverage(spec, _board())  # type: ignore[arg-type]

    message = str(exc_info.value)
    assert "pulse_relation_save" in message
    assert "relation_type=link_task" in message
    assert "api_contract" in message
    assert "okto_pulse_link_task" not in message


@pytest.mark.asyncio
async def test_legacy_decision_gate_requires_a_verification_plan() -> None:
    decision = {
        "id": "decision-active",
        "title": "Verify the decision through its requirement",
        "status": "active",
        "linked_task_ids": ["legacy-task"],
    }
    spec = SimpleNamespace(
        id="legacy-spec",
        title="Legacy decision",
        decisions=[decision],
        functional_requirements=[{"id": "fr-verification", "status": "active"}],
        technical_requirements=[],
        business_rules=[],
        integration_requirements=[],
        observability_requirements=[],
        acceptance_criteria=[],
        api_contracts=[],
    )
    board = _board()
    service = CardService(None)  # type: ignore[arg-type]
    error = "^decision_verification_plan_incomplete: decision-active: decision_verification_required$"

    with pytest.raises(ValueError, match=error):
        await service.check_decisions_coverage(spec, board)

    spec.skip_decisions_coverage = True
    board.settings["skip_decisions_coverage_global"] = True
    with pytest.raises(ValueError, match=error):
        await service.check_decisions_coverage(spec, board)

    decision["verification"] = {"obligation_refs": ["fr:fr-verification"]}
    await service.check_decisions_coverage(spec, board)
