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
`pulse_relation_save` with `relation_type=link_task` and select the requirement
the Task implements. Run scenarios and record results during execution.

After implementation and tests, call `pulse_next` again. Follow the blocking
items and recheck after resolving them. When `completion.state` is `ready` and
`next_actions` includes `transition:done`, call `pulse_transition` with
`action=complete` and the current `transition_revision` as `expected_revision`.
If the workflow uses separate validation, follow the indicated transition
and wait for validation. Then call `pulse_next` again. Report the work as
finished only when `lifecycle` is `done` and `completion.state` is `confirmed`.
A cancelled target is closed without completion.
