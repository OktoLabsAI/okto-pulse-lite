"""Run the Spec validation checks as one Lite operation."""

from dataclasses import replace

from core.application.use_cases.authorization import PermissionRequirement, decide_authorization, require_all
from core.application.use_cases.base import PermissionDeniedError
from core.application.use_cases.checklist import (
    StartChecklistExecutionCommand, StartChecklistExecutionUseCase,
    SubmitChecklistExecutionCommand, SubmitChecklistExecutionUseCase, _preflight as checklist_preflight,
)
from core.application.use_cases.quality_assessment import RecordRequirementLintCommand, RecordRequirementLintUseCase
from core.application.use_cases.mutation_permissions import transition_permission_requirement
from core.application.use_cases.spec_crud import SubmitSpecEvaluationCommand, SubmitSpecEvaluationUseCase
from core.domain.checklist import ChecklistItemOutcome, ChecklistItemResult, ChecklistMode, SPECIFY_CHECKLIST_TEMPLATE_V1
from core.domain.code_traceability_kg import CODE_TRACEABILITY_KG_READ_PERMISSIONS
from core.domain.delivery_inventory import delivery_digest
from core.domain.quality_assessment import UnboundFindingAnchor, UnboundQualityFindingDraft
from core.domain.requirement_lint import (
    REQUIREMENT_LINT_RULESET_DIGEST, REQUIREMENT_LINT_SPEC_FIELDS, RequirementLintContext, RequirementLintContractError,
    RequirementLocale, lint_requirements, requirement_lint_children_from_spec_payload,
)
from core.domain.spec_validation import SPEC_VALIDATION_SOURCE_STATES
from core.domain.spec_qualitative_assessment import (
    SpecQualitativeAssessment, describe_spec_qualitative_review, spec_qualitative_thresholds,
)
from core.domain.spec_knowledge_review import KNOWLEDGE_REVIEW_OPERATION
from core.ports.spec_planning_manifest import SpecPlanningManifest, SpecPlanningManifestConflict, SpecPlanningManifestUnavailable
from core.services.checklist import ChecklistError
from core.services.spec_planning_readiness import _COVERAGE_READ_PERMISSIONS
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_planning import (
    _OBLIGATION_TYPES, _PLAN_READ_PERMISSIONS, _source_labels,
    read_execution_planning, repair_arguments, validation_work,
)
from pulse_lite.inbound.lite_mcp_progress import _can_read_spec_planning, transition_revision
from pulse_lite.inbound.lite_mcp_spec_structure import CODE_EVIDENCE_LINK_PERMISSION
from pulse_lite.inbound.lite_spec_knowledge_review import can_read_knowledge_source, inspect_knowledge


# Missing prose signals can be supplied by a linked scenario or other Spec
# evidence. Empty statements and placeholders merit review in their own right.
_ACTIONABLE_LINT_RULES = frozenset({
    "requirement_text_empty", "requirement_neutral_placeholder", "requirement_localized_placeholder",
})


def _check(key, state, reason, message, *, mode="blocking"):
    return {
        "key": key, "state": state, "mode": mode, "applicable": True,
        "native_result": None, "result_ids": [], "reason_codes": [reason] if reason else [],
        "message": message, "next_action": None,
    }


def _lint(spec, board):
    rows = {
        field: [{"status": "active", **row} if isinstance(row, dict) else row for row in getattr(spec, field) or ()]
        for field, _ in REQUIREMENT_LINT_SPEC_FIELDS
    }
    locales = tuple(RequirementLocale(code.split("-", 1)[0]) for code in (board.settings or {}).get("lint_languages", ()))
    children = requirement_lint_children_from_spec_payload(rows)
    lint = lint_requirements(
        children,
        context=RequirementLintContext(spec.board_id, spec.id, spec.version, delivery_digest(rows),
                                       RequirementLocale.UNKNOWN, locales),
    )
    source_types = {child.child_id: _OBLIGATION_TYPES[child.entity_type.value] for child in children}
    actionable = {}
    for finding in lint.findings:
        source_id = finding.anchor.anchor_ref
        if finding.rule_code in _ACTIONABLE_LINT_RULES and source_id not in actionable:
            actionable[source_id] = {
                "source_ref": {"type": source_types[source_id], "id": source_id},
                "title": finding.title,
                "remediation": finding.remediation,
            }
    return lint, list(actionable.values())


