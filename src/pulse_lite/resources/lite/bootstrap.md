# Bootstrap

Select the board in the local UI and use its ID for board-scoped calls. Read
the board's effective context before changing its entities. Use
`pulse_list` for paginated discovery, `pulse_read` for selected records and
`pulse_next` for one target's current work. Follow `next_cursor` to continue
the same query. Read additional resources when the task reaches that stage.

Example: call `pulse_next` with
`{"board_id":"board-1","target_type":"spec","target_id":"spec-1","limit":10}`.
Use the returned policy and blockers to choose the next change. Carry the
current revision into an update.
