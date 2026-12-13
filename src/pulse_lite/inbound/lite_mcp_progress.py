"""Compose the Lite progress guide with native access and lifecycle previews."""

from dataclasses import asdict, dataclass
from datetime import timezone
from hashlib import sha256
import re
from typing import Any, Literal

from core.application.lite_scope_progress import AuthoredProgressScope, LiteCompletion, evaluate_completion
from core.application.use_cases.allowed_transitions import ListAllowedTransitionsCommand, ListAllowedTransitionsUseCase
from core.application.use_cases.analytics_helpers import BoardBlockersCommand, BoardBlockersUseCase
from core.application.use_cases.authorization import (
    PermissionRequirement, decide_authorization, require_all, require_card_start_authorization, resolve_actor_permissions,
)
from core.application.use_cases.base import ActorContext, EntityNotFoundError, PermissionDeniedError
from core.application.use_cases.board_access import load_accessible_board
from core.application.use_cases.card_crud import GetTaskValidationCommand, GetTaskValidationUseCase
from core.application.use_cases.missing_link_context import GetMissingLinkContextUseCase, MISSING_LINK_CONTEXT_PERMISSIONS
from core.application.use_cases.mutation_permissions import entity_state, transition_permission_requirement
from core.application.use_cases.spec_crud import (
    AdmitTestVerificationReportCommand, AdmitTestVerificationReportUseCase,
    ExecuteTestScenarioEvidenceCommand, ExecuteTestScenarioEvidenceUseCase,
    SetTestScenarioStatusCommand, SetTestScenarioStatusUseCase,
)
from core.domain.delivery_inventory import COLLECTIONS, delivery_digest
from core.domain.human_validation_cycle import is_current_edition
from core.domain.quality_assessment import AssessmentKind, AssessmentSubjectType
from core.domain.scope_progress import ProgressMetric, ScopePending, ScopeProgress
from core.domain.spec_validation import SPEC_PLANNING_STATES
from core.domain.spec_knowledge_review import KNOWLEDGE_REVIEW_OPERATION
from core.models.delivery_evidence import CardDeliveryEvidenceCommand
from core.models.schemas import project_task_validation_public
from core.models.validation_cycle import project_validation_cycle
from core.ports.test_evidence import resolve_test_evidence_execution_issuer
from core.ports.validation_cycle import ValidationCycleReadAccessDenied
from core.services.ambiguity_assessment import AmbiguityGateError, AmbiguityGateReason, AmbiguityGateService
from core.services.card_errors import CardOperationError
from core.services.impact_evidence import resolve_impact_evidence_mode
from core.services.lite_completion import LITE_FINAL_REPORT_FIELDS, task_handoff_score_issues
from core.services.reviewer_separation import evaluate_task_reviewer_separation
from core.domain.task_validation_policy import resolve_task_validation_config
from core.services.spec_planning_readiness import read_planning_link_gaps
from pulse_lite.adapters.delivery_progress_reader import progress_item
from pulse_lite.adapters.lite_operational_resources import operational_resources
from pulse_lite.adapters.sqlalchemy_lite_progress import PROGRESS_RECEIPT, LiteMutationConflict, card_progress_metrics
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork
from pulse_lite.inbound.lite_mcp_context import effective_board_policy
from pulse_lite.inbound.lite_mcp_errors import AMBIGUITY_ASSESSMENT_GUIDANCE, LiteToolError, public_transition_blocker
from pulse_lite.inbound.lite_mcp_planning import (
    _PLAN_READ_PERMISSIONS, planning_item, project_unified_validation_actions,
)
from pulse_lite.inbound.lite_mcp_next_step import card_next_step, primary_next_step
from pulse_lite.inbound.lite_mcp_read import CARD_TYPE_BY_TARGET
from pulse_lite.inbound.lite_requirement_progress import project_requirement_progress
from pulse_lite.inbound.lite_mcp_research_decisions import research_decision_guidance


_PENDING_REASONS = {
    "criterion_unassigned": "The criterion has no active Card owner.",
    "criterion_ownership_ambiguous": "Multiple active Cards are assigned to this criterion.",
    "criterion_blocked": "The Card owner reported that the criterion is blocked.",
    "criterion_pending": "The current criterion has no completed result.",
    "card_without_criteria": "The Card has no active implementation criterion.",
    "card_without_spec": "The Card does not belong to a Spec.",
    "spec_without_criteria": "The Spec has no active implementation criterion.",
    "card_without_scenarios": "This Card requires a linked validation scenario.",
    "scenario_link_missing": "This declared scenario link cannot be resolved.",
    "scenario_failed": "The latest scenario result failed.",
    "scenario_blocked": "The latest scenario result is blocked.",
    "scenario_not_run": "The current scenario has no recorded result.",
    "scenario_stale": "The last result does not cover the current scenario.",
    "scenario_evidence_required": "Run the scenario on the latest work and report the actual result in pulse_report_progress. For a verification report, use the real observation time in observed_at with an explicit time zone.",
    "card_checkpoint_required": "Record a checkpoint for this execution in pulse_report_progress before handing off or completing the Task.",
}
_NEXT_STATES = frozenset({"triage", "ready", "evaluating", "review", "validated", "in_progress", "validation", "done"})
_CARD_PLANNING_STATES = frozenset({"not_started", "on_hold", "rejected"})
_CLOSED_STATES = frozenset({"done", "cancelled"})
_TEST_START_LINKS = frozenset({"card_without_scenarios", "scenario_link_missing"})
_TASK_LINK_GUIDANCE = (
    "Choose the active requirement or rule this Task implements. Call pulse_relation_save "
    "with relation_type=link_task and operation=add, using the Task as source and that item as target. "
    "Read the Task with pulse_read target_type=card profile=detail for spec_links, including the Spec edition "
    "and the exact Spec and Card revisions."
)
_CURSOR = re.compile(r"progress-v1:([0-9a-f]{64}):([1-9][0-9]{0,8})")
_TARGET_BY_CARD_TYPE = {kind: target for target, kind in CARD_TYPE_BY_TARGET.items()}


@dataclass(frozen=True, slots=True)
class _Target:
    board: Any
    entity: Any
    kind: str
    native_kind: str
    spec: Any | None
    progress_revision: int | None = None

    @property
    def status(self) -> str:
        return entity_state(self.entity) or "active"

    @property
    def revision(self) -> int:
        if self.progress_revision is not None:
            return self.progress_revision
        version = getattr(self.entity, "version", None)
        if version is not None:
            return version
        timestamp = self.entity.updated_at
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return int(timestamp.timestamp() * 1_000_000)


async def _accessible_board(board_id: str, actor: ActorContext, uow: CommunityUnitOfWork):
    board = await load_accessible_board(uow, board_id, actor)
    if board is None:
        raise EntityNotFoundError("board", board_id)
    await require_all(actor, PermissionRequirement("board.read"), uow=uow, board_id=board_id)
    return board


async def _load_target_entity(uow: CommunityUnitOfWork, kind: str, identity: str):
    service_name = "stories" if kind == "story" else f"{kind}s"
    service = getattr(uow.services, service_name)
    return await getattr(service, f"get_{kind}")(identity)


async def _target(
    board_id: str, kind: str, identity: str, actor: ActorContext, uow: CommunityUnitOfWork, *, board=None,
    include_archived: bool = False,
) -> _Target:
    if board is None:
        board = await _accessible_board(board_id, actor, uow)

    if kind == "board":
        if identity != board_id:
            raise EntityNotFoundError("board", identity)
        return _Target(board, board, kind, kind, None)

    native_kind = "card" if kind in {*CARD_TYPE_BY_TARGET, "card"} else kind
    entity = await _load_target_entity(uow, native_kind, identity)
    if entity is None or entity.board_id != board_id or (entity.archived and not include_archived):
        raise EntityNotFoundError(kind, identity)
    await require_all(actor, PermissionRequirement(
        f"{native_kind}.entity.read", entity=native_kind, state=entity_state(entity),
    ), uow=uow, board_id=board_id)
    if native_kind == "card":
        card_kind = _TARGET_BY_CARD_TYPE[str(getattr(entity.card_type, "value", entity.card_type))]
        if kind not in {"card", card_kind}:
            raise EntityNotFoundError(kind, identity)
        spec = await uow.services.specs.get_spec(entity.spec_id) if entity.spec_id else None
        if entity.spec_id and (spec is None or spec.board_id != board_id or (spec.archived and not include_archived)):
            raise EntityNotFoundError("spec", entity.spec_id)
        if spec is not None:
            await require_all(actor, PermissionRequirement(
                "spec.entity.read", entity="spec", state=entity_state(spec),
            ), uow=uow, board_id=board_id)
        revision = await uow.lite_progress.card_revision(board_id=board_id, card_id=identity)
        if revision is None:
            raise EntityNotFoundError(kind, identity)
        return _Target(board, entity, card_kind, native_kind, spec, progress_revision=revision)
    return _Target(board, entity, kind, native_kind, entity if native_kind == "spec" else None)


def _metric(metric: ProgressMetric) -> dict:
    return {**asdict(metric), "percent": metric.percent}


def _pending_reason(item: ScopePending) -> str:
    return f"{item.reason} {_PENDING_REASONS[item.kind]}" if item.reason else _PENDING_REASONS[item.kind]


def _pending(item: ScopePending, target: dict, *, blocking: bool) -> dict:
    source = dict(type=item.source_type, id=item.source_id)
    if source["type"] == "card" and source["id"] == target["id"]:
        source = target
    return {
        "id": item.id, "kind": item.kind, "source_ref": source, "blocking": blocking,
        "reason": _pending_reason(item), "next_action": item.next_action,
    }


