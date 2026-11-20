# Execution

Use `pulse_card_save` to create or edit a Task, Test or Bug in its Spec.
On edit pass the Card `revision` from `pulse_next`. Use `patch.depends_on`
to replace prerequisites or `precedes` to edit one edge.

A corrective Bug has its own criteria. Use `corrects` to link the original
work. Use `pulse_next` to inspect unresolved blockers.
Pass its `transition_revision` as `expected_revision` to `pulse_transition`
when starting, blocking, resuming or completing a Card.

For cross-Spec regression coverage, open the Bug's Amendment tab. Select the
bound Test Card and regression scenario after recording re-executable evidence.
The coverage confirmation uses the existing eligibility checks.

Post via `pulse_message_post` and read with `profile: "discussion"`.