async def _record_lint(spec, lint, request_id, actor, uow):
    reader = uow.quality_assessment_preflight()
    preflight = await reader.resolve_requirement_lint_preflight(
        spec_id=spec.id, actor_id=actor.actor_id, realm_scope=actor.require_realm_scope(),
    )
    if preflight.ruleset_digest != REQUIREMENT_LINT_RULESET_DIGEST:
        raise LiteToolError("POLICY_BLOCKED", "requirement_lint_ruleset_conflict",
                            "The current edition uses a different Requirement Lint ruleset.")
    command = RecordRequirementLintCommand(
        board_id=spec.board_id, spec_id=spec.id,
        idempotency_key=delivery_digest(["lite-spec-validate-lint", request_id]),
        expected_subject_version=spec.version, expected_subject_edition=spec.edition,
        expected_head_revision=preflight.submission_fence.expected_head_revision,
        ruleset_digest=lint.ruleset_digest, score=lint.score,
        summary="Deterministic Requirement Lint run by the unified Spec validation operation.",
        findings=tuple(
            UnboundQualityFindingDraft(
                finding_key=finding.finding_key, category_code=finding.category_code, severity=finding.severity,
                confidence=finding.confidence, deterministic=True, title=finding.title, detail=finding.detail,
                anchor=UnboundFindingAnchor(anchor_type=finding.anchor.anchor_type, anchor_ref=finding.anchor.anchor_ref),
                remediation=finding.remediation, rule_code=finding.rule_code,
            ) for finding in lint.findings
        ),
    )
    await RecordRequirementLintUseCase(preflight_reader=reader).execute(command, actor=actor, uow=uow)


async def _record_checklist(spec, items, actor, uow):
    preflight = await checklist_preflight(uow, board_id=spec.board_id, spec_id=spec.id)
    if preflight.binding.mode is ChecklistMode.OFF:
        raise LiteToolError("VALIDATION_ERROR", "checklist_disabled", "The Board has disabled the checklist.")
    results = tuple(ChecklistItemResult(
        item_id=item["item_id"], outcome=ChecklistItemOutcome(item["outcome"]),
        anchor=item["anchor"], rationale=item.get("rationale"),
    ) for item in items)
    started = await StartChecklistExecutionUseCase().execute(
        StartChecklistExecutionCommand(spec.board_id, spec.id, spec.version, spec.edition, preflight.binding.version),
        actor=actor, uow=uow, commit_changes=False,
    )
    await SubmitChecklistExecutionUseCase().execute(
        SubmitChecklistExecutionCommand(spec.board_id, spec.id, started.execution.id, spec.edition, spec.version, results),
        actor=actor, uow=uow, commit_changes=False,
    )


