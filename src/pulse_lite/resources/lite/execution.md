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

When resuming, read the board context and the effective guidelines.
Use `pulse_next` with `target_type=task` for the next command. Read the
same Task as a Card to recover the implementation context.

```json pulse_read
{"board_id":"board","target_type":"card","target_id":"task-id","profile":"context","context":{"profile":"full","context_scope":"all"}}
```

Check the selected requirements, rules, decisions, answered questions,
Knowledge, architecture and mockups before editing. For interface changes
apply the effective Design System. See [Project resources](pulse-lite://guides/project-resources).
If `work.context_accessible` is false report the missing access. Never
infer there are no dependencies from an absent detail field.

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

```json pulse_relation_save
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
keep. An empty array clears every prerequisite. Omit `depends_on` to preserve the current list. For an exact graph read, use `pulse_read` with
`target_type: "lineage"`, `profile: "dependencies"`, and
`target_id: "card:<dependent_task_id>"`. In `result.edges` the direction is
prerequisite to dependent. Use `pulse_next` to confirm the prerequisites
and start readiness after the write. Card Detail and Card List leave
precedence to these dedicated reads.

## Start and complete work

A corrective Bug has its own criteria. Use `corrects` to link the original work.
Call `pulse_next` for the Spec and follow `next_step` to the selected Task
or Bug. Use the Task's `next_step` for the current command and fresh revision. **Before editing code or running work
that changes the project, confirm the Card is In Progress.**

For a Task in Not Started, first check that `next_actions` offers
`transition:in_progress`. If it is blocked, follow the instructions in
`pending`. If it is available, call `pulse_transition` with these arguments:

```json pulse_transition
{
  "board_id": "<board_id>",
  "entity_ref": {"type": "task", "id": "<task_id>"},
  "action": "start",
  "expected_revision": 123456,
  "request_id": "start-task-1"
}
```

Copy `expected_revision` from the Task's latest `transition_revision`. A Bug
uses `entity_ref.type: "bug"`. When a transition is available, use `resume`
for an On Hold Card or `reopen` for a Rejected Card, and read `work.resume`
when provided. Call `pulse_next` again and proceed only after
`lifecycle: "in_progress"` is confirmed. Follow the
[Progress guide](pulse-lite://guides/progress) for checkpoints, evidence and completion.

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
