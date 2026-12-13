"""One actionable instruction per pulse_next response."""

_TRANSITION_INSTRUCTIONS = {
    "evaluate": "Check scope, applicable guidelines and open questions first. Then evaluate and refresh pulse_next.",
    "record_ambiguity": "Review the artifact and its Q&A. Submit the current evaluation, then call pulse_next again.",
    "complete": "Submit completion and use pulse_next to confirm it.",
    "start": "Check prerequisites and applicable guidelines. Start this work and use pulse_next to confirm In Progress before editing code.",
    "resume": "Resume this Task, verify the saved workspace and confirm In Progress before editing code.",
    "reopen": "Reopen this Task for rework and confirm In Progress before editing code.",
    "review_task": "Review the current evidence against the Board policy, submit task_validation and confirm the result with pulse_next.",
    "validate": "Submit the execution report for review, then call pulse_next on the Task.",
}


def _step(instruction, *, state="actionable", tool=None, arguments=None, fields=()):
    step = {"state": state, "instruction": instruction}
    if tool:
        supplied = arguments or {}
        missing = list(dict.fromkeys(field for field in fields if field not in supplied))
        step.update(tool=tool, arguments=supplied, required_fields=missing)
    return step


def _read_next(board_id, ref, instruction):
    return _step(instruction, tool="pulse_next", arguments={
        "board_id": board_id, "target_type": ref["type"], "target_id": ref["id"],
    })


def _transition(board_id, guide, action, fields=(), instruction=None):
    return _step(instruction or _TRANSITION_INSTRUCTIONS[action], tool="pulse_transition", arguments={
        "board_id": board_id, "entity_ref": guide["target"], "action": action,
        "expected_revision": guide["transition_revision"],
    }, fields=("request_id", *fields))


def _spec_plan(report):
    remaining = report["remaining_work"]
    submission = report.get("submission")
    action = report["next_action"]
    if action in {"provide_validation_evidence", "conclude_validation"} and submission:
        fields = tuple(dict.fromkeys(field for item in remaining if item.get("tool") == "pulse_transition"
                                     for field in item["fields"]))
        return _step(
            "Check real Spec and Task prerequisites before validation. Use pulse_relation_save with precedes only when needed. "
            "Submit the current Spec once using the validation report. Include only requested evidence supported by your review. "
            "Refresh pulse_next and check the outcome.",
            tool=submission["tool"], arguments=submission["arguments"], fields=("request_id", *fields),
        )
    if not remaining:
        if report["status"] == "blocked":
            check = next((item for item in report["checks"] if item["state"] == "blocked"), None)
            return _step(
                check["message"] if check and check.get("message") else
                "Read the blocking entries in validation_report.checks before submitting validation.",
                state="blocked",
            )
        return None
    item = next((row for row in remaining if row.get("tool") != "pulse_transition"), remaining[0])
    arguments = item.get("arguments")
    if item.get("tool") and item["tool"] != "pulse_transition" and arguments:
        fields = item["fields"]
        if item["action"] == "configure_requirement_verification":
            fields = [field for field in fields if field != "patch.verification.inheritance"]
        if item["action"] == "define_execution_scope":
            fields = ["patch"]
        if item["tool"] not in {"pulse_read", "pulse_list", "pulse_next"}:
            fields = ["request_id", *fields]
        return _step(item["instruction"], tool=item["tool"], arguments=arguments, fields=fields)
    return _step(item["instruction"], state="blocked")


