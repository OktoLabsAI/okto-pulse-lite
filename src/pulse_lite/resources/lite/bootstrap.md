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
For a planning Spec, follow `validation_report.remaining_work`. For a started
Spec, take `next_work` and follow the Execution guide. For a Task or Bug, use
`work.reporting` and check `completion.state` with `pulse_next` before reporting
completion. Read a guide when its workflow is relevant. A client without
resource support can call `pulse_read` with `board_id`, `target_type: "resource"`
and the guide URI as `target_id`.
