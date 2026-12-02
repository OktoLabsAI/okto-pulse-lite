# Discovery

Use Stories, Ideations and Refinements. Keep source links. One actor can create, evaluate and revise. Return to Draft for material changes.

List Topics with `pulse_list`. Put Board ID at root, Topic ID in `patch`.

Use `projection: "native"` for Board lists with link and derivation filters.
Put a Story's Topic ID or a Refinement's Ideation ID in `filter.parent_id`.

```json pulse_discovery_save
{"board_id":"board","kind":"story","request_id":"req","patch":{"title":"Retries","description":"Show retries","topic_id":"topic"}}
```

`pulse_discovery_save` also accepts `ideation` and `refinement`. Edits need `entity_id`. Get `expected_revision` from `pulse_next.transition_revision`. Stories can move from Draft to triage or ready.

An Ideation moves from Draft to Evaluate and then to Done. Use `evaluate`
and `complete` in `pulse_transition`. Use `revise` to return to Draft for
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
A Refinement uses the same action in Evaluate and omits `scope`.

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