def _pending_step(board_id, guide, items):
    item = next((item for item in items if item["blocking"]), None)
    ref = guide["target"]
    if item and ref["type"] == "spec" and item["next_action"] == "read_spec_dependencies":
        return _step(
            "Read result.edges to find the prerequisite Specs. Check pulse_next for each unfinished predecessor "
            "before starting the dependent Spec.", state="blocked",
            tool="pulse_read", arguments={"board_id": board_id, "target_type": "lineage",
                                         "profile": "dependencies", "target_id": f"spec:{ref['id']}"},
        )
    if item and item["next_action"] == "read_pending_questions":
        return _step(
            "Read the unanswered questions. Use existing answers or ask the responsible person before advancing.",
            tool="pulse_read", arguments={
                "board_id": board_id, "target_type": ref["type"], "target_id": ref["id"], "profile": "questions",
            },
        )
    if item and item["next_action"] == "read_spec_progress" and guide.get("spec_id"):
        return _read_next(board_id, {"type": "spec", "id": guide["spec_id"]}, item["reason"])
    if item and item["next_action"] == "link_task_to_requirement" and ref["type"] in {"task", "bug", "card"}:
        return _step(item["reason"], tool="pulse_read", arguments={
            "board_id": board_id, "target_type": "card", "target_id": ref["id"], "profile": "detail",
        })
    if item and item["next_action"] == "define_refinement_scope":
        return _step(item["reason"], tool="pulse_discovery_save", arguments={
            "board_id": board_id, "kind": "refinement", "entity_id": ref["id"],
            "expected_revision": guide["transition_revision"],
        }, fields=("request_id", "patch.in_scope"))
    if item:
        return _step(item["reason"], state="blocked")
    return _step("There is no action available for this scope. Check the current lifecycle and access before proceeding.",
                 state="no_action")


def card_next_step(board_id, guide, pending, *, selected_action=None):
    actions = guide.get("next_actions", ())
    work = guide.get("work", {})
    reporting = work.get("reporting")
    status = guide["lifecycle"]
    if selected_action is None:
        if "transition:done" in actions:
            selected_action = "complete"
        elif "transition:review_task" in actions:
            selected_action = "review"
        elif "transition:validation" in actions:
            selected_action = "validate"
        elif "transition:in_progress" in actions:
            selected_action = {"not_started": "start", "on_hold": "resume", "rejected": "reopen",
                               "validation": "reopen"}.get(status)
        elif status == "in_progress":
            selected_action = "continue"
    if selected_action and work and not work["context_accessible"]:
        return _step("This connection cannot read the Task context. Ask a board administrator to check access.", state="blocked")
    if selected_action in {"start", "resume", "reopen"}:
        instruction = _TRANSITION_INSTRUCTIONS[selected_action]
        if work.get("verification_setup", {}).get("scenarios_to_check"):
            instruction += " Use work.verification_setup to plan the automated tests and runner before reporting proof."
        return _transition(board_id, guide, selected_action, instruction=instruction)
    if selected_action == "review":
        return _transition(board_id, guide, "review_task", ("task_validation",))
    if reporting:
        final = reporting.get("finalization")
        if selected_action in {"validate", "complete"} and final:
            return _step(
                _TRANSITION_INSTRUCTIONS[selected_action], tool=final["tool"], arguments=final["arguments"],
                fields=("request_id", *(f"report.{field}" for field in final["report_fields"])),
            )
        if selected_action == "continue":
            structural = next((row for row in pending if row["blocking"] and row["kind"] in {
                "task_requirement_link_required", "criterion_ownership_ambiguous", "criterion_unassigned",
                "card_without_criteria", "card_without_scenarios", "scenario_link_missing",
            }), None)
            if structural is not None:
                return _pending_step(board_id, guide, [structural])
            blockers = {row["kind"]: row for row in reversed(pending) if row["blocking"]}
            if blocked := blockers.get("criterion_blocked"):
                return _step(
                    f'{blocked["reason"]} Review {blocked["source_ref"]["id"]} and resolve the blocker before reporting a new result.',
                    state="blocked",
                )
            if criterion := blockers.get("criterion_pending"):
                return _step(
                    f'Implement criterion {criterion["source_ref"]["id"]}. Report its actual status and save a checkpoint after a meaningful change.',
                    tool=reporting["tool"], arguments=reporting["arguments"],
                    fields=("request_id", "criterion_results", "summary", "checkpoint"),
                )
            if "card_checkpoint_required" in blockers:
                return _step("Save the current checkpoint before running verification, including changed files and recovery details.",
                             tool=reporting["tool"], arguments=reporting["arguments"],
                             fields=("request_id", "summary", "checkpoint"))
            fallback = None
            for kind in ("scenario_failed", "scenario_stale", "scenario_not_run", "scenario_evidence_required", "scenario_blocked"):
                for item in pending:
                    if not item["blocking"] or item["kind"] != kind:
                        continue
                    step = _scenario_step(work, reporting, item)
                    if step["state"] == "actionable":
                        return step
                    fallback = fallback or step
            if fallback:
                return fallback
            return _step(
                "Continue the current Task. After a meaningful change, save a checkpoint and report any changed criteria.",
                tool=reporting["tool"], arguments=reporting["arguments"],
                fields=("request_id", "summary", "checkpoint"),
            )
    return _pending_step(board_id, guide, pending)


