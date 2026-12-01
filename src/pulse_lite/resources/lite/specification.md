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

When Spec Validation is enabled, submit the technical assessment from Draft
with `pulse_transition` using `action: "validate"` and `spec_validation`. Get
the planning manifest and submission fence from `pulse_next` with
`target_type: "spec"` and `validation_cycle: {"include_planning": true}`.
Pass `planning_manifest` as `expected_planning_manifest` and the fence's
`expected_subject_version` as `expected_spec_version`. Copy the edition
and head revision from the fence. Use `transition_revision` for the
outer `expected_revision`. To inspect older
attempts, set `include_previous: true` inside `validation_cycle` and page
with its `offset` and `limit`. If Requirement Lint is pending,
use `GET /api/v1/specs/{spec_id}/requirement-lint/preflight` and
`POST /api/v1/specs/{spec_id}/requirement-lint` first. A successful assessment
records validation for the current edition. Refresh `pulse_next` and use its
transition revision for `start`.

Submit assessments you can justify from the current Spec when your credential
has the corresponding permission. If both technical validation and decomposition
are pending, the validation submission supports an accompanying `decomposition`.
Ask for a human decision when a policy change, exception or actual product
decision is required. If the Board has no checklist binding, the Board
administrator must choose the policy in Board settings.

To read decomposition evaluations, use `pulse_read` with `target_type: "spec"`
and `profile: "evaluations"`. Use `evaluation_id` for one record, or use
`view`, `offset` and `limit` for history. Pass that read's `revision` as
`expected_revision` to `pulse_transition` with `submit_evaluation` and an
`evaluation` payload, or with `delete_evaluation` and your own `evaluation_id`.
Both actions require a `request_id`. The Spec stays in its current state.

Read planning context with `pulse_read`, `target_type: "spec"` and
`profile: "context"`. The default is `context.profile: "summary"`. Use
`"detail"` or `"full"` for requirements, native references and gate readiness.
