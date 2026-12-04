"""Expose the Refinement research ledger through the existing Lite tools."""

from pydantic import ValidationError

from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import EntityNotFoundError
from core.application.use_cases.research_decision_ledger import (
    WriteResearchDecisionCommand,
    WriteResearchDecisionUseCase,
)
from core.domain.delivery_inventory import delivery_digest
from core.domain.research_decision_ledger import (
    ResearchDecisionAnchorType, ResearchDecisionContractError, ResearchDecisionStatus,
)
from core.models.research_decision_ledger import ResearchDecisionContentInput, ResearchDecisionEntryView
from core.ports.research_decision_ledger import ResearchDecisionIdempotencyConflict, ResearchDecisionPersistenceError
from core.services.research_decision_ledger import ResearchDecisionConflictError, ResearchDecisionValidationError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.inbound.lite_mcp_errors import LiteToolError


_READ = PermissionRequirement("refinement.research_decisions.read")
_WRITE = (
    PermissionRequirement("refinement.research_decisions.append"),
    PermissionRequirement("spec.entity.edit_fields"),
)
_OPEN = {ResearchDecisionStatus.OPEN, ResearchDecisionStatus.INVESTIGATING}


def _arguments(target, decision_id=None):
    arguments = {
        "board_id": target.board.id,
        "scope_ref": {"type": "refinement", "id": target.entity.id},
        "expected_revision": target.entity.version,
    }
    if decision_id is not None:
        arguments["decision_id"] = decision_id
    return arguments


def _entry_view(entry, head_revision):
    return {
        "decision_id": entry.ledger_id,
        "entry_id": entry.id,
        "head_revision": head_revision,
        "content": ResearchDecisionEntryView.from_domain(entry).content.model_dump(mode="json"),
    }


async def save_research_decision(arguments, actor, uow):
    from pulse_lite.inbound.lite_mcp_progress import _target

    board_id, refinement_id = arguments["board_id"], arguments["scope_ref"]["id"]
    await uow.begin_write()
    target = await _target(board_id, "refinement", refinement_id, actor, uow, include_archived=True)
    await require_all(actor, _READ, *_WRITE, uow=uow, board_id=board_id)
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_decision_save:refinement",
        "request_id": arguments["request_id"], "request_digest": delivery_digest(arguments),
    }
    replay = await uow.lite_progress.recall(**key)
    if replay is not None:
        return replay
    if target.status != "draft" or target.entity.archived:
        raise LiteToolError("POLICY_BLOCKED", "research_decision_draft_required",
                            "Research Decisions can be updated in Draft. Check pulse_next for the available transition.")
    if target.entity.version != arguments["expected_revision"]:
        raise LiteMutationConflict("research_decision_refinement_version_conflict")

    decision_id = arguments.get("decision_id")
    predecessor, head_revision = None, 0
    content = {"anchor": {"anchor_type": "refinement", "anchor_ref": refinement_id}}
    if decision_id is not None:
        current = await uow.services.research_decisions.get_current(
            board_id=board_id, refinement_id=refinement_id, ledger_id=decision_id,
        )
        if current is None:
            raise EntityNotFoundError("research_decision", decision_id)
        entry, head = current
        predecessor, head_revision = entry.id, head.revision
        content = ResearchDecisionEntryView.from_domain(entry).content.model_dump(mode="json")
    content.update(arguments["patch"])
    try:
        entry = ResearchDecisionContentInput.model_validate(content).to_domain()
    except (ValidationError, ResearchDecisionContractError) as exc:
        reason = getattr(exc, "code", "invalid_research_decision")
        raise LiteToolError(
            "VALIDATION_ERROR", reason,
            "Supply a research question and status. A resolved decision needs the choice, rationale, "
            "confidence from 0 to 1, and evidence references or a justification for their absence.",
        ) from exc
    if entry.status in {ResearchDecisionStatus.INVESTIGATING, ResearchDecisionStatus.DEFERRED} and not entry.rationale:
        raise LiteToolError("VALIDATION_ERROR", "research_decision_rationale_required",
                            "Use rationale for the next research action or the reason for deferring.")
    if entry.anchor.anchor_type is ResearchDecisionAnchorType.QA:
        await require_all(actor, PermissionRequirement("refinement.qa.read", entity="refinement", state=target.status),
                          uow=uow, board_id=board_id)
        question = await uow.services.refinements.get_question(entry.anchor.anchor_ref)
        if question is None or question.refinement_id != refinement_id:
            raise LiteToolError("VALIDATION_ERROR", "research_decision_question_unavailable",
                                "Use a Q&A ID from this Refinement's questions profile.")
    command = WriteResearchDecisionCommand(
        board_id=board_id, refinement_id=refinement_id, expected_refinement_version=target.entity.version,
        expected_head_revision=head_revision, content=entry, ledger_id=decision_id, supersedes_entry_id=predecessor,
        idempotency_key=delivery_digest(["lite-research-decision", actor.actor_id, arguments["request_id"]]),
    )
    try:
        result = await WriteResearchDecisionUseCase().execute(command, actor=actor, uow=uow, commit_changes=False)
    except ResearchDecisionIdempotencyConflict as exc:
        raise LiteMutationConflict("request_id_reused") from exc
    except (ResearchDecisionConflictError, ResearchDecisionPersistenceError) as exc:
        if "conflict" in exc.code:
            raise LiteMutationConflict(exc.code) from exc
        raise
    except (ValueError, ResearchDecisionValidationError) as exc:
        raise LiteToolError("VALIDATION_ERROR", getattr(exc, "code", str(exc)),
                            "Check the Research Decision scope and the supplied fields.") from exc
    await uow.prepare_mutation_result()
    receipt = result.receipt
    response = {
        "research_decision": _entry_view(receipt.entry, receipt.head.revision), "revision": receipt.refinement_version,
    }
    uow.lite_progress.remember(**key, response=response)
    return response


