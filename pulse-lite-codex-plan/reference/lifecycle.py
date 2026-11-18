"""Focused pure predicates for the 2.0-plan workflow and handoff semantics.

No roles, author segregation, human approval, backend or transport is modeled.
Completion receives an internally calculated guide in this reference; a real
service calculates it itself and never accepts an agent-authored proof object.
"""
from copy import deepcopy
import json
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parents[1] / "design/lifecycle.json").read_text())


class LifecycleConflict(ValueError):
    pass


def _inactive(value):
    return value.get("archived", False) or value.get("status") == "cancelled"


def validate_material_edit(target, *, target_type, material, ancestors=()):
    """Check lifecycle, never who authored the target or proposed the edit."""
    chain = [target, *ancestors]
    if any(_inactive(item) for item in chain):
        raise LifecycleConflict("inactive_target")
    if not material:
        return True
    if any(item.get("status") == "evaluate" for item in chain):
        raise LifecycleConflict("invalid_transition: revise_before_material_edit")
    if target_type in {"spec", "card", "discovery"} and target.get("status") == "done":
        raise LifecycleConflict("invalid_transition: reopen_before_material_edit")
    if any(item.get("status") == "done" for item in ancestors):
        raise LifecycleConflict("invalid_transition: reopen_ancestor_before_material_edit")
    return True


def validate_message_reply(question, answer):
    """A question's creator may answer it; IDs/context still must match."""
    if not question or question.get("kind") != "question":
        raise LifecycleConflict("dangling_reference: reply_to_must_be_question")
    if answer.get("kind") != "answer" or answer.get("reply_to") != question.get("id"):
        raise LifecycleConflict("invalid_arguments: answer_reply_to")
    if answer.get("project_id") != question.get("project_id") or answer.get("subject_ref") != question.get("subject_ref"):
        raise LifecycleConflict("scope_mismatch: question_context")
    return True


def transition(entity, *, target_type, action, expected_revision, reason=None, guide=None, spec_status=None, ancestors_inactive=False):
    """Apply one declared lifecycle action without changing item progress."""
    if entity.get("revision") != expected_revision:
        raise LifecycleConflict("revision_conflict")
    if ancestors_inactive:
        raise LifecycleConflict("inactive_target")
    overlays = RULES["container_overlay_actions"]["targets"]
    if action in {"archive", "restore"} and target_type in overlays:
        result = deepcopy(entity)
        wanted = action == "archive"
        if bool(result.get("archived", False)) != wanted:
            result["archived"] = wanted
            result["revision"] += 1
        return result
    if entity.get("archived", False):
        raise LifecycleConflict("inactive_target: restore_before_transition")
    rule = next((value for value in RULES["transitions"]
                 if value["target"] == target_type and value["action"] == action
                 and entity.get("status") in value["from"]), None)
    if rule is None:
        raise LifecycleConflict("invalid_transition")
    if rule.get("reason_required") and (not isinstance(reason, str) or not reason.strip()):
        raise LifecycleConflict("invalid_arguments: reason_required")
    if target_type == "card" and action in {"start", "complete"} and spec_status != "in_progress":
        raise LifecycleConflict("invalid_transition: start_spec_before_execution")
    if action == "complete" and target_type in {"spec", "card"}:
        ready = (guide and guide.get("status") == "complete" and guide.get("pending_count") == 0
                 and guide.get("implementation", {}).get("status") == "known"
                 and guide.get("implementation", {}).get("percent") == 100
                 and guide.get("validation", {}).get("status") == "known"
                 and guide.get("validation", {}).get("percent") == 100)
        if not ready:
            raise LifecycleConflict("pending_work")
        target = guide.get("target", {})
        if target.get("target_type") != target_type or target.get("target_id") != entity.get("id") or target.get("revision") != expected_revision:
            raise LifecycleConflict("revision_conflict: current_internal_guide_required")
    result = deepcopy(entity)
    result["status"] = rule["to"]
    result["revision"] += 1
    if target_type == "card" and action in {"resume", "complete", "reopen", "cancel"}:
        result["blocked_reason"] = None
    if target_type == "card" and action == "block":
        result["blocked_reason"] = reason
    return result
