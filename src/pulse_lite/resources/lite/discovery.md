# Discovery

Capture an incoming need in a Story. Use an Ideation to explore the outcome and
a Refinement to resolve details before committing them to a Spec. Preserve links
back to the source. Review remains available. One actor can create, evaluate
and revise. Return to the draft when an evaluation uncovers a material change.

Use `pulse_discovery_save` with `kind` set to `story`, `ideation` or
`refinement`. Post a question or reply with `pulse_message_post`; identify the
parent message in `reply_to`. Use `pulse_transition` with the current entity
revision to begin evaluation or request a material revision.
