# Bootstrap

List boards on the MCP connection that will perform the work:

```json pulse_list
{"entity_type":"board"}
```

Choose the requested board by `items[].name`. Copy its `items[].id` into
`board_id`, using the current list as the source. Older IDs and display names
can return `NOT_FOUND`. In that case, rerun the directory call through the
same connection before concluding that access is missing. If the board is
absent, compare the returned `agent_name` with the agent assigned to it.

Read the Board's effective context with `pulse_read` and `target_type: "context"`
before changing its entities. Use `pulse_list` for paginated discovery,
`pulse_read` for selected records and
`pulse_next` for one target's current work. Follow `next_cursor` to continue
the same query. Attach project resources only when they help the work.
Use structured choice Q&A with a recommended option and free-form observation
when a decision needs clarification. The Discovery guide contains an example.

Example: call `pulse_next` with
`{"board_id":"board-1","target_type":"spec","target_id":"spec-1","limit":10}`.
For a planning Spec, follow `validation_report.remaining_work`. For a started
Spec, take `next_work` and follow the Execution guide. Before implementing,
transition the selected Task or Bug to In Progress and confirm
`lifecycle: "in_progress"` with `pulse_next`. Use `work.reporting` and check
`completion.state` with `pulse_next` before reporting
completion. Read a guide when its workflow is relevant. A client without
resource support can call `pulse_read` with `board_id`, `target_type: "resource"`
and the guide URI as `target_id`.