async def _scope_assessment(
    target: _Target, actor: ActorContext, uow: CommunityUnitOfWork,
    scope: AuthoredProgressScope | None = None,
) -> tuple[ScopeProgress, LiteCompletion | None, AuthoredProgressScope | None]:
    board_id = target.board.id
    entity_id = target.entity.id
    progress = ScopeProgress(ProgressMetric(0, 0), ProgressMetric(0, 0), ())
    completion = None
    card_id = entity_id if target.native_kind == "card" else None
    if target.spec is not None:
        spec_id = target.spec.id
        if scope is None:
            scope = await uow.lite_progress.authored_scope(board_id=board_id, spec_id=spec_id)
        if scope is None:
            raise EntityNotFoundError("spec", spec_id)
        if card_id is None:
            states = await uow.lite_progress.active_card_states(board_id=board_id, spec_id=spec_id)
            await require_all(actor, *(
                PermissionRequirement("card.entity.read", entity="card", state=state.value)
                for state in states
            ), uow=uow, board_id=board_id)
        if card_id is None or card_id in scope.card_ids:
            progress = await uow.lite_progress.project(scope, board_id=board_id, spec_id=spec_id, card_id=card_id)
            completion = evaluate_completion(
                progress, scope, spec=target.spec, board=target.board,
                card=target.entity if card_id is not None else None,
            )
    elif card_id is not None:
        progress = ScopeProgress(progress.implementation, progress.validation, (
            ScopePending(f"card:{card_id}:no_spec", "card_without_spec", "card", card_id, "link_spec"),
        ))
    return progress, completion, scope


def _scope_progress_gate(target: _Target, completion: LiteCompletion, revision: int) -> dict:
    if completion.blockers:
        reason, result = "Current scope has blocking progress items.", "fail"
    elif completion.enforced:
        reason, result = "Current scope satisfies the configured progress requirements.", "pass"
    else:
        reason, result = "Progress is advisory for this scope.", "skipped"
    return {
        "id": f"{target.native_kind}.done.scope_progress", "enabled": completion.enforced,
        "severity": "blocking" if completion.enforced else "advisory",
        "scope": {"type": target.kind, "id": target.entity.id}, "revision": revision,
        "origin": "lite_scope_progress", "configuration": asdict(completion.requirements),
        "evaluation_reason": reason, "result": result,
    }


async def _missing_link_gate(
    target: _Target, revision: int, actor: ActorContext, uow: CommunityUnitOfWork,
) -> dict | None:
    context = await GetMissingLinkContextUseCase().execute(
        board_id=target.board.id, entity_type=target.native_kind,
        entity_id=target.entity.id, actor=actor, uow=uow,
    )
    if context.status == "not_authorized" or context.mode is None or context.would_block_done is None:
        return None
    blocking = context.mode == "blocking"
    if context.status == "unavailable":
        reason = "Current reference checks are unavailable."
    elif context.would_block_done:
        reason = "Correct the unresolved declared references before completion."
    elif context.finding_count:
        reason = "Unresolved declared references are advisory for this scope."
    else:
        reason = "Current declared references are resolved."
    return {
        "id": f"{target.native_kind}.done.missing_link_gate",
        "origin": context.authority, "configuration": {"mode": context.mode},
        "enabled": blocking, "severity": context.mode,
        "scope": {"type": target.kind, "id": target.entity.id}, "revision": revision,
        "evaluation_reason": reason,
        "result": "fail" if context.would_block_done else ("pass" if blocking else "skipped"),
    }


async def _ambiguity_gate(target: _Target, revision: int, uow: CommunityUnitOfWork) -> dict:
    entity = target.entity
    skipped = bool(entity.skip_ambiguity_gate) and is_current_edition(
        entity.skip_ambiguity_gate_edition, entity.edition,
    )
    try:
        decision = await AmbiguityGateService(uow.services.quality_assessments).evaluate(
            board_id=target.board.id, subject_type=target.native_kind, subject=entity,
            board_settings=target.board.settings, qa_items=list(entity.qa_items or ()), skipped=skipped,
        )
    except AmbiguityGateError as error:
        threshold = error.details.get("threshold")
        if threshold is None:
            raise
        reason_code = AmbiguityGateReason(error.code)
        reason, result = str(error), "fail"
        if reason_code in {AmbiguityGateReason.ASSESSMENT_MISSING, AmbiguityGateReason.ASSESSMENT_STALE}:
            reason = AMBIGUITY_ASSESSMENT_GUIDANCE
    else:
        threshold, reason_code = decision.threshold, decision.reason_code
        reason = {
            AmbiguityGateReason.DISABLED: "The Board has disabled the ambiguity gate.",
            AmbiguityGateReason.SKIPPED: "A human skip applies to the current edition.",
            AmbiguityGateReason.READY: "The current ambiguity assessment satisfies the Board threshold.",
        }[reason_code]
        result = "pass" if reason_code is AmbiguityGateReason.READY else "skipped"
    enabled = reason_code is not AmbiguityGateReason.DISABLED
    return {
        "id": f"{target.native_kind}.done.ambiguity", "enabled": enabled,
        "severity": "blocking" if enabled else "advisory",
        "scope": {"type": target.kind, "id": entity.id}, "revision": revision,
        "origin": "core_ambiguity_gate_v1",
        "configuration": {"maximum_score": threshold, "reason_code": reason_code.value},
        "evaluation_reason": reason, "result": result,
    }


async def require_gate_replay_access(
    target: _Target, gates: list[dict], actor: ActorContext, uow: CommunityUnitOfWork,
) -> None:
    gate_id = f"{target.native_kind}.done.missing_link_gate"
    if any(gate["id"] == gate_id for gate in gates):
        await require_all(
            actor, *(PermissionRequirement(flag) for flag in MISSING_LINK_CONTEXT_PERMISSIONS[target.native_kind]),
            uow=uow, board_id=target.board.id,
        )


async def _planning_links(
    target: _Target, actor: ActorContext, uow: CommunityUnitOfWork, completion: LiteCompletion | None,
) -> list[dict]:
    reference = {"type": target.kind, "id": target.entity.id}
    if target.native_kind == "card":
        if target.kind == "test" and completion is not None:
            return [_pending(item, reference, blocking=True)
                    for item in completion.blockers if item.kind in _TEST_START_LINKS]
        if target.kind == "task" and target.spec is not None:
            try:
                await uow.services.cards.check_card_requirement_link_gate(target.entity, target.spec, target.board)
            except CardOperationError as exc:
                if exc.code != "task_requirement_link_required":
                    raise
                return [_task_requirement_gap(target.entity.id)]
        return []

    def can_read(permission: str) -> bool:
        if permission == "card.entity.read":
            # The scope assessment already authorized all active Card states.
            return True
        return decide_authorization(actor, PermissionRequirement(
            permission, entity="spec", state=target.status,
        )).allowed

    pending = []
    async for gap in read_planning_link_gaps(uow.services.cards, target.entity, target.board, can_read=can_read):
        kind = gap.source_type
        if kind == "functional_requirement":
            action = "link_business_rule_to_requirement"
            reason = (
                "This functional requirement is missing a business rule under the Board's coverage policy. "
                "Use pulse_requirement_save with kind=business_rule, adding this requirement ID to "
                "patch.linked_requirements."
            )
        else:
            action = "link_task_to_requirement"
            reason = (
                "Link the responsible Task using pulse_relation_save with relation_type=link_task and "
                "operation=add. The Task is the source, and this item is the target. "
                "Read the Task with pulse_read target_type=card profile=detail to obtain the Spec and Card revisions."
            )
            if kind == "business_rule":
                reason = (
                    "Resolve inherited responsibility for this rule or link the responsible Task using "
                    "pulse_relation_save with relation_type=link_task."
                )
        if not gap.source_ids:
            pending.append({
                "id": f"{kind}:coverage", "kind": "planning_coverage_link_missing",
                "source_ref": reference, "blocking": True, "reason": str(gap), "next_action": action,
            })
        for identity in sorted(set(gap.source_ids)):
            if kind == "task":
                pending.append(_task_requirement_gap(identity))
                continue
            pending.append({
                "id": f"{kind}:{identity}:coverage_link", "kind": "planning_coverage_link_missing",
                "source_ref": {"type": kind, "id": identity}, "blocking": True,
                "reason": reason, "next_action": action,
            })
    return pending


def _task_requirement_gap(card_id: str) -> dict:
    return {
        "id": f"task:{card_id}:requirement_link", "kind": "task_requirement_link_required",
        "source_ref": {"type": "task", "id": card_id}, "blocking": True,
        "reason": _TASK_LINK_GUIDANCE, "next_action": "link_task_to_requirement",
    }


