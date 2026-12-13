"""Route Lite lifecycle verbs through the native move commands."""

from dataclasses import replace
import re

from pydantic import ValidationError

from core.application.use_cases.authorization import PermissionRequirement, require_all
from core.application.use_cases.quality_assessment import (
    RecordAmbiguityAssessmentCommand, RecordAmbiguityAssessmentUseCase,
)
from core.domain.quality_assessment import AssessmentKind, AssessmentSubjectType, QualityAssessmentContractError
from core.inbound.quality_assessment_error import project_quality_assessment_error
from core.models.quality_assessment import QualityFindingInput
from core.ports.quality_assessment import QualityAssessmentPersistenceError
from core.services.quality_assessment import QualityAssessmentError
from core.application.use_cases.base import ActorContext, CommandValidationError, PermissionDeniedError
from core.application.use_cases.card_crud import MoveCardCommand, MoveCardUseCase
from core.application.use_cases.card_crud import SubmitTaskValidationCommand, SubmitTaskValidationUseCase
from core.application.use_cases.move_ideation import MoveIdeationCommand, MoveIdeationUseCase
from core.application.use_cases.refinements_crud import MoveRefinementCommand, MoveRefinementUseCase
from core.application.use_cases.spec_crud import MoveSpecCommand, MoveSpecUseCase
from core.application.use_cases.stories_crud import MoveStoryCommand, MoveStoryUseCase
from core.application.use_cases.submit_spec_validation import (
    SubmitSpecValidationCommand, SubmitSpecValidationUseCase, require_spec_validation_receipt_read,
)
from core.domain.delivery_inventory import delivery_digest
from core.domain.human_validation_cycle import LifecycleTransitionConflictError
from core.domain.sdlc_registry import is_transition_allowed
from core.domain.spec_validation import (
    RequirementLintRequired, SPEC_VALIDATION_SOURCE_STATES,
    SpecValidationEditionConflict, SpecValidationGateNotReady, SpecValidationVersionConflict,
)
from core.models.schemas import CardMove, IdeationMove, RefinementMove, SpecMove, StoryMove
from core.ports.guideline_policy import GuidelinePolicyVersionConflict
from core.ports.spec_planning_manifest import SpecPlanningManifestConflict
from core.ports.spec_validation_receipts import SpecValidationIdempotencyConflict, SpecValidationReceiptScope
from core.services.ambiguity_assessment import AmbiguityGateError
from core.services.critical_context_guard import FullContextGuardError
from core.services.card_errors import CardOperationError
from core.services.gate_contracts import GATE_SPEC_CHECKLIST, GateContractError
from pulse_lite.adapters.sqlalchemy_lite_progress import LiteMutationConflict
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.code_evidence_remediation import SPEC_EVIDENCE_DISPOSITION_REQUIRED
from pulse_lite.inbound.lite_mcp_errors import (
    LiteToolError, full_context_denial, public_transition_blocker, spec_checklist_rejection, spec_gate_remediation,
    stale_revision,
)
from pulse_lite.inbound.lite_mcp_progress import (
    _Target, _accessible_board, _can_read_spec_planning, _guide, _load_target_entity, _target,
    require_gate_replay_access, transition_revision,
)
from pulse_lite.inbound.lite_mcp_spec_evaluations import save_spec_evaluation
from pulse_lite.inbound.lite_mcp_validation import require_validation_replay_access, validate_spec
from pulse_lite.inbound.ideation_evaluation import IdeationEvaluationScope, record_ideation_evaluation


_MOVES = {
    "story": (StoryMove, MoveStoryCommand, MoveStoryUseCase),
    "ideation": (IdeationMove, MoveIdeationCommand, MoveIdeationUseCase),
    "refinement": (RefinementMove, MoveRefinementCommand, MoveRefinementUseCase),
    "spec": (SpecMove, MoveSpecCommand, MoveSpecUseCase),
    "card": (CardMove, MoveCardCommand, MoveCardUseCase),
}

