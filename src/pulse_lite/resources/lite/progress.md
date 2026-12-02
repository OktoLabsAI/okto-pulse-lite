# Progress

Report implementation and validation independently. A completed criterion
counts toward implementation. A current passed scenario counts toward
validation. Failed, blocked, stale and unrun scenarios stay pending. A
shared scenario counts once in the Spec, even when several Cards link to it.
A scope change can change either denominator while preserving prior results.

Use `pulse_report_progress` with the expected revision, request ID and
explicit criterion or scenario results. Reuse the request ID for retries of
the same payload.

Call `pulse_next` for the specific Card or Spec before starting work. In
planning, address the reported missing links and admission gates. Use the
`source_ref` IDs to open the affected items. On an in-progress Spec,
`next_work` identifies a Task you can start or continue with its context. For Task links, use
`pulse_relation_save` with `relation_type=link_task`, `operation=add`, and select the requirement
the Task implements. Run scenarios and record results during execution.

For a Task-to-requirement link, read the Task with `pulse_read`,
`target_type: "card"`, `profile: "detail"`. Use these values from
`result.spec_links`. Set a new request ID, and substitute the Task and
requirement IDs. A complete `pulse_relation_save` example is below.

```json
{
  "board_id": "board-a",
  "spec_id": "spec-a",
  "source": {"type": "task", "id": "task-a"},
  "target": {"type": "functional_requirement", "id": "fr_a"},
  "relation_type": "link_task",
  "operation": "add",
  "expected_revision": 12,
  "expected_edition": 2,
  "expected_card_revision": 4,
  "request_id": "link-task-a-to-fr-a"
}
```

Use `spec_revision`, `spec_edition` and `card_revision` for the three expected
values, respectively. Read the Task again after a conflict. Rerun
`pulse_next` for the Spec after repairing a reported link.

After implementation and tests, call `pulse_next` again. Follow the blocking
items and recheck after resolving them. When `completion.state` is `ready` and
`next_actions` includes `transition:done`, call `pulse_transition` with
`action=complete` and the current `transition_revision` as `expected_revision`.
If the workflow uses separate validation, follow the indicated transition
and wait for validation. Then call `pulse_next` again. Report the work as
finished only when `lifecycle` is `done` and `completion.state` is `confirmed`.
A cancelled target is closed without completion.