async def _guide(
    target: _Target, *, actor: ActorContext, uow: CommunityUnitOfWork,
    scope: AuthoredProgressScope | None = None, revision: int | None = None,
    cursor: str | None = None, limit: int | None = 25, include_delivery_gates: bool = False,
    include_execution_planning: bool = False, include_work: bool = True,
) -> dict:
    board_id, entity_id = target.board.id, target.entity.id
    reference = {"type": target.kind, "id": entity_id}
    revision = target.revision if revision is None else revision
    policy = effective_board_policy(target.board).model_dump(mode="json")
    if target.native_kind == "board":
        progress = await _board_assessment(
            target.board, actor, uow, cursor=cursor, limit=25 if limit is None else limit,
            purpose="guide",
        )
        payload = {
            "target": reference, "revision": progress["revision"], "lifecycle": target.status,
            "policy": policy, "policy_revision": delivery_digest(policy), "gates": [],
            "metrics": {phase: progress[phase] for phase in ("implementation", "validation")},
            "pending": progress["pending"], "total_pending": progress["total_pending"],
            "next_cursor": progress["next_cursor"],
            "next_actions": ["read_spec_progress"] if progress["total_pending"] else [],
            "resources": [
                {"uri": guide.uri, "revision": guide.version, "sha256": guide.sha256}
                for guide in operational_resources()
                if guide.name == "bootstrap"
            ],
        }
        return {**payload, "next_step": primary_next_step(board_id, payload, payload["pending"])}
    card_id = entity_id if target.native_kind == "card" else None
    progress, completion, scope = await _scope_assessment(target, actor, uow, scope)
    closed = target.status in _CLOSED_STATES
    planning = (
        (target.native_kind == "spec" and target.status in SPEC_PLANNING_STATES)
        or (target.native_kind == "card" and target.status in _CARD_PLANNING_STATES)
    )
    blockers = set(completion.blockers if completion else progress.pending)
    spec_report_visible = planning and target.native_kind == "spec" and include_execution_planning
    planning_links = await _planning_links(target, actor, uow, completion) if planning and not spec_report_visible else []
    pending = list(planning_links)
    gates, recommended = [], []
    validation_report = None
    projected_quality = False
    if spec_report_visible:
        from pulse_lite.inbound.lite_mcp_validation import validate_spec

        validated = await validate_spec(target, {}, actor, uow)
        validation_report = validated["validation_report"]
        if validation_report["next_action"] != "read_start_readiness":
            projected_quality = True
            pending.append(planning_item(
                "spec", entity_id, "validate_spec",
                "Review and resolve the items in validation_report.remaining_work.",
                kind="spec_validation",
            ))
    structural_pending = bool(planning_links) or projected_quality
    if not planning and (not closed or target.status == "done"):
        pending = [_pending(item, reference, blocking=item in blockers)
                   for item in (completion.pending if completion else progress.pending)]
        if target.status == "done":
            pending = [{
                **item, "next_action": "review_completed_scope",
                "reason": item["reason"] + " This scope is already Done. Review the affected Task before reopening it or creating a corrective Bug.",
            } for item in pending if item["blocking"]]
    rework_scores = ()
    can_submit_review = False
    if card_id is not None and target.kind != "test" and target.status == "validation":
        report = _latest_completion_report(target.entity) or {}
        rework_scores = task_handoff_score_issues(
            spec=target.spec, board=target.board, completeness=report.get("completeness"), drift=report.get("drift"),
        )
        if rework_scores:
            pending.append({
                "id": f"card:{card_id}:handoff_scores", "kind": "transition_blocked",
                "source_ref": reference, "blocking": True, "next_action": "transition:in_progress",
                "reason": " ".join((*rework_scores, "Reopen the Task, address the work that remains, and request review again.")),
            })
        elif not blockers:
            can_submit_review = all(decide_authorization(actor, requirement).allowed for requirement in (
                PermissionRequirement("card.validation.read"),
                PermissionRequirement("card.validation.submit", entity="card", state="validation"),
            )) and evaluate_task_reviewer_separation(
                board=target.board, reviewer_id=actor.actor_id, card=target.entity,
            ).allowed
    if include_delivery_gates or (not planning and target.status != "cancelled"):
        if completion is not None:
            gates.append(_scope_progress_gate(target, completion, revision))
        if target.native_kind in {"spec", "card"}:
            missing_link_gate = await _missing_link_gate(target, revision, actor, uow)
            if missing_link_gate is not None:
                gates.append(missing_link_gate)
    research = None
    if target.kind == "refinement" and not closed:
        research, research_pending = await research_decision_guidance(target, actor, uow)
        pending.extend(research_pending)
    done_blocked = bool(blockers) or any(gate["result"] == "fail" for gate in gates)
    if not closed:
        preview = await ListAllowedTransitionsUseCase().execute(
            ListAllowedTransitionsCommand(board_id, target.native_kind, entity_id=entity_id),
            actor=actor, uow=uow,
        )
        for transition in preview.read_model.allowed_transitions:
            destination = transition.to_status
            if target.native_kind == "spec" and destination in {"review", "approved"}:
                continue
            if planning and (destination == "done" or (card_id is not None and destination != "in_progress")):
                continue
            action = f"transition:{destination}"
            gate_id = f"{target.native_kind}.{destination}.{transition.gate}"
            blocked_reason = public_transition_blocker(transition.blocked_reason) if transition.blocked_reason else None
            reason_code = transition.blocked_reason.partition(":")[0] if transition.blocked_reason else None
            if not blocked_reason and destination in _NEXT_STATES and destination not in {"review", "validated"}:
                try:
                    if card_id and target.status == "not_started" and destination == "in_progress":
                        await require_card_start_authorization(
                            actor, card_type=target.entity.card_type.value, uow=uow, board_id=board_id,
                        )
                    else:
                        await require_all(actor, transition_permission_requirement(target.native_kind, target.status, destination),
                                          uow=uow, board_id=board_id)
                except PermissionDeniedError:
                    reason_code = "transition_permission_required"
                    blocked_reason = f"This connection cannot move this item to {transition.label}. Ask an authorized board member to advance it."
            if reason_code == "task_validation_required":
                if target.status == "validation":
                    if blockers or rework_scores:
                        blocked_reason = "Resolve the pending work before requesting review. Reopen the Task if implementation needs changes."
                    elif can_submit_review:
                        policy = resolve_task_validation_config(target.spec, target.board.settings or {})
                        recommended.append("transition:review_task")
                        blocked_reason = (
                            "Use pulse_transition with action review_task and task_validation. Assess the current work and proof. "
                            f"Minimum confidence {policy['min_confidence']}%, minimum completeness {policy['min_completeness']}%, "
                            f"maximum drift {policy['max_drift']}%."
                        )
                    else:
                        blocked_reason = "The Task is ready for its reviewer. Have an authorized reviewer follow pulse_next to submit review_task. Continue other eligible work from the Spec's pulse_next."
                else:
                    blocked_reason = "Finish implementation and verification, then use pulse_transition with action validate to request a Task review."
            link_blocked = destination == "in_progress" and structural_pending
            covered_by_planning = (
                (
                    structural_pending and reason_code in {"spec_validation_gate_required", "spec_validation_required",
                                                           "spec_execution_plan_incomplete"}
                    or projected_quality and reason_code in {
                        "spec_validation_gate_required", "spec_validation_required", "spec_evaluation_required",
                    }
                )
                and target.native_kind == "spec"
            )
            if blocked_reason and not covered_by_planning and not (
                reason_code == "task_requirement_link_required"
                and any(item["kind"] == reason_code for item in planning_links)
            ):
                pending.append({
                    "id": gate_id, "kind": "transition_blocked", "source_ref": reference,
                    "blocking": True, "reason": blocked_reason,
                    "next_action": {
                        "spec_dependencies_incomplete": "read_spec_dependencies",
                        "spec_status_too_early": "read_spec_progress",
                        "spec_validation_gate_required": "validate_spec",
                        "spec_validation_required": "validate_spec",
                        "spec_evaluation_required": "validate_spec",
                        "card_checkpoint_required": "record_checkpoint",
                        "refinement_scope_required": "define_refinement_scope",
                        "planning_pending_questions": "read_pending_questions",
                        "transition_permission_required": "request_transition_access",
                        "scope_progress_incomplete": "read_progress_blockers",
                        "task_validation_required": (
                            "read_progress_blockers" if blockers or rework_scores else
                            "transition:review_task" if can_submit_review else
                            "request_task_review" if target.status == "validation" else "transition:validation"
                        ),
                    }.get(reason_code, "resolve_gate"),
                })
                if reason_code == "refinement_scope_required":
                    pending[-1]["repair"] = {
                        "title": "Define refinement scope", "source_label": target.entity.title,
                        "reason_codes": [reason_code], "required_profiles": [],
                        "tool": "pulse_discovery_save", "fields": ["patch.in_scope"],
                    }
            elif not blocked_reason and not link_blocked and destination in _NEXT_STATES and (
                target.native_kind != "spec" or destination != "validated"
            ) and (
                target.native_kind != "story" or target.status != "ready" or destination != "triage"
            ) and (
                destination != "done" or not done_blocked
            ) and (
                target.status != "validation" or destination != "in_progress" or blockers or rework_scores
            ):
                recommended.append(action)
            gated = bool(blocked_reason or link_blocked or transition.policy_compliance or transition.gate != "none")
            gates.append({
                "id": gate_id, "enabled": gated, "severity": "blocking" if gated else "advisory",
                "scope": reference, "revision": revision,
                "origin": preview.read_model.source,
                "configuration": {
                    "registry_gate": transition.gate,
                    "preconditions": list(transition.preconditions),
                    "policy_compliance": transition.policy_compliance,
                },
                "evaluation_reason": blocked_reason or (
                    "Resolve the missing planning links before starting." if link_blocked else
                    "The transition preview allows this edge." if gated else "This edge has no configured gate."
                ),
                "result": "fail" if blocked_reason or link_blocked else ("pass" if gated else "skipped"),
            })
        if target.native_kind in {"ideation", "refinement"} and any(
            transition.to_status == "done" for transition in preview.read_model.allowed_transitions
        ):
            ambiguity = await _ambiguity_gate(target, revision, uow)
            gates.append(ambiguity)
            if ambiguity["result"] == "fail" and "transition:done" in recommended:
                recommended.remove("transition:done")
            if decide_authorization(actor, PermissionRequirement(
                f"{target.native_kind}.quality.assess", entity=target.native_kind, state=target.status,
            )).allowed:
                reason = AmbiguityGateReason(ambiguity["configuration"]["reason_code"])
                needs_assessment = reason in {AmbiguityGateReason.ASSESSMENT_MISSING, AmbiguityGateReason.ASSESSMENT_STALE}
                if reason is AmbiguityGateReason.DISABLED and target.native_kind == "ideation":
                    needs_assessment = await uow.services.quality_assessments.get_current(
                        board_id=board_id, subject_type=AssessmentSubjectType.IDEATION, subject_id=entity_id,
                        assessment_kind=AssessmentKind.AMBIGUITY, subject_edition=target.entity.edition,
                    ) is None
                if needs_assessment and await uow.quality_assessment_preflight().can_record_ambiguity(
                    actor_id=actor.actor_id, board_id=board_id, subject_type=AssessmentSubjectType(target.native_kind),
                    subject_id=entity_id, subject_version=target.entity.version, channel="mcp:quality_assess",
                ):
                    recommended.append("transition:record_ambiguity")

    guide_names = {"execution", "progress"} if target.native_kind == "card" else {
        "specification" if target.native_kind == "spec" else "discovery",
    }
    if target.native_kind in {"story", "ideation", "refinement", "spec", "card"}:
        guide_names.add("project-resources")
    if target.native_kind == "spec":
        guide_names.add("execution")
    if target.native_kind in {"refinement", "spec", "card"}:
        guide_names.add("knowledge")
    next_actions = [item["next_action"] for item in pending] + recommended
    if "transition:record_ambiguity" in recommended:
        next_actions.insert(0, "transition:record_ambiguity")
    if "transition:done" in recommended:
        # An admitted Done edge takes priority over advice about optional work or other edges.
        next_actions.insert(0, "transition:done")
    elif "transition:validation" in recommended:
        next_actions.insert(0, "transition:validation")
    elif "transition:review_task" in recommended:
        next_actions.insert(0, "transition:review_task")
    if target.status == "validation" and "transition:in_progress" in recommended:
        next_actions.insert(0, "transition:in_progress")
    completion_state = {
        "done": "pending" if done_blocked else "confirmed",
        "cancelled": "cancelled",
    }.get(target.status, "ready" if "transition:done" in recommended else "pending")
    payload = {
        "target": reference, "revision": revision,
        "lifecycle": target.status,
        "phase": "closed" if closed else "planning" if planning else "execution",
        "completion": {"state": completion_state},
        "policy": policy, "policy_revision": delivery_digest(policy), "gates": gates,
        "metrics": {
            "implementation": _metric(progress.implementation), "validation": _metric(progress.validation),
            "verified": _metric(progress.verified or ProgressMetric(0, 0)),
        },
        "total_pending": len(pending),
        "next_actions": list(dict.fromkeys(next_actions))[:3],
        "resources": [
            {"uri": guide.uri, "revision": guide.version, "sha256": guide.sha256}
            for guide in operational_resources() if guide.name in guide_names
        ],
    }
    if target.spec is not None:
        payload["spec_id"] = target.spec.id
        payload["spec_edition"] = target.spec.edition
        payload["spec_revision"] = target.spec.version
        if validation_report is not None:
            payload["validation_report"] = validation_report
        if card_id is not None and scope is not None and card_id in scope.card_ids:
            for bug_id, status in await uow.lite_progress.related_bugs(
                board_id=board_id, spec_id=target.spec.id, origin_id=card_id,
            ):
                try:
                    await require_all(actor, PermissionRequirement("card.entity.read", entity="card", state=status.value),
                                      uow=uow, board_id=board_id)
                except PermissionDeniedError:
                    continue
                payload["related_bug"] = {"type": "bug", "id": bug_id}
                break
    if target.native_kind != "board":
        payload["transition_revision"] = await transition_revision(target, uow, revision=revision)
    if target.native_kind in {"ideation", "refinement"}:
        action = next((action for marker, action in (
            ("transition:evaluating", "evaluate"),
            ("transition:record_ambiguity", "record_ambiguity"),
            ("transition:done", "complete"),
        ) if marker in recommended), None)
        if action is not None:
            payload["next_transition"] = {
                "tool": "pulse_transition",
                "arguments": {"board_id": board_id, "entity_ref": reference, "action": action,
                              "expected_revision": payload["transition_revision"]},
                "required_fields": ["request_id", "ambiguity_assessment"] if action == "record_ambiguity" else ["request_id"],
            }
    if target.native_kind == "spec" and "transition:in_progress" in recommended:
        payload["start_execution"] = {
            "tool": "pulse_transition",
            "arguments": {"board_id": board_id, "entity_ref": reference, "action": "start",
                          "expected_revision": payload["transition_revision"]},
        }
    if research is not None:
        payload["research_decisions"] = research
    if (include_execution_planning and target.native_kind == "spec"
            and target.status in {"draft", "validated", "in_progress"}
            and _can_read_spec_planning(actor, target.status, "spec.tests.read")):
        automated = {row["id"] for row in target.entity.test_scenarios or ()
                     if (row.get("verification_method") or "automated_test") == "automated_test"}
        runners, truncated = await _external_runners(board_id, entity_id, automated, actor)
        if setup := _verification_setup(automated, runners, truncated, board_id=board_id):
            payload["verification_setup"] = setup
    if include_work and card_id is not None and target.kind != "test":
        payload["work"] = await _card_work(
            target, actor, uow, scope=scope, progress=progress,
            transition_head=payload["transition_revision"],
            final_action=_final_action(recommended),
        )
        impact = payload["work"].get("reporting", {}).get("finalization", {}).get("impact", {})
        if impact.get("required") and impact.get("source") == "report":
            pending.insert(0, {
                "id": f"card:{card_id}:impact_evidence", "kind": "transition_blocked",
                "source_ref": reference, "blocking": True, "next_action": "provide_impact_evidence",
                "reason": "The board requires impact evidence. Record it in a checkpoint or include report.impact_evidence in finalization.",
            })
            payload["total_pending"] = len(pending)
    if include_work:
        payload["next_step"] = primary_next_step(board_id, payload, pending)
        if card_id is not None and target.status == "in_progress":
            ready, _ = await uow.services.cards.check_dependencies_met(entity_id)
            if not ready:
                payload["next_step"] = {
                    "state": "blocked",
                    "instruction": "Finish the dependencies listed in work.prerequisites before continuing this Task.",
                }
        if reference["type"] == "story" and target.status == "ready" and not decide_authorization(
            actor, PermissionRequirement("story.links.ideation", entity="story", state="ready"),
        ).allowed:
            payload["next_step"] = {
                "state": "blocked", "instruction": "Ask a board member with permission to link this Ready Story to an Ideation.",
            }
    identity = delivery_digest({"board": board_id, "guide": payload, "pending": pending})
    items, next_cursor = _page(pending, identity, cursor, limit)
    return {**payload, "pending": items, "next_cursor": next_cursor}


