# Execution

Use a Task for implementation, a Test for separately tracked validation
work, and a Bug for a failure or corrective change. Link work to the Spec and
its criteria. Use `precedes` for directional ordering and read the lineage
graph when a dependency changes the delivery plan.

A corrective Bug has its own criteria. Use `corrects` to retain the link to
the original work and record the precise correction. Keep the original
authorship and history. Use `pulse_next` to inspect unresolved blockers.
Pass its `transition_revision` as `expected_revision` to `pulse_transition`
when starting, blocking, resuming or completing a Card.

Post comments and choices with `pulse_message_post`. Read them using
`pulse_read` with `profile: "discussion"`.