LITE_TRANSITION_DESTINATIONS = {
    "story": {
        "evaluate": {"draft": "triage"}, "revise": {"triage": "draft", "ready": "triage"},
        "complete": {"draft": "ready", "triage": "ready"},
    },
    "ideation": {
        "evaluate": {status: "evaluating" for status in ("draft", "review", "approved")},
        "revise": {"review": "draft", "evaluating": "draft"},
        "complete": {"evaluating": "done"}, "reopen": {"done": "draft", "cancelled": "draft"},
    },
    "refinement": {
        "evaluate": {state: "evaluating" for state in ("draft", "review", "approved")},
        "revise": {"evaluating": "draft", "review": "draft"},
        "complete": {state: "done" for state in ("evaluating", "review", "approved")},
        "reopen": {"done": "draft", "cancelled": "draft"},
    },
    "spec": {
        "evaluate": {"approved": "review"}, "approve": {"review": "approved"},
        "revise": {"review": "draft", "approved": "draft", "validated": "draft",
                   "in_progress": "draft", "done": "draft"},
        "validate": {"draft": "validated", "review": "validated", "approved": "validated", "in_progress": "validated"},
        "start": {"draft": "in_progress", "review": "in_progress", "validated": "in_progress"},
        "complete": {"in_progress": "done"}, "reopen": {"done": "in_progress", "cancelled": "draft"},
    },
    "card": {
        "start": {"not_started": "in_progress"}, "block": {"in_progress": "on_hold", "validation": "on_hold"},
        "resume": {"on_hold": "in_progress"}, "validate": {"in_progress": "validation"},
        "complete": {"in_progress": "done", "validation": "done"},
        "revise": {"in_progress": "not_started"},
        "reopen": {"done": "in_progress", "rejected": "in_progress",
                   "validation": "in_progress", "cancelled": "not_started"},
    },
}
_ERROR_REASON = re.compile(r"[a-z][a-z0-9_]{2,100}")


def _destination(target: _Target, action: str) -> str:
    kind = target.native_kind
    destination = "cancelled" if action == "cancel" else LITE_TRANSITION_DESTINATIONS[kind].get(action, {}).get(target.status)
    card_type = target.entity.card_type if kind == "card" else None
    if destination is None or not is_transition_allowed(kind, target.status, destination, card_type=card_type):
        raise LiteToolError(
            "UNSUPPORTED_ACTION", "transition_not_available", "This action is unavailable in the current lifecycle state.",
        )
    return destination