def _page(items: list[dict], identity: str, cursor: str | None, limit: int | None) -> tuple[list[dict], str | None]:
    cursor_id, offset = _parse_cursor(cursor)
    _check_cursor(cursor_id, identity, offset, len(items))
    end = len(items) if limit is None else offset + limit
    return items[offset:end], f"progress-v1:{identity}:{end}" if end < len(items) else None


def _parse_cursor(cursor: str | None) -> tuple[str | None, int]:
    if cursor is None:
        return None, 0
    match = _CURSOR.fullmatch(cursor)
    if match is None:
        raise LiteToolError("VALIDATION_ERROR", "progress_cursor_invalid", "The progress cursor is invalid.")
    return match[1], int(match[2])


def _check_cursor(cursor_id: str | None, identity: str, offset: int, total: int) -> None:
    if cursor_id is None:
        return
    if cursor_id != identity:
        raise LiteToolError("CONFLICT", "progress_cursor_stale", "Progress changed. Read the first page again.", retryable=True)
    if offset >= total:
        raise LiteToolError("VALIDATION_ERROR", "progress_cursor_invalid", "The progress cursor is invalid.")


async def _board_assessment(
    board, actor: ActorContext, uow: CommunityUnitOfWork, *, cursor: str | None, limit: int, purpose: str,
) -> dict:
    """Fold the active Spec scopes while retaining only the requested page."""
    cursor_id, offset = _parse_cursor(cursor)
    policy = effective_board_policy(board).model_dump(mode="json")
    transcript = sha256(delivery_digest({"board": board.id, "policy": policy}).encode("ascii"))
    checked: set[tuple[str, str]] = set()
    implemented = criteria = passed = scenarios = blockers = 0
    spec_count = pending_specs = 0
    rows = []
    async for source in uow.lite_progress.board_spec_progress(board.id):
        states = {("spec", source.status.value), *(("card", state.value) for state in source.card_states)}
        missing = states - checked
        if missing:
            await require_all(actor, *(
                PermissionRequirement(f"{kind}.entity.read", entity=kind, state=state)
                for kind, state in sorted(missing)
            ), uow=uow, board_id=board.id)
            checked.update(missing)
        progress = source.progress
        completion = evaluate_completion(progress, source.scope, spec=source, board=board)
        implemented += progress.implementation.completed
        criteria += progress.implementation.total
        passed += progress.validation.completed
        scenarios += progress.validation.total
        blockers += len(completion.blockers)
        summary = {
            "spec_id": source.id, "title": source.title, "spec_revision": source.version,
            "lifecycle": source.status.value,
            "implementation": _metric(progress.implementation),
            "validation": _metric(progress.validation),
            "blocking_count": len(completion.blockers), "pending_count": len(completion.pending),
        }
        transcript.update(delivery_digest({
            "spec": summary, "items": [asdict(item) for item in progress.items],
            "blockers": [item.id for item in completion.blockers],
            "pending": [item.id for item in completion.pending],
        }).encode("ascii"))
        if purpose == "summary" and offset <= spec_count < offset + limit:
            rows.append(summary)
        spec_count += 1
        lifecycle = source.status.value
        planning = lifecycle in SPEC_PLANNING_STATES
        if lifecycle not in _CLOSED_STATES and (planning or lifecycle == "in_progress" or completion.pending):
            if purpose == "guide" and offset <= pending_specs < offset + limit:
                rows.append({
                    "id": f"spec:{source.id}:progress",
                    "kind": "spec_planning" if planning else "spec_delivery_pending",
                    "source_ref": {"type": "spec", "id": source.id},
                    "blocking": bool(completion.blockers) and not planning,
                    "reason": (
                        "Read the Spec to check planning links and start readiness." if planning else
                        f"{len(completion.pending)} pending progress items, {len(completion.blockers)} blocking."
                        if completion.pending else
                        "Check remaining Task transitions and complete this Spec when permitted."
                    ),
                    "next_action": "read_spec_progress",
                })
            pending_specs += 1

    snapshot_id = transcript.hexdigest()
    identity = delivery_digest({"snapshot": snapshot_id, "purpose": purpose})
    total = spec_count if purpose == "summary" else pending_specs
    _check_cursor(cursor_id, identity, offset, total)
    end = offset + len(rows)
    details = {"specs": rows, "total_specs": spec_count} if purpose == "summary" else {
        "pending": rows, "total_pending": pending_specs,
    }
    return {
        **details, "board_id": board.id, "snapshot_id": snapshot_id,
        "revision": int(snapshot_id[:13], 16) + 1,
        "implementation": _metric(ProgressMetric(implemented, criteria)),
        "validation": _metric(ProgressMetric(passed, scenarios)),
        "blocking_count": blockers, "next_cursor": f"progress-v1:{identity}:{end}" if end < total else None,
    }


