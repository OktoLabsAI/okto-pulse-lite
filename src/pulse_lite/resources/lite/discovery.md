# Discovery

Capture the need in a Story, explore outcomes in an Ideation and resolve
details in a Refinement. Keep the links back to the source. One actor can
create, evaluate and revise. Return to Draft for material changes.

List topics with `pulse_list` before creating a Story. Use `pulse_discovery_save`
with `kind` set to `story`, `ideation` or `refinement`. Use the
`transition_revision` from `pulse_next` for edits and transitions.

Use `pulse_message_post` to ask or answer. For an answer, supply the question
ID as `reply_to` and the current revision from `pulse_read` with
`profile: "questions"` as `expected_revision`.
