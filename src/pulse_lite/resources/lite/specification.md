# Specification

Keep requirements, acceptance criteria, scenarios and decisions structured.
Preserve IDs on edits. Add new work in its own entry and relate it to the
existing context. Use `pulse_spec_save` to create a Draft Spec or edit it
using its current revision. Supply the native snapshot when replacing a
scenario or mockup collection.

Read the native Spec detail with `pulse_read`, `target_type: "spec"` and
`profile: "detail"`. The response includes structure, derived Cards and
the effective code-evidence coverage policy.

List the Spec's functional requirements and their saved Task IDs with
`pulse_list` using `entity_type: "requirement"`, `projection: "full"` and
`filter: {"parent_id":"<spec_id>","kind":"functional"}`. Each item's
`detail.linked_task_ids` holds the saved backlinks. Use `kind: "technical"`
for technical requirements. For test scenarios and their Spec-wide coverage use
`entity_type: "scenario"`, `projection: "native"` and `filter.parent_id`.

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

Read `validation_report.knowledge_review` before submitting. For each open
finding, compare the current decision with the prior decision and its source.
Edit the current Spec with `pulse_decision_save` if the decision needs a
correction. Refresh the report after editing. Otherwise submit the resolution
in the same `pulse_transition` call with `action: "validate"`:

```json
{
  "knowledge_resolutions": [
    {"finding_id": "<id-from-knowledge-review>", "action": "supersede", "rationale": "Explain which prior decision this replaces and why."}
  ]
}
```

Put this array inside `validation`, next to `expected_planning_manifest`
and any other review inputs. Copy `expected_revision` from the report and
supply a fresh `request_id`. Use `coexist` with the distinct contexts when
both decisions apply. A possible supersession is a candidate for judgment.
Validated resolutions are projected into the graph by Pulse. An unavailable
graph is reported as such. Continue using `pulse_next` to check the outcome.

- For `link_task_to_requirement`, link the Task to the requirement once.
  The [Progress guide](pulse-lite://guides/progress) shows the complete
  `pulse_relation_save` call and where to read its revisions.
- For `link_business_rule_to_requirement`, `source_ref.id` is the functional
  requirement ID. Find the rule that governs it with `pulse_list`,
  `entity_type: "requirement"`, `projection: "full"` and
  `filter: {"parent_id":"<spec_id>","kind":"business_rule"}`. Edit the rule with
  `pulse_requirement_save`, `kind: "business_rule"` and the rule's ID as
  `requirement_id`. Add the functional requirement ID to
  `patch.linked_requirements` and keep the rule's existing IDs. Use the Spec's
  current `spec_revision` from `pulse_next` as `expected_revision` and a new
  `request_id`. A Task can already implement the requirement while the
  Board still reports this coverage gap.
- When a requirement has one responsible Task, its criteria inherit that Task
  and the Task sees their Spec scenarios. If the report asks for
  `link_criterion_to_task`, use `pulse_criterion_save` with
  `patch.linked_task_ids` to assign the Task that owns the criterion.
  Declare a split or override when several Tasks implement different parts.
- Compare the promised behavior with the planned work and expected test results.
  Submit `validation.qualitative_assessment` in the same call. Include
  `confidence`, `clarity`, `assertiveness`, `decidability`, `completeness`
  and `ambiguity`. Each dimension takes an integer `score` from 0 to 100 and
  a `justification` grounded in the Spec or plan. Assess whether the Tasks
  and scenarios cover the promised behavior for Completeness. Use lower
  scores for lower ambiguity. Read the thresholds and failed dimensions
  in `validation_report.qualitative_review`. Correct the underlying problem
  and reassess when a dimension fails or the assessed plan changes.
  Submit `validation.findings` through `pulse_transition` with `action=validate`.
  Give each finding a problem, a concrete correction, severity and a source
  reference when available. Use an empty list after a review that finds no gaps.
  Recheck the actual work after resolving a blocking finding.
- Any mandatory checklist items appear in the same report. The Board controls
  whether the checklist blocks. Requirement Lint runs automatically and its
  findings are advisory.
- When submitting, use `transition_revision` as `expected_revision`, the
  current `planning_manifest` as `validation.expected_planning_manifest`, and a
  new `request_id`. After the Spec starts, call `pulse_next` on it for `next_work`.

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
