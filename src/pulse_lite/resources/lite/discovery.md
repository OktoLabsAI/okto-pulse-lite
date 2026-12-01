# Discovery

Use Stories, Ideations and Refinements. Keep source links. One actor can create, evaluate and revise. Return to Draft for material changes.

List Topics with `pulse_list`. Put Board ID at root, Topic ID in `patch`.

Use `projection: "native"` for Board lists with link and derivation filters.
Put a Story's Topic ID or a Refinement's Ideation ID in `filter.parent_id`.

```json
{"board_id":"board","kind":"story","request_id":"req","patch":{"title":"Retries","description":"Show retries","topic_id":"topic"}}
```

`pulse_discovery_save` also accepts `ideation` and `refinement`. Edits need `entity_id`. Get `expected_revision` from `pulse_next.transition_revision`. Stories can move from Draft to triage or ready.

An Ideation moves from Draft to Evaluate and then to Done. Use `evaluate`
and `complete` in `pulse_transition`. Use `revise` to return to Draft for
material changes or `cancel` with a reason to cancel an unfinished Ideation.
Assess Refinement ambiguity in Review or Approved.

### Record ambiguity before Done

In Evaluate for an Ideation, or Review or Approved for a Refinement, read the
current artifact, its answers with `pulse_read` profile `questions`, and the
Board threshold with `pulse_next`. Answered questions are evidence for the
assessment. Record a separate, evidence-based score from 0 to 5 and explain it
in the summary. Compare it to the Board threshold.

Call `pulse_transition` with `action: "record_ambiguity"`,
`expected_revision` from `pulse_next.transition_revision`, a fresh request ID,
and `ambiguity_assessment`. This records the assessment and leaves the
lifecycle state in Evaluate (or Review/Approved for a Refinement).

```json
{"board_id":"board","entity_ref":{"type":"ideation","id":"ideation"},"request_id":"ambiguity-1","expected_revision":123,"action":"record_ambiguity","ambiguity_assessment":{"score":0,"summary":"The existing Q&A settles retry timing, failure behavior, and the user-visible result."}}
```

Use 0 with no findings when the evidence shows no residual ambiguity. A
positive score requires at least one pinpointed finding. The tool schema
lists the supported category codes. Anchor the finding to a stable field,
child ID, or Q&A ID, or use the whole artifact when it applies throughout.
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
alongside the selection. Use `choice` for one selection and `multi_choice`
only when several options can apply together.

```json
{"board_id":"board","scope_ref":{"type":"ideation","id":"ideation"},"request_id":"question-1","message_type":"choice","body":"When should a retry run?","choices":[{"id":"backoff","label":"After a backoff","recommended":true,"tradeoff":"Gives a busy service time to recover."},{"id":"immediate","label":"Immediately"}],"allow_free_text":true}
```

To answer, use the question ID as `reply_to` and `expected_revision` from
`pulse_read` (`profile: "questions"`). Put selected option IDs in `selected`
and an optional observation in `body`.

Read an Ideation or Refinement's consolidated context with `pulse_read` and
`profile: "context"`. Use `context.profile: "summary"` for orientation or
`"detail"` for selected content. The default `"full"` includes native references.

Use `pulse_read` with `profile: "history"` to see ordered changes.
Page with integer `limit` and `offset`, and follow `next_offset`.
