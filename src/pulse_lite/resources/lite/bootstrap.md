# Bootstrap

List the Boards available to your credential with
`pulse_list({"entity_type":"board","projection":"native"})`. Use one of
the returned IDs for board-scoped calls. Read the Board's effective context
before changing its entities. Use
`pulse_list` for paginated discovery, `pulse_read` for selected records and
`pulse_next` for one target's current work. Follow `next_cursor` to continue
the same query. Attach project resources only when they help the work.
Use structured choice Q&A with a recommended option and free-form observation
when a decision needs clarification. The Discovery guide contains an example.

Example: call `pulse_next` with
`{"board_id":"board-1","target_type":"spec","target_id":"spec-1","limit":10}`.
Use the returned policy and blockers to choose the next change. Carry the
current revision into an update. For an executable Task, use its
`work.reporting` for the exact progress arguments and `work.resume` on
resumption. Record checkpoints and Spec scenario evidence with
`pulse_report_progress`. Before reporting the work finished, call
`pulse_next` for your target and verify `completion.state` is `confirmed`.