async def read_board_scope_progress(
    *, board_id: str, actor: ActorContext, uow: CommunityUnitOfWork, cursor: str | None, limit: int,
) -> dict:
    await uow.begin_consistent_read()
    board = await _accessible_board(board_id, actor, uow)
    return await _board_assessment(board, actor, uow, cursor=cursor, limit=limit, purpose="summary")


async def read_scope_progress(
    *, board_id: str, spec_id: str, card_id: str | None, actor: ActorContext,
    uow: CommunityUnitOfWork, cursor: str | None, limit: int, include_card_implementation: bool = False,
    include_requirements: bool = False, item_kind: Literal["criterion", "scenario"] | None = None,
    summary_only: bool = False,
) -> dict:
    """Return the criterion and scenario facts used by the guide and completion."""
    await uow.begin_consistent_read()
    target = await _target(board_id, "card" if card_id else "spec", card_id or spec_id, actor, uow)
    spec = target.spec
    if spec is None or spec.id != spec_id:
        raise EntityNotFoundError("spec", spec_id)
    if summary_only and cursor is None and item_kind is None and not include_requirements:
        saved = await uow.lite_progress.recorded_summary(
            board_id=board_id, spec_id=spec_id, edition=spec.edition, allow_previous=True,
        )
        if saved is not None:
            generation, summary, is_current = saved
            if card_id is None:
                states = await uow.lite_progress.active_card_states(board_id=board_id, spec_id=spec_id)
                await require_all(actor, *(
                    PermissionRequirement("card.entity.read", entity="card", state=state.value) for state in states
                ), uow=uow, board_id=board_id)
            empty = _metric(ProgressMetric(0, 0))
            fields = (("implementation", "card_implementation"), ("validation", "card_validation"), ("verified", "card_verification"))
            result = {
                "board_id": board_id, "spec_id": spec_id, "card_id": card_id, "revision": target.revision,
                "spec_revision": spec.version, "lifecycle": target.status, "snapshot_id": generation,
                "projection_id": generation, "projection_current": is_current,
                "blocking_count": None, "completion_gate": None, "items": [], "next_cursor": None,
                **{name: summary[name] if card_id is None else summary[source].get(card_id, empty)
                   for name, source in fields},
            }
            if include_card_implementation and card_id is None:
                result.update({key: summary[key] for key in ("card_implementation", "card_verification")})
            return result
    progress, completion, scope = await _scope_assessment(target, actor, uow)
    pending = completion.pending if completion is not None else progress.pending
    blockers = set(completion.blockers if completion is not None else pending)
    by_subject = {(entry.source_type, entry.source_id): entry for entry in pending
                  if entry.source_type in {"criterion", "scenario"}}
    labels = {
        ("criterion", item["id"]): item.get("text") for item in spec.acceptance_criteria or []
    }
    labels.update({
        ("scenario", item["id"]): item.get("title") for item in spec.test_scenarios or []
    })

    permissions = await resolve_actor_permissions(actor, uow, board_id)
    scenario_details_allowed = decide_authorization(
        actor, PermissionRequirement("spec.tests.read", entity="spec", state=entity_state(spec)),
        permissions=permissions,
    ).allowed
    items = []
    selected_subjects = {(item.kind, item.id) for item in progress.items}
    for item in progress.items:
        key = (item.kind, item.id)
        issue = by_subject.get(key)
        public_item = asdict(item)
        public_item.pop("verification_issue")
        if item.kind == "scenario" and not scenario_details_allowed:
            for field in ("reported_by", "reported_at", "summary", "verification_id"):
                public_item[field] = None
        items.append({
            **public_item, "label": labels.get(key) or item.id,
            "blocking": issue in blockers,
            "reason": _pending_reason(issue) if issue else None,
        })
    for issue in pending:
        if (issue.source_type, issue.source_id) in selected_subjects:
            continue
        items.append({
            "kind": "scope", "id": issue.id, "status": "pending",
            "label": issue.source_id, "blocking": issue in blockers,
            "reason": _PENDING_REASONS[issue.kind],
        })

    payload = {
        "board_id": board_id, "spec_id": spec_id, "card_id": card_id,
        "revision": target.revision, "spec_revision": spec.version, "lifecycle": target.status,
        "implementation": _metric(progress.implementation), "validation": _metric(progress.validation),
        "verified": _metric(progress.verified or ProgressMetric(0, 0)),
        "blocking_count": len(blockers),
        "completion_gate": _scope_progress_gate(target, completion, target.revision) if completion is not None else None,
    }
    if include_card_implementation and card_id is None and scope is not None:
        counts = card_progress_metrics(scope, progress)
        payload.update({key: counts[key] for key in ("card_implementation", "card_verification")})
    if include_requirements and scope is not None and all(
        decide_authorization(actor, PermissionRequirement(flag, entity="spec", state=entity_state(spec)),
                             permissions=permissions).allowed for flag in _PLAN_READ_PERMISSIONS
    ):
        plan = await uow.services.specs.read_execution_plan(spec)
        requirements = project_requirement_progress(spec, card_id, plan, progress)
        if requirements is not None:
            payload["requirement_progress"] = requirements.model_dump(mode="json")
    if card_id and decide_authorization(
        actor, PermissionRequirement("card.conclusion.read"), permissions=permissions,
    ).allowed:
        payload["latest_completion_report"] = _latest_completion_report(target.entity)
    if card_id and decide_authorization(
        actor, PermissionRequirement("code_traceability.evidence.read"), permissions=permissions,
    ).allowed:
        checkpoints = await uow.lite_progress.current_checkpoints(
            board_id=board_id, spec_ids=[spec_id], card_id=card_id,
        )
        if card_id in checkpoints:
            payload["latest_checkpoint"] = progress_item(checkpoints[card_id], set(), detail=True)
    if item_kind is not None:
        items = [item for item in items if item["kind"] == item_kind]
    snapshot_id = delivery_digest({
        "scope": payload, "items": items, **({"item_kind": item_kind} if item_kind is not None else {}),
    })
    page, next_cursor = _page(items, snapshot_id, cursor, limit)
    return {**payload, "snapshot_id": snapshot_id, "items": page, "next_cursor": next_cursor}


def _can_read_spec_planning(actor: ActorContext, state: str, permission: str) -> bool:
    requirement = (PermissionRequirement(permission, entity="spec", state=state)
                   if permission.startswith("spec.") else PermissionRequirement(permission))
    return decide_authorization(actor, requirement).allowed


