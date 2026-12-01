from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.services.gate_contracts import spec_checklist_gate_error, spec_checklist_snapshot_missing_error
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_transition import (
    MoveSpecUseCase, SubmitSpecValidationUseCase, _apply_move, _submit_validation,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("submitted", [False, True], ids=["move", "submission"])
@pytest.mark.parametrize(("cause", "stale"), [
    ("checklist_receipt_required", ()),
    ("checklist_receipt_required", ("spec_edition_changed",)),
    ("checklist_item_failed", ()),
    ("checklist_validation_binding_snapshot_missing", ()),
], ids=["missing-receipt", "stale-edition", "failed-item", "missing-binding"])
async def test_lite_preserves_native_checklist_diagnostics(monkeypatch, submitted, cause, stale):
    current = {"spec_id": "spec", "current_status": "review"}
    if cause == "checklist_validation_binding_snapshot_missing":
        error = spec_checklist_snapshot_missing_error(board_id="board", **current)
    else:
        error = spec_checklist_gate_error(reason=cause, mode="blocking", stale_reasons=stale, **current)
    use_case = SubmitSpecValidationUseCase if submitted else MoveSpecUseCase
    monkeypatch.setattr(use_case, "execute", AsyncMock(side_effect=error))
    target = SimpleNamespace(native_kind="spec", entity=SimpleNamespace(id="spec"),
                             board=SimpleNamespace(id="board"))
    invoke = _submit_validation if submitted else _apply_move

    with pytest.raises(LiteToolError) as captured:
        await invoke(target, {"status": "validated"}, object(), object())

    rejection = captured.value
    assert rejection.code == "POLICY_BLOCKED"
    assert rejection.reason == error.code
    assert rejection.details["checklist_reason"] == cause
    assert rejection.details["gate_type"] == "spec_checklist"
    assert rejection.details.get("stale_reasons") == error.details.get("stale_reasons")
    assert rejection.details.get("enforcement_mode") == error.details.get("enforcement_mode")
    assert rejection.details["remediation"] == {
        "tool": "pulse_next",
        "arguments": {
            "board_id": "board", "target_type": "spec", "target_id": "spec",
            "validation_cycle": {"include_planning": True},
        },
    }
