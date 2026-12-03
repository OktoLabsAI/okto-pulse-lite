"""Project the retained Spec evidence actions on Lite transports."""

from core.domain.code_traceability import CodeTraceabilityContractError


SPEC_EVIDENCE_DISPOSITION_REQUIRED = "code_evidence_disposition_required"
SPEC_EVIDENCE_GUIDANCE = (
    "Open the Spec's Code Evidence Matrix to review the pending items. Use pulse_spec_save "
    "with code_evidence_link for applicable evidence, or record a final disposition in the matrix. "
    "Then rerun Spec validation."
)
_SPEC_PATH = "/api/v1/boards/{board_id}/specs/{spec_id}"
_DISPOSITION_ACTION = "link_evidence_or_set_final_disposition"


def spec_evidence_remediation() -> dict:
    return {
        "action": _DISPOSITION_ACTION,
        "tool": "pulse_spec_save",
        "ui": "Code Evidence Matrix",
        "rest_actions": [
            {"method": "POST", "path": _SPEC_PATH + "/code-evidence-links"},
            {"method": "PUT", "path": _SPEC_PATH + "/code-evidence/{evidence_id}/disposition"},
        ],
    }


def _project_remediation(remediations: list[dict]) -> list[dict]:
    return [
        spec_evidence_remediation() if item["action"] == _DISPOSITION_ACTION else item
        for item in remediations
    ]


def project_spec_code_traceability_error(error: CodeTraceabilityContractError) -> dict:
    result = error.to_error_dict()
    result["remediation"] = _project_remediation(result["remediation"])
    details = result["details"]
    if "blockers" in details:
        details["blockers"] = [
            {**blocker, "remediation": _project_remediation(blocker["remediation"])}
            for blocker in details["blockers"]
        ]
    return result