async def research_decision_guidance(target, actor, uow):
    if not decide_authorization(actor, _READ).allowed:
        return None, []
    can_write = target.status == "draft" and not target.entity.archived and all(
        decide_authorization(actor, permission).allowed for permission in _WRITE
    )
    current = await uow.services.research_decisions.list_current_entries_with_heads(
        board_id=target.board.id, refinement_id=target.entity.id,
    )
    guidance = {
        "read": {"tool": "pulse_read", "arguments": {
            "board_id": target.board.id, "target_type": "refinement",
            "target_id": target.entity.id, "profile": "research_decisions",
        }},
        "open_count": sum(entry.status in _OPEN for entry, _ in current),
    }
    if can_write:
        guidance["save"] = {"tool": "pulse_decision_save", "arguments": _arguments(target)}
    pending = []
    for entry, _ in current:
        if entry.status not in _OPEN:
            continue
        reason = entry.content.rationale or "Investigate the question and record the outcome."
        if target.status != "draft":
            reason += " Update this decision when the Refinement is editable in Draft."
        pending_item = {
            "id": entry.ledger_id, "kind": "research_decision",
            "source_ref": {"type": "refinement", "id": target.entity.id}, "blocking": False,
            "reason": f"{entry.content.unknown} {reason}",
            "next_action": "save_research_decision" if can_write else "review_research_decision",
        }
        if can_write:
            pending_item["command"] = {"tool": "pulse_decision_save", "arguments": _arguments(target, entry.ledger_id)}
        pending.append(pending_item)
    return guidance, pending


async def read_research_decisions(arguments, actor, uow):
    from pulse_lite.inbound.lite_mcp_progress import _page, _target

    board_id = arguments["board_id"]
    await uow.begin_consistent_read()
    target = await _target(board_id, arguments["target_type"], arguments["target_id"], actor, uow)
    await require_all(actor, _READ, uow=uow, board_id=board_id)
    store = uow.services.research_decisions
    refinement_id = target.entity.id if target.kind == "refinement" else target.entity.refinement_id
    version = target.revision if target.kind == "refinement" else target.entity.source_refinement_version
    items = []
    if target.kind == "refinement":
        current = await store.list_current_entries_with_heads(board_id=board_id, refinement_id=refinement_id)
        items = [_entry_view(entry, head.revision) for entry, head in current]
    elif refinement_id and version is not None:
        await _target(board_id, "refinement", refinement_id, actor, uow, include_archived=True)
        snapshot = await store.get_snapshot_for_version(board_id=board_id, refinement_id=refinement_id,
                                                        refinement_version=version)
        if snapshot is not None:
            items = [{"entry_id": head.entry_id, "decision_id": head.ledger_id, "head_revision": head.head_revision}
                     for head in snapshot.heads if head.status is ResearchDecisionStatus.RESOLVED]
    page, cursor = _page(items, delivery_digest([board_id, target.kind, target.entity.id, version, items]),
                         arguments.get("cursor"), arguments.get("limit", 25))
    if target.kind == "spec":
        for item in page:
            entry = await store.get_entry(board_id=board_id, refinement_id=refinement_id, entry_id=item["entry_id"])
            if entry is None:
                raise LiteToolError("STORE_INCOMPATIBLE", "research_decision_entry_missing",
                                    "The referenced Research Decision is unavailable.")
            item["content"] = ResearchDecisionEntryView.from_domain(entry).content.model_dump(mode="json")
    return {
        "result": {"refinement_id": refinement_id, "refinement_version": version, "items": page, "next_cursor": cursor},
        "revision": target.revision, "provenance": [{"type": target.kind, "id": target.entity.id}],
    }