def _scenario_step(work, reporting, item):
    scenario_id = item["source_ref"]["id"]
    scenario = next((row for row in work.get("scenarios", ()) if row["id"] == scenario_id), {})
    method = scenario.get("verification_method")
    status = item["kind"]
    instruction = f"Run scenario {scenario_id} on the current saved work and report the actual result."
    if status == "scenario_failed":
        instruction = f"Inspect the failure for scenario {scenario_id}. Fix the cause, save any changes and run it again."
    if method == "automated_test":
        if runners := scenario.get("external_runners"):
            runner = runners[0]
            if selector := runner.get("test_selector"):
                instruction += f" If the test is missing, implement and commit {selector}."
            if len(runners) > 1:
                instruction += " Select the runner whose source_ref matches the product repository."
            return {
                **_step(instruction + " Use verification.inline_replay from example_fields.scenario_results. Replace revision with the full lowercase "
                        "Git commit from git rev-parse HEAD in the product repository. Set status to the outcome you observed.",
                        tool=reporting["tool"], arguments=reporting["arguments"], fields=("request_id", "scenario_results")),
                "example_fields": {"scenario_results": [{
                    "scenario_id": scenario_id,
                    "validated_revision": reporting["arguments"]["expected_spec_revision"],
                    "status": "passed",
                    "verification": {"inline_replay": {
                        "runner_ref": runner["runner_ref"],
                        "revision": "<full lowercase Git commit from git rev-parse HEAD>",
                    }},
                }]},
            }
        else:
            instruction = (
                f"Scenario {scenario_id} requires automated proof. No external runner is visible for this scenario. "
                "For repository tests request authorization once with pulse_project_save runner_request. Recheck work.verification_setup "
                "after enrollment. Use pulse_report_progress with the returned runner_ref and full Git commit. "
                "Use verification.manifest_ref only for a registered replay applicable to this scenario."
            )
            if status == "scenario_blocked":
                args = reporting["arguments"]
                if {"board_id", "card_id", "expected_revision"} <= args.keys():
                    return _step(
                        instruction + " If already requested, check the Task discussion and continue independent work.",
                        state="blocked", tool="pulse_project_save",
                        arguments={"board_id": args["board_id"], "runner_request": {
                            "card_id": args["card_id"], "expected_card_revision": args["expected_revision"],
                            "scenario_id": scenario_id,
                        }},
                        fields=("request_id", "runner_request.source_ref"),
                    )
                return _step(instruction + " Once proof is available, refresh pulse_next and submit the result.", state="blocked")
            instruction += " If proof cannot be run, record blocked once with the prerequisite in notes."
    elif method in {"inspection", "demonstration", "static_analysis"}:
        instruction += (
            f' Submit verification.report with method="{method}", the actual observed_at '
            "with its time zone, and the observation supporting the result."
        )
    elif status == "scenario_blocked":
        return _step(f"{item['reason']} Resolve the blocker for {scenario_id} before reporting a new result.", state="blocked")
    return _step(instruction, tool=reporting["tool"], arguments=reporting["arguments"],
                 fields=("request_id", "scenario_results"))


def _ambiguity_step(kind, command):
    assessment = {
        "score": 1,
        "summary": "One localized choice remains about how the user receives feedback.",
        "findings": [{
            "finding_key": "feedback-location",
            "category_code": "interaction_ux_flow",
            "severity": "low",
            "confidence": 0.9,
            "deterministic": False,
            "title": "Feedback location is unspecified",
            "detail": "The result could be shown beside the action or in the page header.",
            "anchor": {"anchor_type": "whole_artifact"},
            "remediation": "Specify where the result appears.",
        }],
    }
    if kind == "ideation":
        assessment["scope"] = {
            "domains": 1, "domains_justification": "One existing interface owns the feedback.",
            "dependencies": 1, "dependencies_justification": "The change uses the local interface only.",
        }
        shape = "Include ambiguity_assessment.scope with Domains, Dependencies and their justifications."
    else:
        shape = "Omit ambiguity_assessment.scope in a Refinement."
    return {
        **_step(
            f"Review the current {kind} and its Q&A. {shape} Include at least one finding with "
            "an anchor if the score is positive. Replace the example with your assessment and refresh pulse_next after submitting.",
            tool=command["tool"], arguments=command["arguments"], fields=command["required_fields"],
        ),
        "example_fields": {"ambiguity_assessment": assessment},
    }


