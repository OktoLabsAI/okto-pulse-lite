"""Public, bounded errors raised by the Lite operation adapters."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pulse_lite.inbound.code_evidence_remediation import SPEC_EVIDENCE_DISPOSITION_REQUIRED

if TYPE_CHECKING:
    from core.application.errors import CardOperationError
    from core.services.critical_context_guard import FullContextGuardError
    from core.services.gate_contracts import GateContractError
    from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork


_SPEC_VALIDATION_REMEDIATION = (
    "Call pulse_next for this Spec and follow validation_report.remaining_work. "
    "To preview with pulse_transition action=validate, send only board_id, entity_ref and action. "
    "For a submission use validation_report.submission.arguments and add the requested evidence and a new request_id."
)
_SPEC_GATE_REMEDIATION = {
    SPEC_EVIDENCE_DISPOSITION_REQUIRED: (
        "Use pulse_read with target_type=spec and profile=code_evidence_matrix. "
        "Link applicable evidence using pulse_spec_save.code_evidence_link. For an inapplicable item, "
        "use pulse_spec_save.code_evidence_disposition with evidence_id, disposition and justification when authorized. Recheck the Spec with pulse_next."
    ),
    "spec_evaluation_required": _SPEC_VALIDATION_REMEDIATION,
    "spec_validation_gate_required": _SPEC_VALIDATION_REMEDIATION,
    "spec_validation_required": _SPEC_VALIDATION_REMEDIATION,
}


AMBIGUITY_ASSESSMENT_GUIDANCE = (
    "Review the current artifact and Q&A, then call pulse_transition with action=record_ambiguity, "
    "ambiguity_assessment and the current pulse_next transition_revision. Include scope with Domains and Dependencies for an Ideation. "
    "Omit scope for Refinement. For a positive score include an anchored finding. "
    "Resolve open questions and reassess if the score exceeds the Board threshold."
)
_AMBIGUITY_ASSESSMENT_REASONS = {"ambiguity_assessment_missing", "ambiguity_assessment_stale"}


def spec_gate_remediation(reason: str) -> str | None:
    return _SPEC_GATE_REMEDIATION.get(reason)


def public_transition_blocker(blocked_reason: str) -> str:
    reason = blocked_reason.partition(":")[0]
    if reason in _AMBIGUITY_ASSESSMENT_REASONS:
        return f"{blocked_reason} {AMBIGUITY_ASSESSMENT_GUIDANCE}"
    remediation = spec_gate_remediation(reason)
    if remediation is None:
        return blocked_reason
    explanation = blocked_reason.removesuffix(" Submit an evaluation via okto_pulse_submit_spec_evaluation.")
    return f"{explanation} {remediation}"


class LiteToolError(ValueError):
    def __init__(
        self,
        code: str,
        reason: str,
        message: str,
        *,
        retryable: bool = False,
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason
        self.retryable = retryable
        self.details = details or {}


def stale_revision(kind: str, expected: int, actual: int, *, spec_revision: int | None = None) -> LiteToolError:
    next_step = (
        "Rerun the same validation without evidence to get the current report and reassess the changed Spec."
        if kind == "transition" else
        "Use the Spec revision from the last write or current Spec read. Review changed content before retrying this edit."
    )
    details = {"revision_kind": kind, "expected_revision": expected, "current_revision": actual}
    if spec_revision is not None:
        details["spec_revision"] = spec_revision
    return LiteToolError("CONFLICT", kind + "_revision_changed", next_step, retryable=True, details=details)


def spec_checklist_rejection(exc: GateContractError, *, board_id: str) -> LiteToolError:
    native = exc.details
    details = {
        field: native[field]
        for field in ("gate_type", "checklist_reason", "stale_reasons", "enforcement_mode")
        if native.get(field) is not None
    }
    details["remediation"] = {
        "tool": "pulse_next",
        "arguments": {
            "board_id": board_id, "target_type": "spec", "target_id": native["entity_id"],
            "validation_cycle": {"include_planning": True},
        },
    }
    return LiteToolError("POLICY_BLOCKED", exc.code, exc.message, details=details)


def card_policy_rejection(exc: CardOperationError) -> LiteToolError:
    details = None
    if exc.code == "max_scenarios_per_card_exceeded":
        details = {"facts": exc.facts, "remediation": "Define verification as scenarios in the Spec with pulse_scenario_save. Link each scenario to the acceptance criteria it verifies."}
    return LiteToolError("POLICY_BLOCKED", exc.code, exc.message, details=details)


async def full_context_denial(
    uow: CommunityUnitOfWork,
    exc: FullContextGuardError,
    *,
    message: str = "The native full-context check blocked this action.",
) -> LiteToolError:
    if exc.audit_record is not None:
        await uow.preserve_critical_context_denial(exc.audit_record)
    return LiteToolError(
        "POLICY_BLOCKED", exc.reason, message,
        details={"decision": exc.decision.audit_details()},
    )
