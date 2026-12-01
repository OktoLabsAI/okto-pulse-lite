# Specification

Keep requirements, acceptance criteria, scenarios and decisions structured.
Preserve IDs on edits. Add new work in its own entry and relate it to the
existing context. Use `pulse_spec_save` to create a Draft Spec or edit it
using its current revision. Supply the native snapshot when replacing a
scenario or mockup collection.

Read the native Spec detail with `pulse_read`, `target_type: "spec"` and
`profile: "detail"`. The response includes structure, derived Cards and
the effective code-evidence coverage policy.

Use `pulse_list` with `projection: "native"` and `filter.parent_id` for
typed requirements and test scenarios. The scenario list includes authored
coverage for the entire Spec.

Record Spec clarification questions as structured choice Q&A with a
recommended option and `allow_free_text: true`, as shown in the Discovery
guide. Architecture diagrams and other project resources are optional.

For example, use `pulse_requirement_save` to record an observability
requirement and `pulse_criterion_save` to add an observable outcome. Link a
scenario that exercises it. Use `pulse_next` to find the Task or requirement
ID that needs a link and inspect the current gates. The Spec workflow goes from
Draft to In Progress to Done. Once the Board gates pass, use `pulse_transition`
with `action=start`. Verify Done with `pulse_next` before reporting the Spec finished.

Before requesting Spec Validation, resolve the execution-plan gaps returned by
`pulse_next`. Each required scenario must have a same-Spec Test Card whose
`test_scenario_ids` includes the scenario. An implementation Task follows its
requirement and criterion links to discover its relevant tests. Link each
acceptance criterion to its requirement and its implementing Task through
`pulse_criterion_save`. Scenario results are recorded during execution.

Call `pulse_transition` with `action=validate`, the Spec reference and its current
`transition_revision` from `pulse_next` as `expected_revision`. Use a new
`request_id`. The report runs Requirement Lint, checks coverage and the
execution plan, and evaluates the Board's other configured gates together.
The first call can omit `validation` to inspect checks and requested inputs.

Provide the report's `planning_manifest` as `validation.expected_planning_manifest`
when submitting evidence with the same action. Fill `validation.assessment`
with the five scores, their justifications and a recommendation when requested.
Include `validation.decomposition` and the checklist item results in
`validation.checklist` when the report requires them. Cite actual evidence.
The operation records its lint result when it concludes the technical assessment.
Read `validation_report.next_action` after each call. `repair_execution_plan`
points to the referenced items in `validation_report.pending`. A Board administrator
selects the checklist policy when the Board has no binding.

A `ready` validation report means the validation checks are satisfied. When the
report requests `conclude_validation`, call the same action with only
`validation.expected_planning_manifest` to mark the Spec as Validated.
Refresh `pulse_next` before starting execution and follow its next action.
Historical decomposition evaluations remain readable with `pulse_read` and
`profile: "evaluations"`.

Read planning context with `pulse_read`, `target_type: "spec"` and
`profile: "context"`. The default is `context.profile: "summary"`. Use
`"detail"` or `"full"` for requirements, native references and gate readiness.