async def validate_spec(target, arguments, actor, uow, *, submit_validation=None, apply_move=None):
    spec, board = target.entity, target.board
    payload = arguments.get("validation")
    legacy = arguments.get("spec_validation")
    if legacy is not None:
        payload = {
            "expected_planning_manifest": legacy["expected_planning_manifest"],
            "assessment": legacy,
            "decomposition": legacy.get("decomposition"),
        }
    editable = target.status in SPEC_VALIDATION_SOURCE_STATES and not spec.archived
    if payload is not None and not editable:
        raise LiteToolError("POLICY_BLOCKED", "spec_validation_not_editable",
                            "Read the Spec report before reopening a new validation edition.")

    states = await uow.lite_progress.active_card_states(board_id=board.id, spec_id=spec.id)
    cards_visible = _can_read_spec_planning(actor, target.status, "card.entity.read") and all(
        decide_authorization(actor, PermissionRequirement("card.entity.read", entity="card", state=state.value)).allowed
        for state in states
    )

    def can(flag):
        return cards_visible if flag == "card.entity.read" else _can_read_spec_planning(actor, target.status, flag)

    coverage_gaps = []

    async def readiness():
        coverage_gaps.clear()
        result = await uow.services.specs.get_planning_readiness(
            spec, board, can_read=can, can_act=can, link_gaps=coverage_gaps,
        )
        components = {item.key: {**item.to_dict(), "next_action": None}
                      for item in result.components if item.key != "policy_compliance"}
        if legacy is None:
            for key in ("spec_validation", "decomposition", "test_card_coverage"):
                components.pop(key)
            return components
        quality = components["spec_validation"]
        if (spec.status.value in SPEC_VALIDATION_SOURCE_STATES and quality["mode"] == "blocking"
                and quality["state"] == "ready" and not uow.services.specs.current_spec_assessment_is_approved(spec, board)):
            components["spec_validation"] = _check(
                "spec_validation", "blocked", "spec_validation_current_evidence_required",
                "The previous assessment does not cover the current Spec version or Board score thresholds.",
            )
        return components

    async def manifest():
        basis, = await uow.spec_planning_manifest.read_many(board_id=board.id, spec_ids=(spec.id,))
        return basis

    if payload is not None:
        try:
            expected = SpecPlanningManifest.model_validate(payload["expected_planning_manifest"])
            if (expected.board_id, expected.spec_id) != (board.id, spec.id):
                raise SpecPlanningManifestConflict("Planning manifest does not identify the current Spec.")
            await uow.spec_planning_manifest.require_current(expected)
        except SpecPlanningManifestConflict as exc:
            raise LiteToolError(
                "CONFLICT", "spec_validation_source_changed",
                "Planning inputs changed. Rerun the same validation without evidence and review the changes before submitting.",
                retryable=True, details={
                    "spec_revision": spec.version, "current_revision": await transition_revision(target, uow),
                    "revision_kind": "transition",
                },
            ) from exc

    checks = await readiness()
    knowledge, knowledge_updates = await inspect_knowledge(
        spec, board, actor, uow, editable=editable, payload=payload, can=can,
    )
    knowledge_pending = [item for item in knowledge["findings"] if not item["resolution"]]
    if knowledge_pending:
        checks["knowledge_review"] = _check(
            "knowledge_review", "blocked", "spec_knowledge_findings_open",
            "Review the decisions and prior knowledge shown in this report.",
        )
    elif knowledge["state"] in {"unavailable", "restricted"}:
        checks["knowledge_review"] = _check(
            "knowledge_review", "unavailable",
            "spec_knowledge_read_access_required" if knowledge["state"] == "restricted" else "spec_knowledge_unavailable",
            "The graph comparison could not be verified.", mode="advisory",
        )
    elif knowledge["state"] == "checked":
        checks["knowledge_review"] = _check("knowledge_review", "ready", None, "Knowledge comparison complete.")
    plan = None
    if cards_visible:
        plan = await read_execution_planning(spec, uow.services.specs, can_read=can)
    gaps = plan.gaps if plan is not None else []
    checks["execution_plan"] = _check(
        "execution_plan", "unavailable" if plan is None else "ready" if plan.complete else "blocked",
        "execution_plan_read_access_required" if plan is None else None if plan.complete else "spec_execution_plan_incomplete",
        "Read access to the execution plan is required." if plan is None
        else "The execution plan is complete." if plan.complete else f"The execution plan has {len(gaps)} item(s) to repair before work can start.",
    )

    lint = None
    lint_attached = None
    if (legacy is None or editable) and can("spec.quality.read"):
        try:
            lint, actionable_lint = _lint(spec, board)
        except (RequirementLintContractError, ValueError):
            checks["requirement_lint"] = _check(
                "requirement_lint", "unavailable", "requirement_lint_inputs_invalid",
                "Requirement Lint could not read canonical requirements, criteria or the Board language profile.",
                mode="advisory" if legacy is None else "blocking",
            )
        else:
            existing_lint_ids = checks["requirement_lint"]["result_ids"]
            checks["requirement_lint"] = _check(
                "requirement_lint", "ready", None,
                f"Requirement Lint checked {lint.active_child_count} requirements and criteria. Findings are advisory.",
                mode="advisory" if legacy is None else "blocking",
            )
            checks["requirement_lint"]["result_ids"] = existing_lint_ids
            lint_attached = {
                "ruleset_digest": lint.ruleset_digest,
                "evaluated_rule_count": lint.evaluated_rule_count,
                "finding_count": len(lint.findings),
                "actionable_findings": actionable_lint,
                "findings": [
                    {"source_id": finding.anchor.anchor_ref, "rule": finding.rule_code,
                     "message": finding.detail, "remediation": finding.remediation}
                    for finding in lint.findings[:100]
                ],
            }

    quality_enabled = legacy is not None and checks["spec_validation"]["mode"] != "off"
    if legacy is None and not can("spec.quality.read"):
        checks["requirement_lint"] = _check(
            "requirement_lint", "unavailable", "requirement_lint_read_access_required",
            "Read access to quality findings is required.", mode="advisory",
        )
    checklist = checks["curated_checklist"]
    if payload and "checklist" in payload and checklist["state"] != "unavailable":
        try:
            await _record_checklist(spec, payload["checklist"], actor, uow)
        except (ChecklistError, ValueError) as exc:
            raise LiteToolError("VALIDATION_ERROR", getattr(exc, "code", "checklist_items_invalid"),
                                "Check the item IDs and allowed outcomes in validation_report.checklist_items, "
                                "then provide an evidence anchor for every answer and a rationale for each not_applicable.",
                                details=getattr(exc, "details", {})) from exc
        checks["curated_checklist"] = (await readiness())["curated_checklist"]

    conclusion = None
    assessment = payload.get("assessment") if payload else None
    decomposition = payload.get("decomposition") if payload else None
    blocking = [check for key, check in checks.items()
                if key not in {"spec_validation", "decomposition"} and check["mode"] != "advisory"
                and check["state"] != "ready"]
    lint_needed = quality_enabled and lint is not None and not checks["requirement_lint"]["result_ids"]
    can_record_lint = not lint_needed or can("spec.quality.assess")
    if editable and quality_enabled and assessment and not blocking and can_record_lint:
        if lint_needed:
            await _record_lint(spec, lint, arguments["request_id"], actor, uow)
            await uow.prepare_mutation_result()
        basis = await manifest()
        if legacy is not None:
            conclusion = await submit_validation(target, legacy, actor, uow, post_prerequisite_manifest=basis)
        else:
            head_revision = max((row.get("head_revision", 0) for row in spec.validations or ()
                                 if row.get("edition") == spec.edition), default=0)
            data = {
                **assessment,
                "idempotency_key": delivery_digest(["lite-spec-validate", arguments["request_id"]]),
                "expected_validation_edition": spec.edition,
                "expected_spec_version": spec.version,
                "expected_head_revision": head_revision,
                "expected_planning_manifest": basis.model_dump(mode="json"),
            }
            if decomposition is not None:
                data["decomposition"] = decomposition
            conclusion = await submit_validation(target, data, actor, uow)
        spec = await uow.services.specs.get_spec(spec.id)
        checks.update(await readiness())
    elif editable and legacy is not None and decomposition and not blocking and checks["spec_validation"]["state"] == "ready":
        await SubmitSpecEvaluationUseCase().execute(
            SubmitSpecEvaluationCommand(spec.id, decomposition), actor=actor, uow=uow, commit_changes=False,
        )
        await uow.prepare_mutation_result()
        spec = await uow.services.specs.get_spec(spec.id)
        checks.update(await readiness())

    if not can_record_lint:
        checks["requirement_lint"] = _check(
            "requirement_lint", "blocked", "requirement_lint_write_access_required",
            "The findings are available. Concluding requires permission to record them.",
        )
    checklist = checks["curated_checklist"]
    needs_checklist = checklist["state"] == "blocked" and can("spec.checklist.execute")
    needs_assessment = quality_enabled and checks["spec_validation"]["state"] == "blocked" and can("spec.validation.submit")
    needs_decomposition = (
        legacy is not None and checks["decomposition"]["state"] == "blocked"
        and "decomposition_rejected" not in checks["decomposition"]["reason_codes"]
        and can("spec.evaluations.submit")
    )
    try:
        current_manifest = await manifest()
    except SpecPlanningManifestUnavailable:
        if payload is not None:
            raise
        current_manifest = None
        checks["planning_snapshot"] = _check(
            "planning_snapshot", "unavailable", "spec_planning_manifest_unavailable",
            "The current planning revision is unavailable. Report this to the Board administrator before submitting validation.",
        )
    review = None
    needs_review = False
    if legacy is None and can("spec.validation.read"):
        review = await uow.lite_progress.spec_review(board_id=board.id, spec_id=spec.id, edition=spec.edition)
    findings = payload.get("findings") if payload is not None and legacy is None else None
    submitted_assessment = payload.get("qualitative_assessment") if payload and legacy is None else None
    review_updated = findings is not None or submitted_assessment is not None
    if review_updated:
        if not can("spec.validation.submit"):
            raise LiteToolError("POLICY_BLOCKED", "spec_review_access_required",
                                "Reviewing this Spec requires permission to submit validation.")
        prior = review if review and review["spec_revision"] == spec.version else {}
        review = {
            "spec_id": spec.id, "edition": spec.edition, "spec_revision": spec.version,
            "findings": prior.get("findings", []),
            "findings_reviewed": prior.get("findings_reviewed", bool(prior)),
            **{key: prior[key] for key in ("qualitative_assessment", "assessment_plan_basis") if key in prior},
        }
    if findings is not None:
        sources = _source_labels(spec)
        for finding in findings:
            source = finding.get("source_ref")
            if source and (source["type"], source["id"]) not in sources and source != {"type": "spec", "id": spec.id}:
                raise LiteToolError("VALIDATION_ERROR", "spec_review_source_invalid",
                                    "A finding must reference an item in this Spec.")
        review["findings"] = findings
        review["findings_reviewed"] = True
    if submitted_assessment is not None:
        if plan is None:
            raise LiteToolError("POLICY_BLOCKED", "qualitative_assessment_plan_read_access_required",
                                "Read the execution plan before submitting its qualitative assessment.")
        try:
            review["qualitative_assessment"] = SpecQualitativeAssessment.model_validate(submitted_assessment).model_dump()
        except ValueError as exc:
            raise LiteToolError("VALIDATION_ERROR", "qualitative_assessment_invalid",
                                "Provide a score from 0 to 100 and a justification for all six dimensions.") from exc
        review["assessment_plan_basis"] = plan.basis
    qualitative = None
    if legacy is None:
        thresholds = spec_qualitative_thresholds(
            board.settings or {}, planning_threshold=getattr(spec, "validation_threshold", None),
        )
        ratings = review.get("qualitative_assessment") if review else None
        assessment_current = bool(ratings and (not editable or (
            review["spec_revision"] == spec.version and plan is not None and review.get("assessment_plan_basis") == plan.basis
        )))
        outcome = describe_spec_qualitative_review(ratings, thresholds, current=assessment_current)
        failed = outcome["failing_dimensions"]
        if can("spec.validation.read"):
            qualitative = outcome
        if editable:
            reason, message = None, "The qualitative assessment meets all six thresholds."
            if not can("spec.validation.read"):
                reason, message = "qualitative_assessment_read_access_required", "Read access to Spec validation is required."
            elif plan is None:
                reason, message = "qualitative_assessment_plan_read_access_required", "Read access to the execution plan is required."
            elif not assessment_current:
                reason = "qualitative_assessment_stale" if ratings else "qualitative_assessment_required"
                message = "Assess the six dimensions using the current Spec and execution plan."
            elif failed:
                reason = "qualitative_assessment_failed"
                parts = [f"{row['dimension']} ({row['score']}/100, {row['comparison']} {row['threshold']})"
                         for row in outcome["dimension_results"] if row["outcome"] == "fail"]
                message = ("Correct the failed dimensions and reassess: " + ", ".join(parts)
                           + ". The qualitative review contains the assessment justification and the next step for each dimension.")
            checks["qualitative_assessment"] = _check(
                "qualitative_assessment", "blocked" if reason else "ready", reason, message,
            )
            if failed:
                checks["qualitative_assessment"]["native_result"] = "failed"
            needs_assessment = bool(reason and not reason.endswith("access_required") and can("spec.validation.submit"))
    current_findings = review["findings"] if review and can("spec.validation.read") else []
    blocking_findings = [item for item in review["findings"] if item["severity"] == "blocking"] if review else []
    if legacy is None and editable:
        needs_review = not (review and review["spec_revision"] == spec.version and review.get("findings_reviewed", True))
        if needs_review or blocking_findings:
            checks["spec_review"] = _check(
                "spec_review", "blocked", "spec_review_required" if needs_review else "spec_review_findings_open",
                "Review the planned behavior and tests." if needs_review else "Resolve the blocking findings.",
            )
    if (legacy is None and review and review.get("findings_reviewed", True)
            and can("spec.validation.read") and "spec_review" not in checks):
        checks["spec_review"] = _check(
            "spec_review", "ready", None, "The review is recorded for this edition.",
        )
        checks["spec_review"]["native_result"] = "review_recorded"
    unresolved = [check for check in checks.values() if check["mode"] != "advisory" and check["state"] != "ready"]
    reuse_approval = quality_enabled and uow.services.specs.current_spec_assessment_is_approved(spec, board)
    still_editable = not spec.archived and spec.status.value in SPEC_VALIDATION_SOURCE_STATES
    can_conclude = (
        still_editable and (not quality_enabled or reuse_approval) and not unresolved
        and decide_authorization(actor, transition_permission_requirement("spec", target.status, "validated")).allowed
    )
    if payload and can_conclude:
        target = await apply_move(
            target, {"status": "validated"}, actor, uow,
            reuse_current_spec_assessment=reuse_approval, planning_review_completed=legacy is None,
        )
        spec = target.entity
        current_manifest = await manifest()
        can_conclude = False
    if review_updated:
        review["spec_revision"] = spec.version
        await uow.lite_progress.record_spec_review(actor=actor, board_id=board.id, details=review)
        await uow.prepare_mutation_result()
        current_manifest = await manifest()
    if knowledge_updates is not None:
        await uow.lite_progress.record_spec_review(
            actor=actor, board_id=board.id, operation=KNOWLEDGE_REVIEW_OPERATION,
            details={"spec_id": spec.id, "edition": spec.edition, "resolutions": list(knowledge_updates.values())},
        )
        await uow.prepare_mutation_result()
        current_manifest = await manifest()
    inputs = {
        *({"knowledge_review"} if knowledge_pending and can("spec.validation.submit") else ()),
        *({"spec_review"} if needs_review and can("spec.validation.submit") else ()),
        *({("spec_validation" if legacy is not None else "qualitative_assessment")} if needs_assessment else ()),
        *({"decomposition"} if needs_decomposition else ()),
        *({"curated_checklist"} if needs_checklist else ()),
    }
    only_inputs = bool(unresolved) and all(check["key"] in inputs for check in unresolved)
    status = "ready" if not unresolved else "needs_input" if only_inputs else "blocked"
    if can_conclude:
        next_action = "conclude_validation"
    elif status == "ready":
        next_action = "read_start_readiness"
    elif checks["execution_plan"]["state"] == "blocked":
        next_action = "repair_execution_plan"
    elif "checklist_validation_binding_snapshot_missing" in checklist["reason_codes"]:
        next_action = "configure_board_checklist"
    elif status == "needs_input":
        next_action = "provide_validation_evidence"
    else:
        next_action = "inspect_validation_checks"
    can_read_matrix = all(can(flag) for flag in CODE_TRACEABILITY_KG_READ_PERMISSIONS)
    work = validation_work(spec, [item for item in unresolved if item["key"] != "knowledge_review"], gaps,
                           inputs=inputs, coverage_gaps=coverage_gaps,
                           review_findings=blocking_findings if can("spec.validation.read") else (),
                           can_link_code_evidence=can_read_matrix and can(CODE_EVIDENCE_LINK_PERMISSION),
                           can_read_code_evidence_matrix=can_read_matrix)
    for item in knowledge_pending:
        work.append({
            "id": item["id"], "kind": "decision", "check": "knowledge_review",
            "action": "resolve_knowledge_finding", "title": f"{item['decision_title']} / {item['prior']['title']}",
            "instruction": (
                "Compare the current decision and the cited source. Edit the Spec if needed, or submit "
                "validation.knowledge_resolutions with this finding_id, action supersede or coexist, and rationale."
            ),
            "reason_codes": [item["kind"]], "source_ref": {"type": "decision", "id": item["decision_id"]},
            "source_label": item["decision_title"], "tool": "pulse_transition",
            "fields": ["validation.knowledge_resolutions"], "required_profiles": [],
        })
    updated = target if spec is target.entity else replace(target, entity=spec, spec=spec)
    current_revision = await transition_revision(updated, uow)
    manifest_data = current_manifest.model_dump(mode="json") if current_manifest is not None else None
    for item in work:
        suggested_arguments = repair_arguments(spec, item)
        if suggested_arguments is not None:
            item["arguments"] = suggested_arguments
    report = {
        "status": status, "next_action": next_action, "edition": spec.edition, "spec_revision": spec.version,
        "transition_revision": current_revision,
        "planning_manifest": manifest_data,
        "checks": list(checks.values()),
        "remaining_work": sorted(work, key=lambda item: item["kind"] != "repair")[:100],
        "remaining_work_count": len(work),
        "assessment_required": needs_assessment, "decomposition_required": needs_decomposition,
        "review_required": needs_review, "review_findings": current_findings,
        "knowledge_review": knowledge,
        "checklist_items": [
            {
                "item_id": item.item_id, "title": item.title_pt, "description": item.description_pt, "allow_na": item.allow_na,
                "allowed_outcomes": [outcome.value for outcome in ChecklistItemOutcome
                                     if item.allow_na or outcome is not ChecklistItemOutcome.NOT_APPLICABLE],
            }
            for item in SPECIFY_CHECKLIST_TEMPLATE_V1.items
        ] if needs_checklist else [],
    }
    if lint_attached is not None:
        report["requirement_lint"] = lint_attached
    if qualitative is not None:
        report["qualitative_review"] = qualitative
    if plan is not None:
        report["review_scope"] = plan.review_scope
    if legacy is None and updated.status in SPEC_VALIDATION_SOURCE_STATES and manifest_data is not None and can("spec.validation.submit"):
        report["submission"] = {"tool": "pulse_transition", "arguments": {
            "board_id": board.id, "entity_ref": {"type": "spec", "id": spec.id}, "action": "validate",
            "expected_revision": current_revision, "validation": {"expected_planning_manifest": manifest_data},
        }}
    state = updated.status
    response = {"state": state, "revision": current_revision, "gates": [], "validation_report": report}
    if conclusion is not None:
        response["spec_validation"] = conclusion
    return response


