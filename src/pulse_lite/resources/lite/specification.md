# Specification

Keep requirements, acceptance criteria, scenarios and decisions structured.
Preserve IDs on edits. Add new work in its own entry and relate it to the
existing context. Use `pulse_spec_save` to create a Draft Spec or edit it
using its current revision. Supply the native snapshot when replacing a
scenario or mockup collection. For a derived Spec, confirm its source
Refinement is Done and pass its ID in `patch.refinement_id`. If the user has
chosen a direct Ideation-to-Spec flow, the Ideation must be Done and its
complexity must permit direct derivation.

Create the Tasks during Spec planning, while the Spec is Draft. Link them to
requirements and record real prerequisites so the unified validation can
check the execution plan. Start code work only after Spec validation succeeds,
the Spec is In Progress, and the selected Task is also In Progress.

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
guide. Use `pulse_resource_save` with `scope_ref.type: "spec"` to add an
optional HTML mockup, Mermaid architecture diagram or Markdown Knowledge Base
entry. See the [Project resources guide](pulse-lite://guides/project-resources)
for each format.

## Build one delivery path in Draft

Read the current context and applicable guidelines before defining scope.
Derive the Spec from the completed source. Check for an existing linked
Spec first. Include real implementation and test work in the plan.

```json pulse_spec_save
{"board_id":"board","request_id":"spec-create","patch":{"title":"Save feedback","refinement_id":"refinement-id"}}
```

Use the returned IDs below. Recheck `pulse_next` on the Spec after each write.
Replace every sample `expected_revision` with its latest `spec_revision`.

```json pulse_requirement_save
{"board_id":"board","spec_id":"spec","kind":"functional","request_id":"fr-create","expected_revision":1,"patch":{"text":"Show confirmation after a successful save."}}
```

```json pulse_criterion_save
{"board_id":"board","spec_id":"spec","request_id":"ac-create","expected_revision":2,"patch":{"text":"After save succeeds, Saved is visible next to the button.","requirement_links":[{"requirement_type":"functional_requirement","requirement_id":"fr-id"}]}}
```

```json pulse_scenario_save
{"board_id":"board","spec_id":"spec","request_id":"scenario-create","expected_revision":3,"patch":{"title":"Confirm save","given":"An edited record","when":"Saving succeeds","then":"Saved appears next to the button","linked_criteria":["ac-id"],"verification_method":"demonstration"}}
```

```json pulse_card_save
{"board_id":"board","card_type":"task","spec_id":"spec","request_id":"task-create","patch":{"title":"Render save feedback","functional_requirement_ids":["fr-id"]}}
```

Confirm `card.spec_links`, then check `validation_report.remaining_work`.
Use [Execution](pulse-lite://guides/execution) for Task prerequisites.
Verify inherited resources and decide whether a dedicated implementation
plan, architecture, Knowledge entry or mockup would change the outcome.
Use the appropriate requirement kind for rules, technical constraints, API
contracts, integrations and observability. Add decisions with their
rationale, alternatives and verification obligations when applicable.

## Project Structure

Author a tree when it helps agents locate code or find what a Task will
create. Include only paths relevant to this Spec. Use `as_is` for observed
paths, `to_be` for planned paths, and `reference_scaffold` for a reference
whose limits are recorded in `interpretation_limit`. Planned paths describe
intent. Record actual implementation and verification with `pulse_report_progress`.

Read `result.version`, `result.project_structure_revision`, and node IDs
from the Spec's `detail` profile. Use `pulse_spec_save` with a
`project_structure_batch` when adding to or editing a saved tree.

```json pulse_spec_save
{
  "board_id": "<board_id>",
  "spec_id": "<spec_id>",
  "expected_revision": 3,
  "request_id": "spec-structure-add-results",
  "project_structure_batch": {
    "expected_structure_revision": 0,
    "operations": [
      {
        "operation": "create",
        "payload": {
          "id": "psn_results",
          "kind": "file",
          "name": "results.py",
          "classification": "to_be"
        }
      }
    ]
  }
}
```

Use returned `project_structure.nodes` and `project_structure.revision` for the
next edit. Use `entity_id` for an existing node in `update`,
`revoke`, `restore` or a relation operation. Use `link_task` with `task_id`
and `task_role`, or `link_evidence` with an observed node's `evidence_id`.
Associate test scenarios with their Tasks using `pulse_relation_save`.
For `reorder`, supply the parent and ordered sibling IDs in `payload`.
Use the published schema for role values. Tree and evidence edits belong
in Draft. Task links may also be edited during execution where allowed. Relation
edits can advance the tree revision while the Spec version stays the same.
After a revision conflict, read both revisions again and reapply only relevant
changes with a new request ID.

## Plan scenario verification

Choose each scenario's verification method in Draft. Use `automated_test` when
a test will execute and assert the expected result. Use `demonstration` for
observed behavior, `inspection` for a direct check and `static_analysis` for a
check of source or other artifacts without running the product.

After defining the scenarios, call `pulse_next` on the Spec and read
`verification_setup.scenarios_to_check`. Plan the test work for the listed
scenarios as part of their Tasks. One project runner can execute the external
repository's tracked tests for the board. The runner is needed to record proof.
Eligible Tasks can start while tests and setup are being prepared. Keep
`automated_test` for outcomes the plan expects a test to assert. Use the
[Progress guide](pulse-lite://guides/progress) for proof submission.
If no authorized runner is visible, identify the affected scenarios early.

## Code Evidence Matrix

Use `pulse_read` with `target_type: "spec"`, `target_id` and
`profile: "code_evidence_matrix"`. Read the row named by each
`remaining_work[].source_ref` in the validation report. The matrix returns
each inherited evidence ID, source, claim, saved links and disposition.
Use `next_cursor` to read more rows.

If the evidence applies, use `pulse_spec_save` with the latest matrix
`revision` as `expected_revision` and this link. Choose the Spec item
whose behavior or constraint the evidence actually explains.

```json pulse_spec_save
{
  "board_id": "<board_id>",
  "spec_id": "<spec_id>",
  "expected_revision": 4,
  "request_id": "spec-evidence-results-handler",
  "code_evidence_link": {
    "evidence_id": "<evidence_id>",
    "entity_type": "functional_requirement",
    "entity_id": "<requirement_id>",
    "relation_type": "constrains",
    "rationale": "The existing results handler establishes the response format this requirement must preserve."
  }
}
```

If the evidence does not apply and the decision is authorized, use the
same `pulse_spec_save` envelope with `code_evidence_disposition` instead
of a link. Provide `evidence_id`, `disposition` (`not_relevant`, `superseded`
or `deferred`) and a concrete `justification`. Recheck the matrix. For a
missing observation follow [Code Evidence](pulse-lite://guides/discovery).

For example, use `pulse_requirement_save` to record an observability
requirement and `pulse_criterion_save` to add an observable outcome. Link a
scenario that exercises it. Use `pulse_next` to find the Task or requirement
ID that needs a link and inspect the current gates. The Spec workflow goes from
Draft to In Progress to Done. Once the Board gates pass, use `pulse_transition`
with `action=start`. Verify Done with `pulse_next` before reporting the Spec finished.

## Define execution precedence

During planning, inspect the Specs and Tasks in scope for prerequisites.
When one item needs a contract, component, data migration or other deliverable
from another item before it can start, save that dependency before submitting
the plan for validation. Use the Spec's requirements and decisions to identify
the deliverable. Keep independent work eligible to run in parallel.

Use a Spec-to-Spec edge when the prerequisite Spec must finish before the
dependent Spec starts. When only a Task depends on a particular deliverable,
use a Task-to-Task edge as described in the
[Execution guide](pulse-lite://guides/execution). When planning work, record
the dependencies supported by the Spec and ask a focused question if deciding
whether an item can start would require a product or architecture decision.

To add a Spec edge, call `pulse_next` on the dependent Spec. Use its
`spec_revision` and `spec_edition` for the write. In `pulse_relation_save`,
put the prerequisite in `source` and the dependent in `target`.

```json pulse_relation_save
{
  "board_id": "<board_id>",
  "source": {"type": "spec", "id": "<prerequisite_spec_id>"},
  "target": {"type": "spec", "id": "<dependent_spec_id>"},
  "relation_type": "precedes",
  "operation": "add",
  "expected_revision": 3,
  "expected_edition": 1,
  "request_id": "spec-prerequisite-1"
}
```

Verify the saved edge with `pulse_read`, `target_type: "lineage"`,
`profile: "dependencies"` and `target_id: "spec:<dependent_spec_id>"`.
Inspect `result.edges` for the prerequisite-to-dependent direction, then use
`pulse_next` on the dependent Spec to confirm which work can start.

To locate blocked Specs across the board, use this diagnostic query.

```json pulse_next
{"board_id":"board","target_type":"board","target_id":"board","board_blockers":{"filter_type":"spec_dependency_blocked"}}
```

Read `board_blockers.blockers[].evidence.blocking_specs`. Call `pulse_next`
on the unfinished predecessor. When it completes, recheck the dependent.
If the reference is inaccessible, request access and continue independent work.

## Check and submit validation

Call `pulse_next` with `board_id`, `target_type: "spec"` and `target_id`.
Read `validation_report.remaining_work` for the current pending items. Follow each entry's `instruction`,
`source_ref`, `tool` and `fields` when present. Copy `arguments` when the report
provides them and add the requested fields and a new `request_id`. For Spec
planning, use `next_step` to identify the first actionable instruction and
`validation_report` for its supporting details. Inspect `next_actions`
to see if start is offered. Copy `start_execution.arguments` and add a new
`request_id` to start. A validated Spec stays in the planning phase until
execution starts. To refresh just the report, call
`pulse_transition` with `board_id`, `entity_ref: {"type":"spec","id":"<spec_id>"}`
and `action: "validate"`. Omit `validation`, `expected_revision` and `request_id`
for this read-only preview.

Read `validation_report.knowledge_review` before submitting. For each open
finding, compare the current decision with the prior decision and its source.
Edit the current Spec with `pulse_decision_save` if the decision needs a
correction. Refresh the report after editing. Otherwise submit the resolution
in the same `pulse_transition` call with `action: "validate"`:

```json knowledge_resolutions
{
  "knowledge_resolutions": [
    {"finding_id": "<id-from-knowledge-review>", "action": "supersede", "rationale": "Explain which prior decision this replaces and why."}
  ]
}
```

Put this array inside `validation`, next to `expected_planning_manifest`
and any other review inputs. Use `coexist` with the distinct contexts when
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
  and the Task sees their Spec scenarios. First configure any pending
  requirement verification profiles, then refresh the report. If it still asks for
  `link_criterion_to_task`, use `pulse_criterion_save` with
  `patch.linked_task_ids: ["<task_id>"]` to assign the Task that implements the
  full observable outcome. `resolve_criterion_task_ownership` means the current
  links resolve to multiple possible owners or to an unavailable Task. Choose
  one active Task from the Spec. If the Tasks produce independent outcomes,
  give each outcome its own criterion and preserve its requirement and scenario links.
- A requirement can keep several Task links. If its report says
  `sync_requirement_contributions`, compare the requirement's saved
  `linked_task_ids` with its `implementation_plan.contributions[].card_id`.
  Edit the plan with `pulse_requirement_save` using the report's
  `arguments` and your `patch.implementation_plan`. Include one contribution
  per linked Task. Use `scope: "selected_criteria"`, the criterion IDs that
  Task owns, and a summary of the work. Together the contributions must
  cover all criteria of the requirement. If one linked Task owns the whole
  requirement, `patch.implementation_plan: null` derives that ownership
  from the link. Task ownership describes implementation responsibility.
  For example, one contribution element is
  `{"card_id":"<task_id>","scope":"selected_criteria","criterion_ids":["<criterion_id>"],"summary":"Implement the section boundary and its input rules."}`.
- Mandatory checklist items appear in `validation_report.checklist_items`.
  Use the checklist instructions below when that list has entries.
  Requirement Lint runs automatically. Review
  `requirement_lint.actionable_findings` for concrete optional corrections, such
  as empty statements or placeholders. Wording hints are diagnostic and do not
  create pending work.

Coverage percentages describe authored links. The active Board policy,
applicability and validation results determine which items prevent conclusion.
Use the Spec version returned by a successful edit as the revision for the next
Spec or child edit. On a conflict, review what changed before retrying.

Read planning context with `pulse_read`, `target_type: "spec"` and
`profile: "context"`. The default is `context.profile: "summary"`. Use
`"detail"` or `"full"` for requirements, native references and gate readiness.

### Inspect the current Spec and plan

1. Read `pulse_read` for the Spec with `profile: "detail"`. Check that
   `result.edition` and `result.version` match `validation_report.edition` and
   `validation_report.spec_revision`. Inspect scope, requirements, rules,
   decisions, criteria, scenarios and applicable contracts. Read any relevant
   prior clarification via `profile: "questions"`.
2. Use `validation_report.review_scope` to trace obligations to responsible
   Tasks and criteria to verification scenarios. Cross-check against Spec
   detail. When a responsibility is split, unassigned, or requires checking
   sequencing or Task scope, read that Card with `pulse_read`,
   `target_type: "card"`, `profile: "detail"`. `result.spec_links` shows saved
   links. If `review_scope.truncated` is true, use the Spec details and its
   Card IDs to inspect additional items. Use `remaining_work` for plan gaps. Trace verification through the
   Spec's criteria and scenarios, including failure paths and boundaries where
   material. A link confirms a relationship. Read both ends to check what it
   covers. Tests are planned here. Execution evidence is recorded during delivery.
3. Resolve missing context and material decisions that affect the outcome.
   Use structured choice Q&A when a decision needs clarification. If you
   cannot identify the current edition or the report says access is required,
   resolve that first. If material evidence remains inaccessible and a review
   is possible, disclose the specific gap and cap Confidence at 69.

### Score each dimension independently

Pick the score from the evidence, then compare it with
`validation_report.qualitative_review.thresholds`. Each dimension must meet
its own limit. Confidence, Clarity, Assertiveness, Decidability and
Completeness must reach their minimum. Ambiguity must stay at or below its
maximum. The maximum is a pass/fail boundary. Score Ambiguity based on the
competing readings you find, even when the score exceeds the boundary. Use the
current report for the Board's thresholds.

| Field | What to judge | Evidence to look for |
| --- | --- | --- |
| `confidence` | How reliable is this inspection of the current Spec and plan? | Cite which material sections you read and cross-checked, and any information you could not verify. High Confidence can support a rejection when evidence of a defect is conclusive. |
| `clarity` | Can the intended behavior be understood from the Spec? | Check whether scope, actors, terms, states, flows and error behavior are understandable without unwritten context. |
| `assertiveness` | Can a reviewer objectively tell whether the behavior passes? | Check the observable result, conditions, units, limits or tolerances where they matter. "Respond quickly" lacks a pass/fail condition. |
| `decidability` | Can the implementer resolve consequential choices with the information provided? | Look for a selected option or explicit constraints and decision criteria for delegated choices. A Task can choose an implementation when the Spec defines the invariants it must preserve. |
| `completeness` | Does the execution plan cover all behavior the Spec promises? | Trace material requirements, rules and decisions to responsible Tasks and applicable criteria and verification scenarios. Check whether the plan covers negative paths, boundaries and dependencies where relevant. |
| `ambiguity` | Are multiple plausible readings of the same wording or decision possible? | Name each competing reading and the behavior, test, data or contract it would change. A missing detail increases this score when it permits competing readings. |

For the five minimum-score dimensions, use these anchors:

| Score | Select this band when |
| --- | --- |
| 0–19 | Evidence for this dimension is absent or unusable. |
| 20–39 | Most material areas fail the dimension. |
| 40–59 | The evidence is partial and several material gaps prevent reliable execution or review. |
| 60–69 | Broad coverage exists and a blocker or important evidence gap remains. |
| 70–79 | Most areas are adequate and a localized material weakness remains. |
| 80–89 | All material areas satisfy the dimension and localized, non-blocking weaknesses remain. |
| 90–99 | Evidence is strong across all applicable areas. Use the upper end when remaining weaknesses are negligible and the evidence is traceable. |
| 100 | Every applicable area is fully supported and no weakness remains for this dimension. |

Score Ambiguity separately. Use `0` when you found no plausible alternative
reading. Use `1–10` for alternative readings with the same outcome, toward the
upper end when several passages are affected. Use `11–30` for localized
competing readings with minor effects on presentation or other non-material
details. Use `31–40` when one unresolved alternative changes material
behavior, security, data integrity or an external contract. Use `41–60` for
several such alternatives, `61–80` for systemic contradictions or a contradiction
in the central intent, and `81–100` when the core intent or expected behavior
cannot be determined reliably.

In each justification, cite an item ID or exact section, state what you
observed, and explain why its impact supports the score. When one observation
affects several dimensions, explain its distinct effect on each one. For
example, an undefined latency limit prevents an objective pass/fail decision
under Assertiveness. A missing scenario for a defined latency limit leaves a
verification gap under Completeness.

### Answer the Board checklist

If the report asks for checklist evidence, read
`validation_report.checklist_items`. Each row contains `item_id`, the
question in `title` and `description`, and `allowed_outcomes`. Review the
current Spec against every row. Use `pass` for a supported result and `fail`
when the Spec does not satisfy the check. Use `not_applicable` when it is
allowed and explain why in `rationale`.

Add `validation.checklist` to the same `pulse_transition` validation
submission. It is an array containing one answer for each reported
`item_id`, exactly once. For example, one entry for a Spec that records a
decision may look like this:

```json checklist_item
{
  "item_id": "chk_decisions_rationale",
  "outcome": "pass",
  "anchor": "<decision_id> — Rationale and rejected alternatives"
}
```

Use a real Spec item ID or section in every `anchor`. Include `rationale`
as a non-empty string for `not_applicable`. Start with the report's
`submission.arguments` and add the full array next to
`validation.expected_planning_manifest`. An empty `checklist_items` means
there are no checklist answers to submit in the current call. After submitting,
use the returned report or `pulse_next` to check what remains.

### Submit and act on the findings

Use `pulse_transition` with `action: "validate"`. Start from the report's
`submission.arguments` when available. For a manual call, copy the latest
`validation_report.transition_revision` into `expected_revision` and the
entire `validation_report.planning_manifest` into
`validation.expected_planning_manifest`. Use a new `request_id` for each new
submission. Include all six dimensions in `validation.qualitative_assessment`,
each with an integer `score` from 0 to 100 and a `justification` of 10–600
characters. Include the complete list of current `validation.findings`.
If `planning_manifest` is absent or null, follow the report's permissions or
availability guidance and refresh the preview before submitting.

Use `blocking` when a gap prevents reliable implementation or verification.
Use `advisory` for a concrete improvement that can wait. Use `detail` for the
problem and impact, `remediation` for the correction, and `source_ref` with an
existing Spec item ID when available. Use `{"type":"spec","id":"<spec_id>"}`
for a finding about the Spec as a whole. Findings replace the previous list.
Retain unresolved findings, remove them only after checking the correction,
and send `[]` only when the review finds no remaining issues. A score failing
its limit blocks validation independently of the finding's severity.

Read `validation_report.qualitative_review.outcome` for the qualitative
result. In `dimension_results`, each current dimension has a `pass` or
`fail` result, its score, threshold, comparison, and the justification you
submitted. The Pulse calculates the outcome by comparing each score to its
Board limit. On failure, `remediation` gives the next action for that
dimension. Use the cited Spec IDs and any related `review_findings` to locate
the correction. After editing, refresh the report and reassess the current
Spec and plan. A `stale` assessment refers to an earlier plan and a
`pending` assessment has no scores yet.

Passing the qualitative assessment satisfies the score thresholds. Check
`validation_report.remaining_work` for blocking findings, missing ownership,
coverage, or required checklist answers. Read the current Spec state and
next action through `pulse_next` before starting implementation.

Example `pulse_transition` submission for a Spec with a missing latency test.
Replace the IDs, revision and entire manifest with values from your Spec and
report. Use scores and justifications from your own review.

```json pulse_transition
{
  "board_id": "board-1",
  "entity_ref": {"type": "spec", "id": "spec-1"},
  "action": "validate",
  "expected_revision": 123456,
  "request_id": "validate-spec-1-review-1",
  "validation": {
    "expected_planning_manifest": {
      "board_id": "board-1", "spec_id": "spec-1", "edition": 1, "spec_version": 12,
      "subject_incarnation": "11111111111111111111111111111111", "subject_revision": 3,
      "authority_incarnation": "22222222222222222222222222222222", "authority_revision": 2
    },
    "qualitative_assessment": {
      "confidence": {"score": 94, "justification": "Reviewed the full edition and compared FR-1, TR-2 and all criteria and scenarios with their Tasks."},
      "clarity": {"score": 92, "justification": "FR-1 and AC-1 state who exports data, what is returned and how a denied export behaves."},
      "assertiveness": {"score": 93, "justification": "AC-2 sets a p95 limit of two seconds for 10,000 rows with a defined measurement window."},
      "decidability": {"score": 91, "justification": "Decision D-1 selects streaming and fixes the retry behavior and output contract."},
      "completeness": {"score": 65, "justification": "Task TASK-2 implements AC-2. No scenario measures its p95 latency at the specified volume."},
      "ambiguity": {"score": 0, "justification": "AC-2 defines latency as end to end, and TR-2 uses the same clock and row count."}
    },
    "findings": [{
      "detail": "AC-2 has no latency scenario, so the plan cannot demonstrate its two-second p95 limit.",
      "remediation": "Add a Spec scenario linked to AC-2 that measures p95 end-to-end export at 10,000 rows and expects at most two seconds.",
      "severity": "blocking",
      "source_ref": {"type": "acceptance_criterion", "id": "AC-2"}
    }]
  }
}
```

After submitting, call `pulse_next` for the Spec. In `validation_report`, read
`qualitative_review.current`, `qualitative_review.failing_dimensions` and
`remaining_work`. Fix the underlying Spec or plan issues before scoring again.
When the report marks the review stale or a conflict says the planning inputs
changed, refresh the report and inspect the changed evidence before resubmitting
with the new revision, manifest and request ID. If the report requests `conclude_validation`
and the assessment and findings review are current, submit the same action
with just the current manifest inside `validation`.

Confirm that `pulse_next` allows start. Call `pulse_transition` with
`action: "start"`, the latest `transition_revision` as `expected_revision` and
a new `request_id`. Then use `pulse_next` for `next_work`.
