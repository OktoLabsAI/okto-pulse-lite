# Execution

Use `pulse_card_save` to create or edit a Task or Bug. Define tests as scenarios
in the Spec with `pulse_scenario_save`. A Task shows the scenarios for its criteria.
On edit pass the Card `revision` from `pulse_next`. After saving a Task,
`card.spec_links` confirms the persisted links. For an existing Task, read the
same data from `result.spec_links` in `pulse_read` with `target_type: "card"`
and `profile: "detail"`. The `"context"` profile also shows these links
with its default scope. An empty list means there are no saved links of
that type. Fields for collections you cannot read are omitted. Use the
[Progress guide](pulse-lite://guides/progress) for the exact link arguments.

Use `patch.depends_on`
to replace prerequisites or `precedes` to edit one edge.

A corrective Bug has its own criteria. Use `corrects` to link the original
work. Call `pulse_next` for the Spec to get `next_work` with the Task, prerequisites,
requirements, decisions, criteria and scenarios, including inherited assignments. Call it for the Task to refresh
its context and confirm the transition. Start only when
`next_actions` includes `transition:in_progress`. Resolve any blocking links
listed under `pending`. On resumption, read `work.resume` first. Use
`work.reporting.arguments` and the Progress guide to save checkpoints and
verify the Spec's scenarios with `pulse_report_progress`. Save the checkpoint
before pausing or handing off. Use `work.reporting.finalization` for the
execution report, including completeness and drift with justifications.
Follow pending items and confirm completion with `pulse_next`.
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

Record a regression as a scenario on the Spec where it runs. Link the relevant
acceptance criteria so the Task or Bug shows what to verify.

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