async def save_transition(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    board_id, ref = arguments["board_id"], arguments["entity_ref"]
    unified_validation = ref["type"] == "spec" and arguments["action"] == "validate" and "spec_validation" not in arguments
    if unified_validation and "validation" not in arguments:
        await uow.begin_consistent_read()
        target = await _target(board_id, "spec", ref["id"], actor, uow)
        return await validate_spec(target, arguments, actor, uow, submit_validation=_submit_validation,
                                   apply_move=_apply_move)

    await uow.begin_write()
    board = await _accessible_board(board_id, actor, uow)
    expected = int(arguments["expected_revision"])
    key = {
        "actor": actor, "board_id": board_id, "operation": "pulse_transition",
        "request_id": arguments["request_id"],
        "request_digest": delivery_digest({**arguments, "expected_revision": expected}),
    }
    replay = await uow.lite_progress.recall(**key)
    ambiguity_action = arguments["action"] == "record_ambiguity"
    review_action = arguments["action"] == "review_task"
    evaluation_action = arguments["action"] in {"submit_evaluation", "delete_evaluation"}
    target = await _target(
        board_id, ref["type"], ref["id"], actor, uow, board=board,
        include_archived=evaluation_action or replay is not None,
    )
    if ambiguity_action:
        await require_all(actor, PermissionRequirement(
            f"{target.native_kind}.quality.assess", entity=target.native_kind, state=target.status,
        ), uow=uow, board_id=board_id)
    if replay is not None:
        if review_action:
            await require_all(actor, PermissionRequirement("card.validation.submit"),
                              PermissionRequirement("card.validation.read"), uow=uow, board_id=board_id)
        if evaluation_action:
            await require_all(actor, PermissionRequirement("spec.evaluations.read"), uow=uow, board_id=board_id)
        else:
            if "validation_report" in replay:
                await require_validation_replay_access(target, replay, actor, uow)
            if "spec_validation" in replay:
                await require_spec_validation_receipt_read(
                    uow, actor=actor, board_id=board_id,
                    has_decomposition=bool(replay["spec_validation"]["decomposition_ids"]),
                )
            await require_gate_replay_access(target, replay["gates"], actor, uow)
        return replay
    if evaluation_action:
        response = await save_spec_evaluation(arguments, actor, uow, target)
        uow.lite_progress.remember(**key, response=response)
        return response
    current_revision = await transition_revision(target, uow)
    if current_revision != expected:
        if unified_validation:
            raise stale_revision("transition", expected, current_revision, spec_revision=target.entity.version)
        raise LiteMutationConflict("transition_revision_changed")

    legacy = arguments.get("spec_validation")
    bridge_legacy = legacy is not None and await _legacy_requires_lint(target, legacy, actor, uow)
    if unified_validation or bridge_legacy:
        response = await validate_spec(target, arguments, actor, uow, submit_validation=_submit_validation,
                                       apply_move=_apply_move)
        if not bridge_legacy or "spec_validation" in response:
            uow.lite_progress.remember(**key, response=response)
        return response

    validation = ambiguity = task_review = None
    if ambiguity_action:
        ambiguity = await _record_ambiguity(target, arguments, actor, uow)
        updated = replace(target, entity=await _load_target_entity(uow, target.native_kind, target.entity.id))
    elif review_action:
        task_review = await _submit_task_review(target, arguments, actor, uow)
        updated = replace(target, entity=await _load_target_entity(uow, target.native_kind, target.entity.id))
    elif "spec_validation" in arguments:
        # The native writer checks its receipt before applying the gates for a new submission.
        validation = await _submit_validation(target, arguments["spec_validation"], actor, uow)
        entity = await _load_target_entity(uow, "spec", target.entity.id)
        updated = replace(target, entity=entity, spec=entity)
    else:
        fields = {"status": _destination(target, arguments["action"]), **arguments.get("report", {})}
        if "reason" in arguments:
            fields["cancellation_reason"] = arguments["reason"]
        updated = await _apply_move(target, fields, actor, uow)
    try:
        await require_all(actor, PermissionRequirement(
            f"{target.native_kind}.entity.read", entity=target.native_kind, state=updated.status,
        ), uow=uow, board_id=board_id)
        guide = await _guide(updated, actor=actor, uow=uow, include_delivery_gates=True)
    except PermissionDeniedError:
        gates = []
        revision = await transition_revision(updated, uow)
    else:
        gates, revision = guide["gates"], guide["transition_revision"]
    response = {"state": updated.status, "revision": revision, "gates": gates}
    if ambiguity is not None:
        response["ambiguity_assessment"] = ambiguity
    if validation is not None:
        response["spec_validation"] = validation
    if task_review is not None:
        response["task_review"] = task_review
    uow.lite_progress.remember(**key, response=response)
    return response


async def _submit_task_review(target, arguments, actor, uow):
    if target.status != "validation":
        raise LiteToolError("POLICY_BLOCKED", "task_not_in_validation", "Use pulse_next to find work before reviewing the Task.")
    data = {
        **arguments["task_validation"],
        "expected_subject_version": target.entity.policy_version,
        "idempotency_key": "lite-task-review:" + delivery_digest([actor.actor_id, arguments["request_id"]]),
    }
    try:
        result = await SubmitTaskValidationUseCase().execute(
            SubmitTaskValidationCommand(target.entity.id, data), actor=actor, uow=uow, commit_changes=False,
        )
        await uow.prepare_mutation_result()
    except CommandValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_task_validation", str(exc)) from exc
    except CardOperationError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, str(exc)) from exc
    except GateContractError as exc:
        raise LiteToolError("POLICY_BLOCKED", exc.code, str(exc)) from exc
    return {key: result.validation[key] for key in ("id", "outcome")}