async def next_progress(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    await uow.begin_consistent_read()
    target = await _target(arguments["board_id"], arguments["target_type"], arguments["target_id"], actor, uow)
    details = {}
    if "board_blockers" in arguments:
        selectors = arguments["board_blockers"]
        result = await BoardBlockersUseCase().execute(
            BoardBlockersCommand(
                target.board.id,
                stale_hours=int(selectors.get("stale_hours", 72)),
                filter_type=selectors.get("filter_type") or None,
            ),
            actor=actor, uow=uow,
        )
        details["board_blockers"] = result.data
    if "validation_cycle" in arguments:
        selectors = arguments["validation_cycle"]

        def can(permission: str) -> bool:
            return _can_read_spec_planning(actor, target.status, permission)

        try:
            cycle = await uow.spec_validation_cycle(
                subject=target.entity, can=can, include_previous=selectors.get("include_previous", False),
                offset=int(selectors.get("offset", 0)), limit=int(selectors.get("limit", 25)),
                include_planning=selectors.get("include_planning", False),
            )
        except ValidationCycleReadAccessDenied as exc:
            raise PermissionDeniedError(exc.code) from exc
        details["validation_cycle"] = project_validation_cycle(cycle)
    if "validation_id" in arguments:
        result = await GetTaskValidationUseCase().execute(
            GetTaskValidationCommand(target.entity.id, arguments["validation_id"]), actor=actor, uow=uow,
        )
        details["task_validation"] = project_task_validation_public(result.validation, card_id=target.entity.id)

    guide = await _guide(
        target, actor=actor, uow=uow, cursor=arguments.get("cursor"), limit=int(arguments.get("limit", 25)),
        include_execution_planning=True,
    )
    if "validation_cycle" in details:
        project_unified_validation_actions(details["validation_cycle"])
    if target.native_kind == "spec" and target.status == "in_progress":
        work_blockers = []
        async for row in uow.lite_progress.spec_work_cards(board_id=target.board.id, spec_id=target.entity.id):
            if not decide_authorization(actor, PermissionRequirement(
                "card.entity.read", entity="card", state=row.status.value,
            )).allowed:
                continue
            card = await _target(target.board.id, "card", row.id, actor, uow, board=target.board)
            card_guide = await _guide(card, actor=actor, uow=uow, include_work=False)
            actions = card_guide["next_actions"]
            if "transition:done" in actions:
                action = "complete"
            elif "transition:review_task" in actions:
                action = "review"
            elif "transition:validation" in actions:
                action = "validate"
            elif "transition:in_progress" in actions:
                action = {"not_started": "start", "on_hold": "resume", "rejected": "reopen",
                          "validation": "reopen"}.get(card.status, "continue")
            elif card.status in {"started", "in_progress"} and (card_guide["pending"] or card_guide["completion"]["state"] == "pending"):
                action = "continue"
            else:
                if len(work_blockers) < 10:
                    work_blockers.extend(card_guide["pending"][:1])
                continue
            work = await _card_work(
                card, actor, uow, transition_head=card_guide["transition_revision"],
                final_action=_final_action(actions),
            )
            if not work["context_accessible"]:
                if len(work_blockers) < 10:
                    work_blockers.append(planning_item(
                        card.kind, card.entity.id, "request_task_context",
                        "This connection cannot read the Task context required to do this work. Ask a board administrator to check access.",
                        kind="transition_blocked",
                    ))
                continue
            if action == "continue":
                ready, _ = await uow.services.cards.check_dependencies_met(card.entity.id)
                if not ready:
                    if len(work_blockers) < 10:
                        work_blockers.append(planning_item(
                            card.kind, card.entity.id, "resolve_prerequisites",
                            "Finish the Task's prerequisites before continuing.", kind="transition_blocked",
                        ))
                    continue
            step = card_next_step(target.board.id, {**card_guide, "work": work}, card_guide["pending"], selected_action=action)
            if step["state"] == "blocked":
                if len(work_blockers) < 10:
                    work_blockers.append(planning_item(
                        card.kind, card.entity.id, "resolve_task_blocker", step["instruction"], kind="transition_blocked",
                    ))
                continue
            details["next_work"] = {
                **work, "action": action, "target": card_guide["target"], "revision": card_guide["revision"],
                "transition_revision": card_guide["transition_revision"], "pending": card_guide["pending"],
                "next_step": step,
            }
            break
        if work_blockers:
            details["work_blockers"] = work_blockers[:10]
        if details.get("next_work") or details.get("work_blockers") and "transition:done" not in guide["next_actions"]:
            guide["next_step"] = primary_next_step(target.board.id, {**guide, **details}, guide["pending"])
    return {**guide, **details}


def _latest_completion_report(card):
    for report in reversed(card.conclusions or ()):
        if not isinstance(report, dict) or report.get("source") not in {"move_to_done", "move_to_validation"}:
            continue
        scores = ("completeness", "drift")
        if all(type(report.get(field)) is int and 0 <= report[field] <= 100
               and isinstance(report.get(f"{field}_justification"), str) and report[f"{field}_justification"].strip()
               for field in scores):
            return {
                "source": report["source"],
                **{key: report[key] for field in scores for key in (field, f"{field}_justification")},
                **{key: report[key] for key in ("author_id", "created_at") if isinstance(report.get(key), str)},
            }
    return None


def _final_action(actions):
    if "transition:done" in actions:
        return "complete"
    if "transition:validation" in actions:
        return "validate"
    return None


async def _card_work(target, actor, uow, *, transition_head, final_action, scope=None, progress=None):
    card, spec = target.entity, target.spec
    dependencies = await uow.services.cards.get_dependencies(card.id)
    prerequisites = []
    for dep in dependencies:
        state = entity_state(dep)
        if dep.board_id != target.board.id or not decide_authorization(actor, PermissionRequirement(
            "card.entity.read", entity="card", state=state,
        )).allowed:
            continue
        prerequisites.append({"id": dep.id, "title": dep.title, "status": state})
    result = {"title": card.title, "description": card.description, "details": card.details,
              "context_accessible": False, "prerequisites": prerequisites, "requirements": [],
              "decisions": [], "criteria": [], "scenarios": []}
    if spec is None:
        return result
    if not all(_can_read_spec_planning(actor, entity_state(spec), permission)
               for permission in _PLAN_READ_PERMISSIONS):
        return result
    card_states = await uow.lite_progress.active_card_states(board_id=target.board.id, spec_id=spec.id)
    if any(not decide_authorization(actor, PermissionRequirement(
        "card.entity.read", entity="card", state=state.value,
    )).allowed for state in card_states):
        return result
    result["reporting"] = {
        "tool": "pulse_report_progress",
        "arguments": {"board_id": target.board.id, "card_id": card.id,
                      "expected_revision": target.revision, "expected_spec_revision": spec.version},
        "request_id": "Choose a unique ID for each write. Reuse it only when retrying the same payload.",
        "checkpoint": (
            "While in progress, send summary and checkpoint after a meaningful change and before pausing, handing off or completing. "
            "Include checkpoint.remaining with the blocker or next step, source_state with recovery details, "
            "and impact_delta.files with repo-relative paths and what changed in each. "
            "For a project repository use repo=external:<repository-slug>, for example external:my-game. "
            "For an unregistered Git repository, use material_change=unknown and recoverability=external_workspace, "
            "with the actual clean/dirty workspace_state. Put the path, branch and commit in remaining. "
            "Omit source_ref and declared_revision."
        ),
        "implementation": (
            "Before editing code, use pulse_transition to start, resume or reopen the Task as allowed. "
            "Call pulse_next and confirm lifecycle=in_progress before implementing. "
            "Save each criterion result once with criterion_results. The same result updates its linked requirements "
            "in work.requirement_progress and in Delivery. Report only the criteria whose status changed."
        ),
        "verification": (
            "Report each linked Spec scenario in scenario_results. Use expected_spec_revision for validated_revision. "
            "Save material changes before verifying. Use verification for proof: an automated_test takes inline_replay or manifest_ref; inspection, "
            "demonstration and static_analysis take a report. Use blocked or not_run when you cannot verify. "
            "For an external automated test, use the scenario's external_runners[].runner_ref and the full Git commit. "
            "For a project runner, commit the executable test at its displayed test_selector. "
            "If the external runner is unavailable, record blocked with the test and runner needed, "
            "then consult pulse_next on the Spec for eligible work. "
            "A verification_id confirms recording; verification_status must be passed for current proof. "
            "For a report, use the actual observed_at after the material checkpoint, with its time zone. "
            "See pulse-lite://guides/progress for examples."
        ),
        "finish": (
            "Resolve execution blockers before submitting finalization. Use the actual scores and include all indicated report fields. "
            "After each transition, call pulse_next on the Task. "
            "Use action review_task when offered. Otherwise, request review only when pulse_next returns request_task_review. "
            "Call pulse_next on the Spec and continue its next_work until there is no eligible work. "
            "A Task is complete only when lifecycle=done and completion.state=confirmed."
        ),
    }
    if final_action is not None:
        finalization = {
            "tool": "pulse_transition",
            "arguments": {
                "board_id": target.board.id, "entity_ref": {"type": target.kind, "id": card.id},
                "action": final_action, "expected_revision": transition_head,
            },
            "report_fields": dict(LITE_FINAL_REPORT_FIELDS),
        }
        impact_mode, _ = resolve_impact_evidence_mode(target.board)
        if impact_mode != "off":
            checkpoint_impact = await uow.lite_progress.checkpoint_impact(
                board_id=target.board.id, spec_id=spec.id, card_id=card.id,
            )
            finalization["impact"] = {
                "required": impact_mode == "require",
                "source": "checkpoint" if checkpoint_impact is not None else "report",
            }
            if impact_mode == "require" and checkpoint_impact is None:
                finalization["report_fields"]["impact_evidence"] = (
                    "Include a populated files, symbols, surfaces or tests section. "
                    "Use repo=external:<repository-slug> for files outside Pulse."
                )
        result["reporting"]["finalization"] = finalization
        policy = resolve_task_validation_config(spec, target.board.settings or {})
        if policy["required"]:
            finalization["thresholds"] = {key: policy[key] for key in ("min_completeness", "max_drift")}
    if decide_authorization(actor, PermissionRequirement("card.conclusion.read")).allowed:
        result["completion_report"] = _latest_completion_report(card)
    if decide_authorization(actor, PermissionRequirement("code_traceability.evidence.read")).allowed:
        checkpoints = await uow.lite_progress.current_checkpoints(
            board_id=target.board.id, spec_ids=[spec.id], card_id=card.id,
        )
        if card.id in checkpoints:
            result["resume"] = {
                "latest_checkpoint": progress_item(checkpoints[card.id], set(), detail=True),
                "accumulated_impact": await uow.lite_progress.checkpoint_file_history(
                    board_id=target.board.id, spec_id=spec.id, card_id=card.id,
                ),
                "recovery": {"verified": False, "workspace_access": "unknown"},
            }
    plan = await uow.services.specs.read_execution_plan(spec)
    if scope is None:
        scope = await uow.lite_progress.authored_scope(board_id=target.board.id, spec_id=spec.id)
    if scope is None:
        return result
    result["context_accessible"] = True
    if progress is None:
        progress = await uow.lite_progress.project(scope, board_id=target.board.id, spec_id=spec.id, card_id=card.id)
    requirements = project_requirement_progress(spec, card.id, plan, progress, limit=100)
    if requirements is not None:
        result["requirement_progress"] = requirements.model_dump(mode="json")
    status_by_item = {(item.kind, item.id): item for item in progress.items}
    refs = ({row.binding.obligation_ref for row in plan.inventory.card_obligations(card.id)}
            if plan.inventory.population_complete else set())
    for prefix, field in COLLECTIONS:
        if prefix in {"ac", "decision"}:
            continue
        for row in getattr(spec, field, None) or ():
            if (f"{prefix}:{row['id']}" in refs or
                    not plan.inventory.population_complete and card.id in (row.get("linked_task_ids") or ())):
                result["requirements"].append({"kind": field, **{key: row[key] for key in (
                    "id", "title", "text", "rule", "when", "then", "description",
                ) if key in row}})
    for row in spec.decisions or ():
        obligations = (row.get("verification") or {}).get("obligation_refs") or ()
        if refs.intersection(obligations) or card.id in (row.get("linked_task_ids") or ()):
            result["decisions"].append({key: row[key] for key in ("id", "title", "rationale") if key in row})
    for field, rows, subjects, keys in (
        ("criteria", spec.acceptance_criteria, scope.criteria, ("id", "text")),
        ("scenarios", spec.test_scenarios, scope.scenarios, ("id", "title", "given", "when", "then", "verification_method", "linked_criteria")),
    ):
        item_kind = "criterion" if field == "criteria" else "scenario"
        for row in rows or ():
            subject = subjects.get(row["id"])
            if subject is None or card.id not in subject.card_ids:
                continue
            entry = {key: row[key] for key in keys if key in row}
            if item_kind == "scenario":
                entry["verification_method"] = row.get("verification_method") or "automated_test"
            status = status_by_item.get((item_kind, row["id"]))
            if status:
                entry["status"] = status.status
                if status.reported_status is not None:
                    entry["reported_status"] = status.reported_status
                if status.verification_status is not None:
                    entry["verification_status"] = status.verification_status
                if status.verification_id is not None:
                    entry["verification_id"] = status.verification_id
            result[field].append(entry)

    automated = {item["id"] for item in result["scenarios"] if item["verification_method"] == "automated_test"}
    runners, truncated = await _external_runners(target.board.id, spec.id, automated, actor)
    if runners is not None:
        for item in result["scenarios"]:
            if item["id"] in automated:
                scoped = sorted(runners.get(item["id"], []), key=lambda row: row["runner_ref"])
                item["external_runners"] = scoped[:10]
                item["external_runners_truncated"] = truncated or len(scoped) > 10
    if setup := _verification_setup(automated, runners, truncated, board_id=target.board.id):
        result["verification_setup"] = setup
    return result


async def _external_runners(board_id, spec_id, scenario_ids, actor):
    issuer = resolve_test_evidence_execution_issuer() if scenario_ids else None
    runner_refs = getattr(issuer, "scoped_runner_refs", None)
    if runner_refs and decide_authorization(actor, PermissionRequirement("spec.tests.execute")).allowed:
        return await runner_refs(board_id=board_id, spec_id=spec_id, scenario_ids=scenario_ids)
    return None, False


def _verification_setup(scenario_ids, runners, truncated, *, board_id):
    if not scenario_ids:
        return None
    unchecked = sorted(scenario_id for scenario_id in scenario_ids if not (runners or {}).get(scenario_id))
    instruction = (
        f"Board ID {board_id}. Check work.scenarios[].external_runners for an authorized runner and test_selector. "
        "If authorization is missing, send pulse_project_save runner_request once for the affected Task and repository. Check the Task discussion and recheck pulse_next. "
        "Eligible work can start. When proof is due, use pulse_report_progress to record blocked with notes "
        "if still unavailable. Use pulse_next to find other eligible work and recheck after authorization."
        if unchecked else
        "Read work.scenarios on each Task. For a project runner, write and commit the test at test_selector. "
        "Confirm each selected test asserts the planned outcome."
    )
    return {
        "automated_scenario_count": len(scenario_ids),
        "scenarios_to_check": unchecked[:25],
        "runner_lookup": "unavailable" if runners is None else "partial" if truncated else "checked",
        "truncated": len(unchecked) > 25,
        "instruction": instruction,
    }


async def transition_revision(target: _Target, uow: CommunityUnitOfWork, *, revision: int | None = None) -> int:
    head = await uow.lite_progress.lifecycle_event_head(
        board_id=target.board.id, entity_kind=target.native_kind, entity_id=target.entity.id,
    )
    basis = {
        "entity": target.entity.id, "kind": target.native_kind, "state": target.status,
        "revision": target.revision if revision is None else revision,
        "edition": getattr(target.entity, "edition", None), "head": head,
    }
    if getattr(target.entity, "archived", False):
        basis["archived"] = True
    if target.native_kind in {"story", "ideation", "refinement"}:
        basis["edit_head"] = await uow.lite_progress.discovery_edit_head(
            board_id=target.board.id, kind=target.native_kind, identity=target.entity.id,
        )
    if target.native_kind == "spec":
        review = await uow.lite_progress.spec_review(
            board_id=target.board.id, spec_id=target.entity.id, edition=target.entity.edition,
        )
        if review:
            basis["review_id"] = review["review_id"]
        knowledge = await uow.lite_progress.spec_review(
            board_id=target.board.id, spec_id=target.entity.id, edition=target.entity.edition,
            operation=KNOWLEDGE_REVIEW_OPERATION,
        )
        if knowledge:
            basis["knowledge_review_id"] = knowledge["review_id"]
    digest = delivery_digest(basis)
    # Thirteen hex digits keep the opaque revision exact in browser JSON.
    return int(digest[:13], 16) + 1


async def _load_progress_report(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork):
    board_id, card_id = arguments["board_id"], arguments["card_id"]
    target = await _target(board_id, "card", card_id, actor, uow, include_archived=True)
    criteria = arguments.get("criterion_results", [])
    scenarios = arguments.get("scenario_results", [])
    permissions = [PermissionRequirement("card.conclusion.write")]
    if scenarios:
        permissions.append(PermissionRequirement("spec.tests.execute"))
    await require_all(actor, *permissions, uow=uow, board_id=board_id)

    expected_revision = int(arguments["expected_revision"])
    expected_spec_revision = int(arguments["expected_spec_revision"])
    # Draft JSON Schema treats equivalent integral JSON values as integers.
    scenarios = [{**patch, "validated_revision": int(patch["validated_revision"])} for patch in scenarios]
    store = uow.lite_progress
    request = {
        **arguments, "expected_revision": expected_revision, "expected_spec_revision": expected_spec_revision,
        "scenario_results": scenarios,
    }
    request.pop("known_material_revision", None)
    current_spec_id = target.spec.id if target.spec is not None else None
    replay = await store.recall_progress(actor=actor, board_id=board_id, request=request, current_spec_id=current_spec_id)
    if replay is not None:
        original_spec_id, response = replay
        original_spec = target.spec
        if original_spec_id != current_spec_id:
            original_spec = (await _target(
                board_id, "spec", original_spec_id, actor, uow, board=target.board, include_archived=True,
            )).entity
        await require_gate_replay_access(target, response["next"]["gates"], actor, uow)
        saved_work = response["next"].get("work")
        if saved_work:
            if saved_work.get("completion_report"):
                await require_all(actor, PermissionRequirement("card.conclusion.read"), uow=uow, board_id=board_id)
            if any(item.get("external_runners") for item in saved_work.get("scenarios", [])):
                await require_all(actor, PermissionRequirement("spec.tests.execute"), uow=uow, board_id=board_id)
            if saved_work.get("resume"):
                await require_all(actor, PermissionRequirement("code_traceability.evidence.read"),
                                  uow=uow, board_id=board_id)
            if saved_work.get("context_accessible") and not all(
                _can_read_spec_planning(actor, entity_state(original_spec), permission)
                for permission in _PLAN_READ_PERMISSIONS
            ):
                raise PermissionDeniedError("spec_work_context_read")
            for dep in saved_work["prerequisites"]:
                await _target(board_id, "card", dep["id"], actor, uow, board=target.board, include_archived=True)
        return response, None
    if target.spec is None:
        raise LiteToolError("POLICY_BLOCKED", "progress_spec_required", "Link the Card to a Spec before reporting progress.")
    spec_id = target.spec.id
    key = {
        "actor": actor, "board_id": board_id, "operation": PROGRESS_RECEIPT,
        "request_id": arguments["request_id"],
        "request_digest": delivery_digest({**request, "spec_id": spec_id}),
    }
    if target.entity.archived:
        raise EntityNotFoundError("card", card_id)
    if target.spec.archived:
        raise EntityNotFoundError("spec", spec_id)
    if target.revision != expected_revision:
        raise LiteMutationConflict("card_revision_changed")
    if target.spec.version != expected_spec_revision:
        raise LiteMutationConflict("spec_revision_changed")
    if entity_state(target.spec) != "in_progress" or target.status == "cancelled":
        raise LiteToolError("POLICY_BLOCKED", "progress_lifecycle", "Report progress on an active Card in a Spec in progress.")

    scope = await store.authored_scope(board_id=board_id, spec_id=spec_id)
    if scope is None or card_id not in scope.card_ids:
        raise EntityNotFoundError("card", card_id)
    checkpoint = arguments.get("checkpoint")
    if checkpoint is not None and target.status != "in_progress":
        raise LiteToolError("POLICY_BLOCKED", "checkpoint_requires_active_task",
                            "Start the Task before saving a checkpoint. Save it before blocking or completing the Task.")
    if target.kind in {"task", "bug"} and target.status in _CARD_PLANNING_STATES:
        raise LiteToolError("POLICY_BLOCKED", "progress_requires_active_task",
                            "Use pulse_next to find the allowed transition. Confirm lifecycle=in_progress before reporting progress.")
    done = target.status == "done"
    if done and (criteria or not scenarios):
        raise LiteToolError("POLICY_BLOCKED", "progress_reopen_required", "Reopen the Card or report its implementation through a corrective Bug.")
    observations = await store.observations(scope, board_id=board_id, spec_id=spec_id) if done else {}
    new_scenarios = await store.scenarios_created_after_completion(
        board_id=board_id, spec_id=spec_id, card_id=card_id,
        scenario_ids=tuple(patch["scenario_id"] for patch in scenarios),
    ) if done else frozenset()
    updates = []
    related_ids = set()
    for kind, patches, subjects in (("criterion", criteria, scope.criteria), ("scenario", scenarios, scope.scenarios)):
        ids = [patch[f"{kind}_id"] for patch in patches]
        if len(ids) != len(set(ids)):
            raise LiteToolError("VALIDATION_ERROR", "duplicate_progress_item", "Each result may appear only once in a report.")
        for item_id, patch in zip(ids, patches, strict=True):
            subject = subjects.get(item_id)
            if subject is None or card_id not in subject.card_ids:
                raise EntityNotFoundError(kind, item_id)
            if subject.digest is None or (kind == "criterion" and len(subject.card_ids) != 1):
                raise LiteToolError("POLICY_BLOCKED", "progress_scope_unresolved", "Resolve the item's ownership or authored references before reporting.")
            if kind == "scenario":
                if patch["validated_revision"] != expected_spec_revision:
                    raise LiteMutationConflict("scenario_revision_changed")
                if done and (item_id not in new_scenarios or (kind, item_id) in observations):
                    raise LiteToolError("POLICY_BLOCKED", "progress_reopen_required", "Only a newly authored scenario can receive its first result on a completed Card.")
                related_ids.update(subject.card_ids)
            updates.append((kind, item_id, subject.digest, patch))

    return None, (target, key, updates, related_ids)


async def _issue_progress_proof(target, patch, actor, uow):
    if patch["status"] not in {"passed", "failed"}:
        raise LiteToolError("VALIDATION_ERROR", "scenario_verification_status",
                            "Use passed or failed with proof. Record blocked and not_run without verification.")
    verification = patch["verification"]
    if "report" in verification:
        scenario = next(row for row in target.spec.test_scenarios if row["id"] == patch["scenario_id"])
        if (scenario.get("verification_method") or "automated_test") == "automated_test":
            raise LiteToolError(
                "VALIDATION_ERROR", "automated_test_replay_required",
                "This automated_test needs executable verification. For an external project, use verification.inline_replay "
                "with runner_ref from this scenario's work.scenarios[].external_runners and the full Git commit as revision. "
                "For a managed replay, supply its registered verification.manifest_ref through pulse_report_progress. "
                "If the external runner is unavailable, record blocked "
                "with notes identifying the scenario and the required test runner, then check pulse_next on the Spec.",
                details={"scenario_id": patch["scenario_id"], "verification_method": "automated_test"},
            )
    try:
        if "report" in verification:
            command = AdmitTestVerificationReportCommand(target.spec.id, patch["scenario_id"], verification["report"])
            issued = await AdmitTestVerificationReportUseCase().execute(command, actor=actor, uow=uow)
        else:
            command = ExecuteTestScenarioEvidenceCommand(
                target.spec.id, patch["scenario_id"], patch["status"],
                manifest_ref=verification.get("manifest_ref", ""),
                inline_replay=verification.get("inline_replay"),
            )
            issued = await ExecuteTestScenarioEvidenceUseCase().execute(command, actor=actor, uow=uow)
        return issued.evidence
    except ValueError as exc:
        if ("manifest_ref" in verification and
                str(exc).startswith(("evidence_v2.manifest_not_found", "evidence_v2.secure_path_missing",
                                     "evidence_v2.manifest_unexpected_fields"))):
            raise LiteToolError(
                "VALIDATION_ERROR", "scenario_http_manifest_unavailable",
                f"Scenario {patch['scenario_id']}: verification.manifest_ref requires a registered replay. "
                "For a repository test use verification.inline_replay with this scenario's runner_ref and full Git commit. "
                "Check work.verification_setup in pulse_next. If authorization is missing, report blocked with notes.",
            ) from exc
        raise LiteToolError("VALIDATION_ERROR", "scenario_verification_rejected",
                            f"Scenario {patch['scenario_id']}: {exc}") from exc


async def report_progress(arguments: dict, actor: ActorContext, uow: CommunityUnitOfWork) -> dict:
    proofs = {}
    scenario_results = arguments.get("scenario_results", [])
    checkpoint = arguments.get("checkpoint")
    if (checkpoint and checkpoint["material_change"] != "none"
            and any("verification" in patch or "evidence" in patch for patch in scenario_results)):
        raise LiteToolError("VALIDATION_ERROR", "save_checkpoint_before_verification",
                            "Save this material checkpoint first. Then verify the saved work using the returned revisions.")
    if any("verification" in patch for patch in scenario_results):
        # The trusted issuer reserves scenario authority in a separate transaction.
        # Check scope before invoking it, then reacquire and validate all write fences.
        replay, report = await _load_progress_report(arguments, actor, uow)
        if replay is not None:
            return replay
        target, _, updates, _ = report
        for kind, item_id, _, patch in updates:
            if kind == "scenario" and "verification" in patch:
                proofs[item_id] = await _issue_progress_proof(target, patch, actor, uow)
        await uow.rollback()

    await uow.begin_write()
    replay, report = await _load_progress_report(arguments, actor, uow)
    if replay is not None:
        return replay
    target, key, updates, related_ids = report
    board_id, card_id, spec_id = target.board.id, target.entity.id, target.spec.id
    store = uow.lite_progress
    checkpoint_id = None
    if (checkpoint := arguments.get("checkpoint")) is not None:
        try:
            command = CardDeliveryEvidenceCommand(
                board_id=board_id, card_id=card_id, spec_id=spec_id,
                expected_card_version=target.entity.policy_version, expected_spec_edition=target.spec.edition,
                idempotency_key="lite-progress:" + delivery_digest({"actor": actor.actor_id, "request": arguments["request_id"]}),
                kind="progress", justification=arguments["summary"], progress=checkpoint,
            )
            recorded = await uow.services.delivery_evidence.record_card(
                command, actor_id=actor.actor_id, actor_kind=actor.actor_kind,
            )
            checkpoint_id = recorded["id"]
        except ValueError as exc:
            if any(reason in str(exc) for reason in (
                "delivery_progress_commit_claim_inconsistent", "delivery_progress_source_required",
                "delivery_progress_changed_source_required", "delivery_progress_source_unavailable",
            )):
                raise LiteToolError(
                    "VALIDATION_ERROR", "checkpoint_source_state_invalid",
                    "For a registered clean commit, set checkpoint.source_state to workspace_state=clean, "
                    "recoverability=declared_commit, source_ref and declared_revision. For an unregistered "
                    "repository, use material_change=unknown, recoverability=external_workspace and its actual "
                    "clean/dirty workspace_state. Omit source_ref and declared_revision and put the repository "
                    "path, branch, commit and next step in checkpoint.remaining.",
                ) from exc
            raise LiteToolError("VALIDATION_ERROR", "checkpoint_rejected", str(exc)) from exc

    await store.advance_card_revision(
        board_id=board_id, spec_id=spec_id, card_id=card_id, expected_revision=target.revision,
    )
    await store.advance_related_card_revisions(
        board_id=board_id, spec_id=spec_id, card_ids=frozenset(related_ids - {card_id}),
    )
    committed = {"criteria": [], "scenarios": []}
    for kind, item_id, digest, patch in updates:
        public_patch = {key: value for key, value in patch.items() if key not in {"verification", "evidence"}}
        if kind == "scenario" and (proof := proofs.get(item_id, patch.get("evidence"))) is not None:
            try:
                result = await SetTestScenarioStatusUseCase().execute(
                    SetTestScenarioStatusCommand(spec_id, item_id, patch["status"], proof),
                    actor=actor, uow=uow, commit_changes=False,
                )
            except ValueError as exc:
                raise LiteToolError("VALIDATION_ERROR", "scenario_verification_rejected",
                                    f"Scenario {item_id}: {exc}") from exc
            if result.result.get("verification_current"):
                public_patch["verification_id"] = result.result["accepted_result_id"]
        await store.record_result(
            actor=actor, board_id=board_id, spec_id=spec_id, card_id=card_id,
            kind=kind, item_id=item_id, subject_digest=digest, result=public_patch,
        )
        committed["criteria" if kind == "criterion" else "scenarios"].append(public_patch)
    if "summary" in arguments:
        committed["summary"] = arguments["summary"]
    if checkpoint_id:
        committed["checkpoint_id"] = checkpoint_id
    if updates:
        await store.invalidate_summary(board_id=board_id, spec_id=spec_id)
    await uow.prepare_mutation_result()
    target = await _target(board_id, "card", card_id, actor, uow, include_archived=True)
    guide = await _guide(target, actor=actor, uow=uow)
    verification_states = {row["id"]: row for row in guide.get("work", {}).get("scenarios", ())}
    for row in committed["scenarios"]:
        current = verification_states.get(row["scenario_id"], {})
        if row.get("verification_id") and current.get("verification_id") == row["verification_id"]:
            row["verification_status"] = current["verification_status"]
    response = {
        "card_revision": target.revision, "committed_results": committed,
        "next": guide,
    }
    store.remember(**key, response=response)
    return response
