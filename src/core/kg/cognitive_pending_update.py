"""Native validation and persistence for an agent's cognitive pending update."""

from __future__ import annotations

from typing import Any, NoReturn

from core.kg.cognitive_readiness import R7_HOLD_REASON_CODES
from core.kg.rebuild_audit import (
    CognitiveConsolidationItemStore,
    CognitiveItemStatus,
    CognitiveItemUpdateOutcome,
    CognitiveItemUpdateReasonCode,
    CognitivePendingOutcomeType,
    CognitiveUnsafePayloadReason,
    CognitiveUnsafePayloadSurface,
    _emit_unsafe_payload_sample,
    _emit_update_sample,
    compute_status_counts,
    detect_unsafe_update_payload,
    project_item_for_update_api,
    require_rebuild_audit_artifact_store,
)


_VALID_OUTCOME_TYPES = frozenset(value.value for value in CognitivePendingOutcomeType)
_VALID_LIST_STATUS_FILTERS = frozenset(value.value for value in CognitiveItemStatus)


class CognitivePendingUpdateError(Exception):
    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


def update_agent_cognitive_pending_item(
    *,
    board_id: str,
    kg_generation_id: str,
    item_id: str,
    agent_id: str,
    status: str,
    surface: CognitiveUnsafePayloadSurface,
    consolidation_session_id: str | None = None,
    reason: str | None = None,
    summary_text: str | None = None,
    outcome_type: str | None = None,
    evidence_refs: list[str] | None = None,
    generated_candidate_decision_ids: list[str] | None = None,
    promoted_formal_decision_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Update one item and project the generation's post-update counts."""
    # Compute the bounded target_status label up front so the counter
    # observes a finite label set even on invalid input.
    target_status_label = (
        status
        if isinstance(status, str) and status in _VALID_LIST_STATUS_FILTERS
        else "invalid"
    )
    safe_board_id = board_id if isinstance(board_id, str) and board_id else ""

    def _reject(
        code: str,
        message: str,
        *,
        outcome: str,
        reason_code: str,
        **extra: Any,
    ) -> NoReturn:
        _emit_update_sample(
            board_id=safe_board_id,
            target_status=target_status_label,
            outcome=outcome,
            reason_code=reason_code,
        )
        raise CognitivePendingUpdateError(code, message, reason_code=reason_code, **extra)

    if not isinstance(board_id, str) or not board_id:
        _reject(
            "missing_board_id",
            "board_id must be a non-empty string",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.MISSING_BOARD_ID.value,
        )
    if not isinstance(kg_generation_id, str) or not kg_generation_id:
        _reject(
            "missing_kg_generation_id",
            "kg_generation_id must be a non-empty string",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.MISSING_GENERATION_ID.value,
        )
    if not isinstance(item_id, str) or not item_id:
        _reject(
            "missing_item_id",
            "item_id must be a non-empty string",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.MISSING_ITEM_ID.value,
        )

    if status not in _VALID_LIST_STATUS_FILTERS:
        _reject(
            "invalid_status",
            (
                "status must be one of "
                f"{sorted(_VALID_LIST_STATUS_FILTERS)}"
            ),
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.INVALID_STATUS.value,
            provided=status,
        )

    # br_858a0859 — reject unsafe narrative payloads BEFORE any
    # content validation so security checks fail fast even when the
    # consolidated/skipped/failed gates would otherwise reject first.
    # KG-03A.3 rework: outcome metadata lists are also validated
    # (Codex audit val_44b86726).
    unsafe, unsafe_field = detect_unsafe_update_payload(
        consolidation_session_id=consolidation_session_id,
        reason=reason,
        summary_text=summary_text,
        evidence_refs=evidence_refs,
        generated_candidate_decision_ids=generated_candidate_decision_ids,
        promoted_formal_decision_ids=promoted_formal_decision_ids,
    )
    if unsafe:
        # or_03222a4f — alert metric: any non-zero value in
        # production must be investigated. The label set is bounded
        # (surface + board_id + reason enum).
        _emit_unsafe_payload_sample(
            surface=surface.value,
            board_id=safe_board_id,
            reason=(
                CognitiveUnsafePayloadReason(unsafe_field).value
                if unsafe_field in {r.value for r in CognitiveUnsafePayloadReason}
                else CognitiveUnsafePayloadReason.OTHER.value
            ),
        )
        _reject(
            "unsafe_payload",
            "request contains disallowed raw or sensitive content",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.UNSAFE_PAYLOAD.value,
            unsafe_field=unsafe_field,
        )

    # br_689bdf14 — consolidated requires consolidation_session_id.
    if status == CognitiveItemStatus.CONSOLIDATED.value and (
        not isinstance(consolidation_session_id, str)
        or not consolidation_session_id.strip()
    ):
        _reject(
            "consolidation_session_required",
            "consolidated status requires consolidation_session_id",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.CONSOLIDATION_SESSION_REQUIRED.value,
        )

    # KG-03A.3 — outcome_type validation (br_7500e5f9 + tr_16ec917c).
    # When consolidated, the agent MUST attribute one of the bounded
    # outcome types. ``no_action_required`` is accepted but also
    # requires a justifying ``reason`` (br_f9823bad-style).
    if status == CognitiveItemStatus.CONSOLIDATED.value:
        if outcome_type is None or (
            isinstance(outcome_type, str) and not outcome_type.strip()
        ):
            _reject(
                "outcome_required",
                (
                    "consolidated status requires outcome_type from "
                    f"{sorted(_VALID_OUTCOME_TYPES)}"
                ),
                outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
                reason_code=CognitiveItemUpdateReasonCode.OUTCOME_REQUIRED.value,
            )
        if outcome_type not in _VALID_OUTCOME_TYPES:
            _reject(
                "invalid_outcome_type",
                (
                    "outcome_type must be one of "
                    f"{sorted(_VALID_OUTCOME_TYPES)}"
                ),
                outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
                reason_code=CognitiveItemUpdateReasonCode.INVALID_OUTCOME_TYPE.value,
                provided=outcome_type,
            )
        # no_action_required outcome demands an auditable reason
        # (no silent empty consolidations — br_7500e5f9).
        if outcome_type == CognitivePendingOutcomeType.NO_ACTION_REQUIRED.value and (
            not isinstance(reason, str) or not reason.strip()
        ):
            _reject(
                "reason_required",
                (
                    "outcome_type=no_action_required requires a "
                    "non-empty reason justifying the empty consolidation"
                ),
                outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
                reason_code=CognitiveItemUpdateReasonCode.REASON_REQUIRED.value,
            )

    # br_f9823bad — skipped/failed require non-empty reason.
    if status in (
        CognitiveItemStatus.SKIPPED.value,
        CognitiveItemStatus.FAILED.value,
    ) and (not isinstance(reason, str) or not reason.strip()):
        _reject(
            "reason_required",
            "skipped or failed status requires a non-empty reason",
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.REASON_REQUIRED.value,
        )

    store = CognitiveConsolidationItemStore(
        artifact_store=require_rebuild_audit_artifact_store()
    )

    # AC9 / IR3 — the agent workflow is shared by both transports. An R7 canonical
    # Learning partition-integrity HOLD/debt item (item.reason_code in
    # R7_HOLD_REASON_CODES) may ONLY be skipped/cleared by an explicit human
    # action via the REST surface; an agent must never mutate it here and
    # mask the hold. Fail-closed BEFORE the ledger write.
    current_item = next(
        (
            it
            for it in store.list_items(board_id, kg_generation_id)
            if it.item_id == item_id
        ),
        None,
    )
    if (
        current_item is not None
        and str(current_item.reason_code or "") in R7_HOLD_REASON_CODES
    ):
        _reject(
            "human_only_reason_code",
            (
                "this item is an R7 canonical Learning partition-integrity "
                "hold/debt; only an explicit human action may skip or clear it"
            ),
            outcome=CognitiveItemUpdateOutcome.VALIDATION_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.NONE.value,
        )

    try:
        updated_item = store.update_item(
            board_id=board_id,
            kg_generation_id=kg_generation_id,
            item_id=item_id,
            new_status=status,
            updated_by_agent_id=agent_id,
            consolidation_session_id=consolidation_session_id,
            reason=reason,
            outcome_type=outcome_type,
            evidence_refs=evidence_refs,
            generated_candidate_decision_ids=generated_candidate_decision_ids,
            promoted_formal_decision_ids=promoted_formal_decision_ids,
        )
    except Exception as exc:
        _emit_update_sample(
            board_id=safe_board_id,
            target_status=target_status_label,
            outcome=CognitiveItemUpdateOutcome.STORE_ERROR.value,
            reason_code=CognitiveItemUpdateReasonCode.NONE.value,
        )
        raise CognitivePendingUpdateError(
            "store_error",
            f"ledger update failed: {type(exc).__name__}",
            reason_code=CognitiveItemUpdateReasonCode.NONE.value,
        ) from exc

    if updated_item is None:
        _reject(
            "item_not_found",
            "item_id was not found in the requested generation",
            outcome=CognitiveItemUpdateOutcome.ITEM_NOT_FOUND.value,
            reason_code=CognitiveItemUpdateReasonCode.ITEM_NOT_FOUND.value,
        )

    # Recompute generation counts from the post-update ledger.
    full_items = store.list_items(board_id, kg_generation_id)
    counts = compute_status_counts(full_items)

    _emit_update_sample(
        board_id=safe_board_id,
        target_status=target_status_label,
        outcome=CognitiveItemUpdateOutcome.UPDATED.value,
        reason_code=CognitiveItemUpdateReasonCode.NONE.value,
    )

    return {
        "board_id": board_id,
        "kg_generation_id": kg_generation_id,
        "updated": True,
        "item": project_item_for_update_api(updated_item),
        "counts": counts,
    }