async def _record_ambiguity(
    target: _Target, arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict:
    if target.status == "draft":
        raise LiteToolError(
            "POLICY_BLOCKED", "assessment_requires_evaluating",
            "This artifact is still Draft. Use pulse_next, copy next_transition.arguments for action=evaluate when offered, "
            "add a request_id and call pulse_transition. Then refresh pulse_next and submit the assessment.",
            details={"current_lifecycle": "draft", "required_lifecycle": "evaluating"},
        )
    data = arguments["ambiguity_assessment"]
    entity_type = AssessmentSubjectType(target.native_kind)
    try:
        current = await uow.services.quality_assessments.get_current(
            board_id=target.board.id, subject_type=entity_type, subject_id=target.entity.id,
            assessment_kind=AssessmentKind.AMBIGUITY, subject_edition=target.entity.edition,
        )
        command = RecordAmbiguityAssessmentCommand(
            board_id=target.board.id, subject_type=entity_type, subject_id=target.entity.id,
            idempotency_key=delivery_digest(["lite-ambiguity", arguments["request_id"]]),
            expected_subject_version=target.entity.version, expected_subject_edition=target.entity.edition,
            expected_head_revision=current[1].revision if current else 0,
            score=data["score"], summary=data["summary"],
            findings=tuple(QualityFindingInput.model_validate(item).to_domain() for item in data.get("findings", ())),
        )
        if entity_type is AssessmentSubjectType.IDEATION:
            scope = IdeationEvaluationScope.model_validate(data["scope"]).model_dump() if "scope" in data else {}
            result = await record_ideation_evaluation(command, scope, actor=actor, uow=uow)
        else:
            result = await RecordAmbiguityAssessmentUseCase(
                preflight_reader=uow.quality_assessment_preflight(),
            ).execute(command, actor=actor, uow=uow)
        await uow.prepare_mutation_result()
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_ambiguity_assessment", "The assessment payload is invalid.") from exc
    except (QualityAssessmentError, QualityAssessmentPersistenceError, QualityAssessmentContractError) as exc:
        projected = project_quality_assessment_error(exc)
        code = {
            "forbidden": "POLICY_BLOCKED", "not_found": "NOT_FOUND",
            "conflict": "CONFLICT", "internal": "STORE_INCOMPATIBLE",
        }.get(projected["category"], "VALIDATION_ERROR")
        raise LiteToolError(
            code, projected["details"]["reason_code"], projected["message"], retryable=projected["retryable"],
        ) from exc
    return {"result_id": result.receipt_id, "subject_edition": result.subject_edition, "status": "accepted"}


async def _apply_move(target: _Target, fields: dict, actor: ActorContext, uow: CommunityUnitOfWork, *,
                      reuse_current_spec_assessment: bool = False,
                      planning_review_completed: bool = False) -> _Target:
    model, command, use_case = _MOVES[target.native_kind]
    identity = target.entity.id
    board_id = target.board.id
    try:
        data = model.model_validate(fields)
    except ValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_move_fields", "The native move payload is invalid.") from exc
    try:
        kwargs = {"reuse_current_spec_assessment": True} if reuse_current_spec_assessment else {}
        if planning_review_completed:
            kwargs["planning_review_completed"] = True
        await use_case().execute(command(identity, data, **kwargs), actor=actor, uow=uow, commit_changes=False)
        await uow.prepare_mutation_result()
    except (LifecycleTransitionConflictError, GuidelinePolicyVersionConflict) as exc:
        raise LiteMutationConflict("transition_revision_changed") from exc
    except FullContextGuardError as exc:
        raise await full_context_denial(uow, exc) from exc
    except AmbiguityGateError as exc:
        raise LiteToolError(
            "POLICY_BLOCKED", exc.code, public_transition_blocker(f"{exc.code}: {exc}"),
        ) from exc
    except ValueError as exc:
        if isinstance(exc, GateContractError) and exc.gate_type == GATE_SPEC_CHECKLIST:
            raise spec_checklist_rejection(exc, board_id=board_id) from exc
        reason = getattr(exc, "code", None) or str(exc).split(":", 1)[0]
        reason = reason if isinstance(reason, str) and _ERROR_REASON.fullmatch(reason) else "transition_rejected"
        if reason == "card_completion_report_required" and isinstance(exc, CardOperationError):
            raise LiteToolError("VALIDATION_ERROR", reason, str(exc),
                                details={**exc.facts, "remediation": exc.remediation}) from exc
        if reason == "refinement_scope_required":
            raise LiteToolError(
                "POLICY_BLOCKED", reason,
                "Save one or more non-blank scope items in patch.in_scope with pulse_discovery_save, then retry evaluate.",
                details={"field": "patch.in_scope", "remediation": {
                    "tool": "pulse_discovery_save",
                    "arguments": {"board_id": board_id, "kind": "refinement", "entity_id": identity,
                                  "expected_revision": await transition_revision(target, uow)},
                }},
            ) from exc
        if reason == "task_validation_required":
            action = "review_task" if target.status == "validation" else "validate"
            raise LiteToolError(
                "POLICY_BLOCKED", reason,
                f"This board requires Task review. Use pulse_transition action={action} when offered by pulse_next.",
                details={"next_action": action},
            ) from exc
        if reason == "impact_evidence_required" and isinstance(exc, CardOperationError):
            raise LiteToolError("POLICY_BLOCKED", reason, str(exc),
                                details={"field": "report.impact_evidence", **exc.facts}) from exc
        remediation = spec_gate_remediation(reason)
        details = None
        if reason == SPEC_EVIDENCE_DISPOSITION_REQUIRED:
            details = {"remediation": {
                "tool": "pulse_read",
                "arguments": {"board_id": board_id, "target_type": "spec", "target_id": identity,
                              "profile": "code_evidence_matrix"},
            }}
        raise LiteToolError(
            "POLICY_BLOCKED", reason, remediation or "The native lifecycle gate blocked this action.",
            details=details,
        ) from exc

    entity = await _load_target_entity(uow, target.native_kind, identity)
    progress_revision = (
        await uow.lite_progress.card_revision(board_id=board_id, card_id=entity.id)
        if target.native_kind == "card" else None
    )
    return replace(
        target, entity=entity, spec=entity if target.native_kind == "spec" else target.spec,
        progress_revision=progress_revision,
    )


async def _legacy_requires_lint(target: _Target, data: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> bool:
    if (
        target.status not in SPEC_VALIDATION_SOURCE_STATES
        or not (target.board.settings or {}).get("require_spec_validation", True)
        or not _can_read_spec_planning(actor, target.status, "spec.validation.submit")
    ):
        return False
    try:
        await uow.services.specs.require_planning_lint(target.entity)
    except RequirementLintRequired:
        scope = SpecValidationReceiptScope(
            board_id=target.board.id, spec_id=target.entity.id, actor_id=actor.actor_id,
            actor_kind=actor.actor_kind, idempotency_key=data["idempotency_key"],
        )
        # Existing native receipts must use their original replay path.
        return await uow.spec_validation_receipts.get(scope) is None
    return False


async def _submit_validation(
    target: _Target, data: dict, actor: ActorContext, uow: CommunityUnitOfWork, *,
    post_prerequisite_manifest=None,
) -> dict:
    try:
        result = await SubmitSpecValidationUseCase().execute(
            SubmitSpecValidationCommand(target.entity.id, data),
            actor=actor, uow=uow, commit_changes=False, post_prerequisite_manifest=post_prerequisite_manifest,
        )
        await uow.prepare_mutation_result()
    except CommandValidationError as exc:
        raise LiteToolError("VALIDATION_ERROR", "invalid_spec_validation", str(exc)) from exc
    except (SpecValidationEditionConflict, SpecValidationVersionConflict, SpecPlanningManifestConflict) as exc:
        raise LiteMutationConflict("spec_validation_source_changed") from exc
    except SpecValidationIdempotencyConflict as exc:
        raise LiteToolError(
            "CONFLICT", "spec_validation_request_changed",
            "Use a new validation idempotency key for different contents.",
        ) from exc
    except FullContextGuardError as exc:
        raise await full_context_denial(uow, exc) from exc
    except ValueError as exc:
        if isinstance(exc, SpecValidationGateNotReady) and exc.details.get("reason") in {
            "head_revision_conflict", "lifecycle_fence_conflict",
        }:
            raise LiteMutationConflict("spec_validation_source_changed") from exc
        if isinstance(exc, GateContractError) and exc.gate_type == GATE_SPEC_CHECKLIST:
            raise spec_checklist_rejection(exc, board_id=target.board.id) from exc
        reason = getattr(exc, "code", None) or "spec_validation_blocked"
        raise LiteToolError("POLICY_BLOCKED", reason, "The native Spec validation gate blocked this action.") from exc
    return result.payload
