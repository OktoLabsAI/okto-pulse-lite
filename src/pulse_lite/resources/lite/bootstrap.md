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

## Use the next step

Call `pulse_next` for the current artifact. Read `next_step.instruction`
first. If it names a `tool`, copy `arguments` and fill `required_fields`
using the current artifact and actual observations. Dotted names describe
nested fields inside the request. After a write, use the refreshed `next`
returned by `pulse_report_progress` or call `pulse_next` again.

When blocked, use the instruction and the corresponding pending item to
resolve the blocker. Follow `next_cursor` for more pending items. At Spec level,
`next_work` identifies one executable Task, while `work_blockers` records why
other work could not advance. An empty `next_work` alone does not confirm
delivery. Check `completion.state` and the current lifecycle.

## Workflow from Story to delivery

1. **Story → Ready.** Create the Story under an existing Board Topic. If
   the board lists no Topics, ask its operator to create one in the dashboard.
   Clarify the need and use `pulse_transition` to complete the Story to `ready`. Link only a Ready Story
   to a Draft Ideation with `pulse_relation_save` and `feeds_ideation`.
2. **Ideation → Done.** Evaluate the direction, resolve blocking Q&A and
   complete the Ideation. Create its Refinement only after `pulse_next`
   shows `lifecycle: "done"`.
3. **Refinement → Done.** Define scope and outcomes, evaluate the Refinement
   and resolve blocking Q&A. Create its Spec with `patch.refinement_id` only
   after `pulse_next` shows `lifecycle: "done"`.
4. **Spec → Validated → In Progress.** In Draft, author requirements,
   criteria, scenarios and the Tasks that deliver them. Record dependencies
   between Specs and between Tasks wherever a real prerequisite exists.
   Follow `validation_report.remaining_work`, submit the unified validation,
   then use `start_execution.arguments` when offered by `pulse_next`.
5. **Task → In Progress → Done.** Use the Spec's `next_work`, start, resume
   or reopen the selected Task, and confirm `lifecycle: "in_progress"`
   before editing code. Follow `work.reporting` for checkpoints, criteria,
   scenario proof and finalization. If review is required, send the Task to
   Validation and follow the review action or reviewer instruction.
6. **Delivery.** After each Task, call `pulse_next` on the Spec and continue
   its eligible work. Complete the Spec when offered. Confirm both
   `lifecycle: "done"` and `completion.state: "confirmed"` before reporting
   delivery. Use pending work and blockers to describe any unfinished scope.

Keep source links when deriving work. Start at the artifact the user assigned
if work is already in progress. A standalone Ideation or Spec can be a valid
starting point when the user requests one. For a Story-led project, follow the
linked workflow above and complete each source before deriving from it.

Use the [Discovery](pulse-lite://guides/discovery),
[Specification](pulse-lite://guides/specification),
[Execution](pulse-lite://guides/execution) and
[Progress](pulse-lite://guides/progress) guides for the corresponding actions.
If the client does not read MCP resources, call `pulse_read` with
`target_type: "resource"` and the guide URI as `target_id`.
