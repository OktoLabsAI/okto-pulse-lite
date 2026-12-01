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

## Check and submit validation

Read `pulse_next` for the Draft Spec. Its `validation_report.remaining_work`
lists the same pending items as **Check pending work** in the dashboard.
You can also refresh this report with `pulse_transition`, `action=validate`,
the Board and Spec IDs, and no `validation` payload. A preview takes no revision
or request ID.

- For each `repair`, follow its instruction for the referenced item. Use
  the listed tool and fields. When a verification profile lacks a path, link
  a criterion of that profile to the requirement and link the scenario that
  exercises that criterion. Keep valid links and record execution results
  only after running the tests.
- For `configuration` or `access`, relay the specific item to the Board
  administrator while continuing independent repairs. A missing checklist
  binding is a Board setting. Requirement Lint runs automatically and its
  findings are advisory.
- When the report says `needs_input`, send the requested `evidence` fields
  together through `pulse_transition` with `action=validate`.
  Use the report's `transition_revision` as `expected_revision`, send its
  `planning_manifest` as `validation.expected_planning_manifest`, and use a new
  `request_id`. Give evidence-based scores and reasons, including any negative
  conclusions. When a check failed, address the reason named in the report.

Coverage percentages describe authored links. The active Board policy,
applicability and validation results determine which items prevent conclusion.
Use the Spec version returned by a successful edit as the revision for the next
Spec or child edit. On a conflict, review what changed before retrying.

If the report requests `conclude_validation`, send the planning manifest with
the same action to mark the Spec Validated. Before starting work, follow
`pulse_next` and check that its next actions allow start.
Historical decomposition evaluations remain readable with `pulse_read` and
`profile: "evaluations"`.

Read planning context with `pulse_read`, `target_type: "spec"` and
`profile: "context"`. The default is `context.profile: "summary"`. Use
`"detail"` or `"full"` for requirements, native references and gate readiness.
