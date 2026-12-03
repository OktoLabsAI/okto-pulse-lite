# Execution

Use `pulse_card_save` to create or edit a Task or Bug. Define tests as scenarios
in the Spec with `pulse_scenario_save`. A Task shows the scenarios for its criteria.
On edit pass the Card `revision` from `pulse_next`. After saving a Task,
`card.spec_links` confirms the persisted links. For an existing Task, read the
same data from `result.spec_links` in `pulse_read` with `target_type: "card"`
and `profile: "detail"`. The `"context"` profile also shows these links
with its default scope. An empty list means there are no saved links of
that type. Fields for collections you cannot read are omitted. Use the
[Progress guide](pulse-lite://guides/progress) for the exact link arguments.

## Define Task precedence

When planning several Tasks, identify the deliverables each Task needs
before it can start. Record each real prerequisite. Keep Tasks that can
proceed independently available to run in parallel. For dependencies
that gate an entire Spec, use the
[Specification guide](pulse-lite://guides/specification).

Call `pulse_next` on the dependent Task. Read `work.prerequisites` for the
saved prerequisites and use the Task's `revision` as `expected_revision`.
Use `pulse_relation_save` to add one edge while preserving the others.
The `source` is the prerequisite and the `target` is the dependent.

```json
{
  "board_id": "<board_id>",
  "source": {"type": "task", "id": "<prerequisite_task_id>"},
  "target": {"type": "task", "id": "<dependent_task_id>"},
  "relation_type": "precedes",
  "operation": "add",
  "expected_revision": 3,
  "request_id": "task-prerequisite-1"
}
```

To replace the entire prerequisite list, use `pulse_card_save` with
`patch.depends_on` containing all prerequisite Task IDs the dependent must
keep. For an exact graph read, use `pulse_read` with
`target_type: "lineage"`, `profile: "dependencies"`, and
`target_id: "card:<dependent_task_id>"`. In `result.edges` the direction is
prerequisite to dependent. Use `pulse_next` to confirm the prerequisites
and start readiness after the write. Card Detail and Card List leave
precedence to these dedicated reads.

## Start and complete work

A corrective Bug has its own criteria. Use `corrects` to link the original
work. Call `pulse_next` for the Spec to get `next_work` with the Task, prerequisites,
requirements, decisions, criteria and scenarios, including inherited assignments. Call it for the Task to refresh
its context and confirm the transition. Start only when
`next_actions` offers `transition:in_progress`. Resolve blocking links in
`pending`. Read `work.resume` before resuming. Use the latest Card
`transition_revision` as `expected_revision` for the lifecycle call. Follow the
[Progress guide](pulse-lite://guides/progress) for checkpoint, evidence and completion.

Preview a Task or Bug's lifecycle with `pulse_read`, `target_type: "task"`
or `"bug"`, `target_id` set to the Card ID and `profile: "allowed_transitions"`.
Use the scenario ID in `pulse_report_progress.scenario_results` to record
verification. The Spec scenario has no Card lifecycle action.

Read consolidated Task or Bug context via `pulse_read` with
`target_type: "card"` and `profile: "context"`. Use `context.profile: "full"`
and `context.context_scope: "gate"` for the bounded readiness view.

List Tasks and Bugs with `pulse_list`, `entity_type: "card"` and
`projection: "native"`. Read attachments with `pulse_read`, `target_type: "card"`
and `profile: "detail"`. Use `profile: "discussion"` for the thread.

Record a regression as a scenario on the Spec where it runs. Link the relevant
acceptance criteria so the Task or Bug shows what to verify.

Post via `pulse_message_post` and read with `profile: "discussion"`.
Use `comment_edit` or `comment_delete` as `message_type` for your own Card
comment. Pass its `comment_id`, the current discussion `expected_revision`
and a request ID. Supply `body` on edits.

Use the [Discovery guide](pulse-lite://guides/discovery) for structured choice
questions and the Card discussion reply format.
