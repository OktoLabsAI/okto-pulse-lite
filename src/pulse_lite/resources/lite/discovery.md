# Discovery

Use Stories, Ideations and Refinements. Keep source links. One actor can create, evaluate and revise. Return to Draft for material changes.

In either Ideation or Refinement, add an optional HTML mockup to explore the
user flow, a Mermaid architecture diagram to explain boundaries, or a Markdown
Knowledge Base entry to record durable context. Use `pulse_resource_save`
with the current entity as `scope_ref`. See the
[Project resources guide](pulse-lite://guides/project-resources) for each format.

List Topics with `pulse_list` using `entity_type: "topic"`. Use an existing
Topic ID in `patch.topic_id`. If the Board has no Topics, ask its operator to
create one in the dashboard before authoring a Story.

Use `projection: "native"` for Board lists with link and derivation filters.
Put a Story's Topic ID or a Refinement's Ideation ID in `filter.parent_id`.

```json pulse_discovery_save
{"board_id":"board","kind":"story","request_id":"req","patch":{"title":"Retries","description":"Show retries","topic_id":"topic"}}
```

`pulse_discovery_save` also accepts `ideation` and `refinement`. Edits need
`entity_id` and the current `pulse_next.transition_revision` as
`expected_revision`.

### Link a Ready Story to an Ideation

Start a Story in Draft. If it needs triage, use `pulse_transition` with
`action: "evaluate"`. When the need and its acceptance scope are understood,
use `action: "complete"` to reach `ready`. Confirm the state with `pulse_next`.
Create a Draft Ideation with `pulse_discovery_save`, then link the Ready Story
using the Story's latest `transition_revision` as `expected_revision`:

```json pulse_relation_save
{"board_id":"board","source":{"type":"story","id":"story"},"target":{"type":"ideation","id":"ideation"},"relation_type":"feeds_ideation","operation":"add","expected_revision":123,"request_id":"story-to-ideation-1"}
```

The linked Story becomes `converted`. Use a separate request for each Ready
Story when several Stories inform the same Ideation.

### Derive a Refinement from a Done Ideation

Complete the Ideation and confirm `lifecycle: "done"` through `pulse_next`.
A Refinement requires `patch.ideation_id`, `patch.title` and
`patch.delivery_context`. Choose `greenfield` for new code, `brownfield`
for an existing codebase, or `hybrid` for both. Use `patch.in_scope` with
at least one non-blank delivery item before Evaluate. Put exclusions in
`patch.out_of_scope` and supporting detail in `patch.description`.

```json pulse_discovery_save
{"board_id":"board","kind":"refinement","request_id":"refine-1","patch":{"ideation_id":"ideation","title":"Offline game controls","delivery_context":"greenfield","in_scope":["Keyboard and pointer controls"],"out_of_scope":["Network play"]}}
```


An Ideation moves from Draft to Evaluate and then to Done. Use `evaluate`
and `complete` in `pulse_transition`. Copy `pulse_next.next_transition.arguments`
and add the listed `required_fields`. In Draft, the action is `evaluate`.
Once the lifecycle is `evaluating`, submit `record_ambiguity` and refresh
`pulse_next`; then use `complete` when offered. On the transition preview,
`blocked_reason` shows the current blocker. `reason_codes` lists errors that
can be returned during a transition.
Use `revise` to return to Draft for
material changes or `cancel` with a reason to cancel an unfinished Ideation.
A Refinement also moves from Draft to Evaluate and then to Done. Use `evaluate`, `complete` and `revise` with the current transition revision.

### Evaluate an Ideation

In Evaluate, review the current Ideation and its answers using the `questions`
profile of `pulse_read`. Submit Domains, Dependencies and Ambiguity as one
evaluation. Domains and Dependencies use 1–5 with separate justifications.
Ambiguity uses 0–5 and has a justification and pinpoint findings. Evaluate
these dimensions even when the Board's ambiguity gate is off. When enabled,
the gate uses the Ambiguity score from this evaluation and the Board threshold
to determine if Done is allowed.

Use `pulse_transition` with `action: "record_ambiguity"`, the latest
`pulse_next.transition_revision` as `expected_revision`, and a new request ID.
For Refinement, use the separate example below. The `next_step.example_fields`
from `pulse_next` shows the correct shape for the current artifact.

```json pulse_transition
{"board_id":"board","entity_ref":{"type":"ideation","id":"ideation"},"request_id":"evaluation-1","expected_revision":123,"action":"record_ambiguity","ambiguity_assessment":{"scope":{"domains":1,"domains_justification":"The retry changes one service.","dependencies":1,"dependencies_justification":"It uses the existing queue."},"score":0,"summary":"The current Q&A settles timing, failure behavior and the user-visible result."}}
```

Score Domains by the breadth of affected responsibilities. Use 1 for one
domain, 2 for a primary domain with a small adjacent change, 3 for a few
domains with clear boundaries, 4 for several coordinated domains, and 5 for
cross-system change with shared ownership. For Dependencies use 1 for no new
coordination or an existing local dependency, 2 for a small known dependency,
3 for several known dependencies, 4 for critical coordination across systems
or teams, and 5 for unresolved critical dependencies across multiple owners.
Cite the affected domains and dependency owners or contracts in the justifications.

For Ambiguity, use 0 when the evidence resolves all meaningful readings, 1
for one localized wording issue, 2 for a bounded choice with limited impact,
3 for an unresolved choice affecting material behavior, 4 for several material
ambiguities, and 5 when the core intent is unclear. A positive score requires
a pinpointed finding. For example, if “retry after timeout” leaves the number
of attempts open, submit this item in `ambiguity_assessment.findings`:

```json finding
{"finding_key":"retry-limit","category_code":"edge_failure_handling","severity":"medium","confidence":0.9,"deterministic":false,"title":"Retry budget is undefined","detail":"Actors could retry once or indefinitely, changing load and the final error behavior.","anchor":{"anchor_type":"whole_artifact"},"remediation":"Confirm the maximum attempts and the error returned when that limit is reached."}
```

### Evaluate a Refinement

In Evaluating, use the current `next_step.arguments`. Supply
`ambiguity_assessment.score`, `summary` and an anchored finding when the
score is positive. Omit `ambiguity_assessment.scope`. Use the same scoring
scale as Ideation. When the score is 0, an empty findings list is valid.

```json pulse_transition
{
  "board_id": "board",
  "entity_ref": {"type": "refinement", "id": "refinement"},
  "action": "record_ambiguity",
  "expected_revision": 123,
  "request_id": "refinement-evaluation-1",
  "ambiguity_assessment": {
    "score": 1,
    "summary": "One localized choice remains about where to place feedback.",
    "findings": [{
      "finding_key": "feedback-location",
      "category_code": "interaction_ux_flow",
      "title": "Feedback location is unspecified",
      "detail": "The result could appear beside the action or in the page header.",
      "severity": "low",
      "confidence": 0.9,
      "deterministic": false,
      "anchor": {"anchor_type": "whole_artifact"},
      "remediation": "Specify where the result appears."
    }]
  }
}
```

Use a field, child ID or Q&A anchor when one item identifies the gap precisely.
Reuse existing answers when they settle the findings. To add new clarification questions where Draft editing is
required, use `revise`, ask structured questions, resolve them, and evaluate
the updated edition. Refresh `pulse_next` after changes and record a new
assessment if needed. Use `complete` only when `pulse_next` permits Done.
A human can explicitly decide on an exception when one is necessary.

Record clarification questions as structured multiple choice using
`pulse_message_post` with `message_type: "choice"`. Use one decision per
question, give plausible alternatives with stable IDs, and set `recommended`
to `true` on one option. Briefly explain the recommendation in `tradeoff`.
Set `allow_free_text: true` so the respondent can add a free-form observation
alongside the selection. Keep `message_type: "choice"` for both formats. Set
`choice_mode: "multi_choice"` only when several options can apply together.

```json pulse_message_post
{"board_id":"board","scope_ref":{"type":"ideation","id":"ideation"},"request_id":"question-1","message_type":"choice","choice_mode":"multi_choice","body":"Which failures should be retryable?","choices":[{"id":"timeout","label":"Timeout","recommended":true,"tradeoff":"Allows recovery from temporary delays."},{"id":"rate-limit","label":"Rate limit"}],"allow_free_text":true}
```

To answer, send `message_type: "answer"` with the same `scope_ref`. Put the
question ID in `reply_to`, the top-level `revision` from `pulse_read` with
`profile: "questions"` in `expected_revision`, and option IDs in `selected`.
Put an optional observation in `body`. For a Card discussion, use
`profile: "discussion"` and `reply_kind: "choice_comment"`.

Read an Ideation or Refinement's consolidated context with `pulse_read` and
`profile: "context"`. Use `context.profile: "summary"` for orientation or
`"detail"` for selected content. The default `"full"` includes native references.

Use `pulse_read` with `profile: "history"` to see ordered changes.
Page with integer `limit` and `offset`, and follow `next_offset`.

## Research Decisions in a Refinement

Record an investigation when its outcome could change the scope, architecture
or execution plan. Use Q&A when a choice depends on user intent or approval.
A Refinement can proceed with no Research Decisions.

While the Refinement is in Draft, copy `research_decisions.save.arguments`
from `pulse_next`. Add a unique `request_id` and the research `patch` to
`pulse_decision_save`. Omit `anchor` to link the decision to the Refinement.
When a question prompted the investigation, set
`anchor: {"anchor_type":"qa","anchor_ref":"<question ID>"}` with the ID
from `pulse_read` using `profile: "questions"` on this Refinement.

- Put the question in `unknown`. List the alternatives actually considered.
- List concrete observations in `evidence_refs`. In an existing project,
  cite the relevant file, function, test or contract. For a new project,
  cite a platform constraint, prototype result or other observation.
- Use `resolved` when the outcome is supported. Send the chosen `decision`,
  the `rationale`, and `confidence` from 0 to 1. Include evidence or explain
  why it is unavailable in `evidence_absence_justification`.
- Use `open` for a question awaiting investigation, `investigating` with
  the next research action in `rationale`, or `deferred` with the reason.

```json pulse_decision_save
{
  "board_id": "board-a",
  "scope_ref": {"type": "refinement", "id": "refinement-a"},
  "expected_revision": 4,
  "request_id": "retry-strategy-research-1",
  "patch": {
    "unknown": "Where should repeated save requests be deduplicated?",
    "status": "resolved",
    "alternatives": ["Deduplicate in the request handler", "Reuse the persistence uniqueness constraint"],
    "evidence_refs": ["src/orders/save.py::save_order", "tests/test_order_save.py::test_duplicate_request"],
    "decision": "Reuse the persistence uniqueness constraint.",
    "rationale": "The existing constraint covers concurrent requests from different handlers.",
    "confidence": 0.9
  }
}
```

After saving, call `pulse_next` to see the open investigations. To update
one of them, copy its `pending[].command.arguments` and add a fresh
`request_id` and the changed fields in `patch`. To revise a resolved or deferred
item, read the Refinement with `profile: "research_decisions"` and add the
item's `decision_id` to the current save arguments. Each revision preserves
the previous entry. Reuse the same request ID only for an exact retry.
After a revision conflict, read the decision and `pulse_next` again.

When drafting a Spec from a Refinement, confirm the Refinement is Done in
`pulse_next` and use its ID as `patch.refinement_id` in `pulse_spec_save`.
Read the resolved decisions and express applicable consequences as
requirements or constraints.
Use `pulse_read` with `target_type: "spec"` and `profile: "research_decisions"`
to consult the exact decisions that informed that Spec.

### Code Evidence

Use Code Evidence for source observations that need verifiable provenance.
Capture existing code, scaffolding or constraints at the inspected revision.
Describe proposed files and functions in the Refinement or Spec.

An authorized agent with source access can submit Code Evidence through the
local REST API. Under `/api/v1/boards/{board_id}`, start the investigation with
`POST /code-investigations`, submit the observed state at
`POST /code-investigations/{request_id}/receipts`, then submit the observation
with `POST /code-evidence` using the accepted receipt. Use the API schema in
`/docs`. Cite the resulting Evidence ID in the Research Decision when it
supports the choice. The Code Evidence tab shows the submitted observation.
