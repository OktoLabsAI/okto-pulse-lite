# Execution

Use `pulse_card_save` to create or edit a Task, Test or Bug in its Spec.
On edit pass the Card `revision` from `pulse_next`. Use `patch.depends_on`
to replace prerequisites or `precedes` to edit one edge.

A corrective Bug has its own criteria. Use `corrects` to link the original
work. Call `pulse_next` for the Card before starting. Start only when
`next_actions` includes `transition:in_progress`. Resolve any blocking links
listed under `pending`. After implementing and testing, follow the Progress
guide to confirm the Card is Done with `pulse_next`.
Pass its `transition_revision` as `expected_revision` to `pulse_transition`
when starting, blocking, resuming or completing a Card.

Preview lifecycle actions with `pulse_read` and `profile: "allowed_transitions"`.
Supply the Card or executable scenario ID to evaluate its current gates.

Read consolidated Task, Test or Bug context via `pulse_read` with
`target_type: "card"` and `profile: "context"`. Use `context.profile: "full"`
and `context.context_scope: "gate"` for the bounded readiness view.

List Tasks, Tests and Bugs with `pulse_list`, `entity_type: "card"` and
`projection: "native"`. Read a Card's attachments and discussion with
`pulse_read`, `target_type: "card"` and `profile: "detail"`.

For cross-Spec regression coverage, open the Bug's Amendment tab. Select the
bound Test Card and regression scenario after recording re-executable evidence.
The coverage confirmation uses eligibility checks.

Post via `pulse_message_post` and read with `profile: "discussion"`.
Use `comment_edit` or `comment_delete` as `message_type` for your own Card
comment. Pass its `comment_id`, the current discussion `expected_revision`
and a request ID. Supply `body` on edits.

For a Card question that requires a decision, use `message_type: "choice"`
with two or more options, exactly one marked `recommended: true`, and
`allow_free_text: true` for the optional observation. Read it with
`profile: "discussion"`. To answer, use `message_type: "answer"` and
`reply_kind: "choice_comment"`, with `reply_to`, `selected`, and an
optional observation in `body`.
