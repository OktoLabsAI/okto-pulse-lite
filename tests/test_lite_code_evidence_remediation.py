from types import SimpleNamespace

from core.domain.code_traceability import CodeTraceabilityContractError, CodeTraceabilityRemediation
from pulse_lite.inbound.code_evidence_remediation import project_spec_code_traceability_error
from pulse_lite.inbound.lite_mcp_errors import public_transition_blocker
from pulse_lite.inbound.lite_mcp_planning import validation_work


def test_lite_spec_evidence_conflict_points_to_retained_actions() -> None:
    action = CodeTraceabilityRemediation(
        "link_evidence_or_set_final_disposition", "okto_pulse_link_code_evidence",
    )
    other_action = CodeTraceabilityRemediation("check_currentness")
    code = "code_evidence_disposition_required"
    facts = {"evidence_pending_ids": ["evidence-1"], "source_refinement_snapshot_id": "snapshot-1"}
    blocker = {
        "code": code, "blocking": True, "details": facts,
        "remediation": [action.as_dict(), other_action.as_dict()],
    }
    native = CodeTraceabilityContractError(
        code, "Pending evidence requires disposition.",
        details={**facts, "blockers": [blocker]}, remediation=(action, other_action),
    )

    public = project_spec_code_traceability_error(native)
    expected_actions = [{
        "action": action.action, "tool": "pulse_spec_save", "ui": "Code Evidence Matrix",
        "rest_actions": [
            {"method": "POST", "path": "/api/v1/boards/{board_id}/specs/{spec_id}/code-evidence-links"},
            {"method": "PUT", "path": "/api/v1/boards/{board_id}/specs/{spec_id}/code-evidence/{evidence_id}/disposition"},
        ],
    }, other_action.as_dict()]
    assert public["code"] == code
    assert public["message"] == native.message
    assert public["remediation"] == expected_actions
    assert public["details"] == {**facts, "blockers": [{**blocker, "remediation": expected_actions}]}
    assert native.to_error_dict()["remediation"] == [action.as_dict(), other_action.as_dict()]
    assert blocker["remediation"] == [action.as_dict(), other_action.as_dict()]
    reason = f"{code}: {native.message}"
    assert public_transition_blocker(reason).startswith(reason + " Use pulse_read")
    assert "code_evidence_matrix" in public_transition_blocker(reason)
    assert public_transition_blocker("implementation_target_invalid: no target") == "implementation_target_invalid: no target"


def test_validation_reports_an_executable_action_for_each_pending_evidence_id() -> None:
    spec = SimpleNamespace(id="spec", board_id="board", version=7)
    check = {
        "key": "code_evidence", "reason_codes": ["code_evidence_disposition_required"],
        "result_ids": ["evidence-1", "evidence-2"],
    }
    work = validation_work(spec, [check], (), inputs=(), can_link_code_evidence=True, can_read_code_evidence_matrix=True)
    assert [row["source_ref"] for row in work] == [
        {"type": "code_evidence", "id": "evidence-1"}, {"type": "code_evidence", "id": "evidence-2"},
    ]
    for row in work:
        assert row["tool"] == "pulse_spec_save"
        assert row["arguments"] == {
            "board_id": "board", "spec_id": "spec", "expected_revision": 7,
            "code_evidence_link": {"evidence_id": row["source_ref"]["id"]},
        }