def primary_next_step(board_id, guide, pending):
    ref = guide["target"]
    kind, status = ref["type"], guide["lifecycle"]
    actions = guide["next_actions"]
    if guide.get("completion", {}).get("state") == "confirmed":
        if kind in {"ideation", "refinement"}:
            child = "Refinement" if kind == "ideation" else "Spec"
            return _step(f"Done is confirmed. Check for an existing linked {child} before deriving more work.",
                         state="confirmed", tool="pulse_read", arguments={
                             "board_id": board_id, "target_type": kind, "target_id": ref["id"], "profile": "full",
                         })
        if kind in {"task", "bug", "card"} and guide.get("spec_id"):
            return _read_next(board_id, {"type": "spec", "id": guide["spec_id"]},
                              "Task completion is confirmed. Check the Spec for the next executable work.")
        return _step("The current scope is Done and completion is confirmed.", state="confirmed")
    if kind == "board":
        if pending:
            return _read_next(board_id, pending[0]["source_ref"], pending[0]["reason"])
        return _step("The Board progress summary has no pending Specs. List Stories, Ideations and Refinements to check discovery work.",
                     state="no_action")
    if status == "cancelled":
        return _step("This scope is cancelled.", state="no_action")
    if kind in {"task", "bug", "card"}:
        return card_next_step(board_id, guide, pending)
    if kind == "story":
        if status == "draft" and "transition:triage" in actions:
            return _transition(board_id, guide, "evaluate", instruction="Move the Story to Triage and confirm its scope.")
        if status in {"draft", "triage"} and "transition:ready" in actions:
            return _transition(board_id, guide, "complete", instruction="Mark the Story Ready so it can be linked to an Ideation.")
        if status == "ready":
            return _step("List Ideations and select a matching Draft. If none fits, create one with pulse_discovery_save. Link it using feeds_ideation.",
                         tool="pulse_relation_save", arguments={
                             "board_id": board_id, "source": ref, "relation_type": "feeds_ideation", "operation": "add",
                             "expected_revision": guide["transition_revision"],
                         }, fields=("request_id", "target"))
        if status == "converted":
            return _step("The Story is linked to an Ideation. Read the Story to find the existing link.", tool="pulse_read",
                         arguments={"board_id": board_id, "target_type": "story", "target_id": ref["id"], "profile": "full"})
    if question := next((item for item in pending if item["next_action"] == "read_pending_questions"), None):
        return _pending_step(board_id, guide, [question])
    if command := guide.get("next_transition"):
        if command["arguments"]["action"] == "record_ambiguity":
            return _ambiguity_step(kind, command)
        return _step(_TRANSITION_INSTRUCTIONS[command["arguments"]["action"]], tool=command["tool"],
                     arguments=command["arguments"], fields=command["required_fields"])
    if work := guide.get("next_work"):
        return _read_next(board_id, work["target"], "Open the selected Task with pulse_next and follow its next_step.")
    if command := guide.get("start_execution"):
        instruction = _TRANSITION_INSTRUCTIONS["start"]
        if guide.get("verification_setup", {}).get("scenarios_to_check"):
            instruction += " Use verification_setup to plan who will write the automated tests and prepare the project runner."
        return _step(instruction, tool=command["tool"], arguments=command["arguments"], fields=("request_id",))
    if kind == "spec" and "transition:done" in actions:
        return _transition(board_id, guide, "complete")
    if (report := guide.get("validation_report")) and (step := _spec_plan(report)):
        return step
    return _pending_step(board_id, guide, guide.get("work_blockers") or pending)