_REPORT_READS = {
    **_COVERAGE_READ_PERMISSIONS,
    "spec_validation": ("spec.validation.read",),
    "spec_review": ("spec.validation.read",),
    "qualitative_assessment": ("spec.validation.read",),
    "knowledge_review": ("spec.validation.read", "kg.power.natural"),
    "decomposition": ("spec.evaluations.read",),
    "requirement_lint": ("spec.quality.read",),
    "curated_checklist": ("spec.checklist.read",),
    "execution_plan": (*_PLAN_READ_PERMISSIONS, "card.entity.read"),
    "architecture": ("spec.architecture.read",),
}


async def require_validation_replay_access(target, replay, actor, uow):
    """Reauthorize the data included in the original unified validation receipt."""
    report = replay["validation_report"]
    board_id = target.board.id
    operations = {
        operation
        for check in report["checks"]
        if check["mode"] != "off" and not any(code.endswith("read_access_required") for code in check["reason_codes"])
        for operation in _REPORT_READS.get(check["key"], ())
    }
    if report.get("review_findings") or (report.get("qualitative_review") or {}).get("dimensions"):
        operations.add("spec.validation.read")
    knowledge = (report.get("knowledge_review") or {}).get("findings", ())
    if knowledge:
        operations.update(("spec.validation.read", "kg.power.natural"))
        for source_id in {item["prior"]["spec_id"] for item in knowledge}:
            source = await uow.services.specs.get_spec(source_id)
            if not can_read_knowledge_source(actor, source, board_id):
                raise PermissionDeniedError("spec_knowledge_source_read")
    if "card.entity.read" in operations:
        states = await uow.lite_progress.active_card_states(board_id=board_id, spec_id=target.entity.id)
        await require_all(actor, *(
            PermissionRequirement("card.entity.read", entity="card", state=state.value) for state in states
        ), uow=uow, board_id=board_id)
    await require_all(actor, *(
        PermissionRequirement(flag, entity="spec", state=target.status) if flag.startswith("spec.")
        else PermissionRequirement(flag)
        for flag in sorted(operations)
    ), uow=uow, board_id=board_id)
