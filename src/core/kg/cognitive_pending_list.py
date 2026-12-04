"""Page the cognitive pending ledger for an authorized Board."""

from __future__ import annotations

from typing import Any

from core.kg.rebuild_audit import (
    CognitiveConsolidationItemStore,
    CognitiveItemListOutcome,
    CognitiveItemListReasonCode,
    CognitiveItemListSurface,
    CognitiveItemStatus,
    compute_status_counts,
    emit_list_sample,
    emit_operational_inspection_sample,
    project_item_for_api,
    require_rebuild_audit_artifact_store,
)

_VALID_STATUSES = frozenset(status.value for status in CognitiveItemStatus)


class CognitivePendingListError(Exception):
    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


def list_cognitive_pending_page(
    *,
    board_id: str,
    surface: CognitiveItemListSurface,
    kg_generation_id: str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    status_filter: str | None = None,
) -> dict[str, Any]:
    """Read one page and compute counts over the items returned."""
    effective_status = status if status is not None else status_filter
    status_present = effective_status is not None

    def record(outcome: CognitiveItemListOutcome, reason: CognitiveItemListReasonCode, count: int = 0) -> None:
        emit_list_sample(
            surface=surface.value, board_id=board_id, outcome=outcome.value,
            status_filter_present=status_present, reason_code=reason.value, item_count=count,
        )

    if status_present and effective_status not in _VALID_STATUSES:
        record(CognitiveItemListOutcome.VALIDATION_ERROR, CognitiveItemListReasonCode.INVALID_STATUS)
        raise CognitivePendingListError(
            "invalid_status", f"status must be one of {sorted(_VALID_STATUSES)}",
            provided=effective_status, reason_code=CognitiveItemListReasonCode.INVALID_STATUS.value,
        )
    if not isinstance(limit, int) or not 1 <= limit <= 200:
        raise CognitivePendingListError("invalid_limit", "limit must be an integer in [1, 200]", provided=limit)
    if not isinstance(offset, int) or offset < 0:
        raise CognitivePendingListError("invalid_offset", "offset must be a non-negative integer", provided=offset)

    try:
        store = CognitiveConsolidationItemStore(artifact_store=require_rebuild_audit_artifact_store())
        generation = kg_generation_id or store.latest_generation(board_id)
        if kg_generation_id and not store.record_exists(board_id, kg_generation_id):
            record(CognitiveItemListOutcome.NOT_FOUND, CognitiveItemListReasonCode.NO_GENERATION_FOUND)
            raise CognitivePendingListError(
                "generation_not_found", "no cognitive pending record exists for the requested generation",
                board_id=board_id, kg_generation_id=generation,
                reason_code=CognitiveItemListReasonCode.NO_GENERATION_FOUND.value,
            )
        items = [] if generation is None else store.list_items(
            board_id, generation, status_filter=effective_status, limit=limit, offset=offset,
        )
    except CognitivePendingListError:
        raise
    except Exception as exc:
        raise CognitivePendingListError("cognitive_pending_unavailable", "item store could not be read") from exc

    if generation is None:
        record(CognitiveItemListOutcome.NOT_FOUND, CognitiveItemListReasonCode.NO_GENERATION_FOUND)
    else:
        record(CognitiveItemListOutcome.SUCCESS, CognitiveItemListReasonCode.NONE, len(items))
        emit_operational_inspection_sample(
            signal="cognitive_pending", surface=surface.value, outcome="success",
            board_id=board_id, item_count=len(items),
        )
    return {
        "board_id": board_id, "selected_kg_generation_id": generation,
        "counts": compute_status_counts(items), "items": [project_item_for_api(item) for item in items],
    }
