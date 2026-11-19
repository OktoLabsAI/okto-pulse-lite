# Discovery

Capture an incoming need in a Story. Use an Ideation to explore the outcome and
a Refinement to resolve details before committing them to a Spec. Preserve links
back to the source. Review remains available. One actor can create, evaluate
and revise. Return to the draft when an evaluation uncovers a material change.

List topics with `pulse_list` before creating a Story. Use `pulse_discovery_save`
with `kind` set to `story`, `ideation` or `refinement`. For edits, use the
`transition_revision` from `pulse_next`. Post a question or reply with
`pulse_message_post`; identify the
parent message in `reply_to`. Pass the `transition_revision` from `pulse_next`
as `expected_revision` in `pulse_transition` to evaluate or revise.
