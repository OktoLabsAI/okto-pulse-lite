# Progress

Start with the current Task or Bug's `next_step`, then use
`work.reporting` for the checkpoint and proof formats. On resumption, verify
the workspace or revision identified by `work.resume`. Each progress write
returns `next.next_step` with the next instruction and fresh arguments.

## Save work you can resume

Use `pulse_report_progress` while the Task is in progress. Save a checkpoint
after a meaningful change and before pausing, handing off or completing.
Use `summary` for what changed and why. Use `checkpoint.remaining` for what
remains, blockers and the next action. Use `impact_delta.files` for the
repository-relative path, change and purpose of each affected file.

In the same update, use `criterion_results` for the criteria whose status
changed. Their results update the linked requirements automatically. Check
`next.work.requirement_progress` for each requirement, its criteria and
scenarios, and what remains. A checkpoint containing only notes or files
preserves context for resuming the work.

Copy `work.reporting.arguments` from the latest `pulse_next`. Add a unique
`request_id`. Reuse it only to retry the same payload. In both examples below,
replace IDs and revisions with the actual values from the current response.

```json pulse_report_progress
{
  "board_id": "board-a",
  "card_id": "task-a",
  "expected_revision": 7,
  "expected_spec_revision": 12,
  "request_id": "task-a-checkpoint-1",
  "summary": "Implemented the item save handler and its validation.",
  "checkpoint": {
    "material_change": "unknown",
    "source_state": {"workspace_state": "dirty", "recoverability": "external_workspace"},
    "impact_delta": {
      "files": [{"repo": "community", "path": "src/items/save.py", "change_kind": "modified", "note": "Rejects an empty item name before saving."}]
    },
    "remaining": "Continue in the items-save worktree. Run the empty-name scenario and check the success response."
  },
  "criterion_results": [{"criterion_id": "criterion-a", "status": "done", "summary": "Input validation is implemented."}]
}
```

Use `material_change: "none"` if you only report remaining work and made no
code or target changes. Use `"targets"` with the affected registered
`target_ids`, or `"source"` with a registered `source_ref`. If the change
scope is unknown or no source is registered, use `"unknown"` and list known
files. For project repositories use `repo: "external:<repository-slug>"` in
files, symbols and tests, with paths relative to that repository. Use the
same identifier in later checkpoints. For a clean commit with a registered source, supply `source_ref`,
`declared_revision`, `workspace_state: "clean"` and
`recoverability: "declared_commit"`. Otherwise, state where to recover the
workspace, patch or branch in `remaining`. For a clean external repository
without a registered source, use `material_change: "unknown"` and
`source_state: {"workspace_state":"clean","recoverability":"external_workspace"}`.
Put the repository path, branch and actual Git commit in `remaining` so the
next agent can recover it. Omit `source_ref` and `declared_revision` in this case. If there is no remaining work,
say so explicitly. For criterion results, use `done`, `pending` or `blocked`.

## Verify scenarios on the Spec

Save material changes first. Run verification on the saved work, since a
new material checkpoint makes earlier evidence stale. A status change alone
keeps the proof. Use the scenario ID, linked criteria and `verification_method` shown in
`work.scenarios`. Use the reporting call again with fresh revisions.
`validated_revision` is the same as `expected_spec_revision`.
Only report `passed` or `failed` with actual observations. If you cannot
run the verification, send `blocked` or `not_run` with `notes` stating
what is needed. A declared outcome is tracked separately from accepted
evidence. A blocking delivery policy requires current passing evidence.

Before editing code, check `work.verification_setup` in `pulse_next` on the
Task. The Spec shows the same runner check across its automated scenarios.
`scenarios_to_check` lists automated scenarios for which this connection
could not confirm a scoped external runner.

For an external product, use `verification.inline_replay` with
`{"runner_ref":"installed-runner","revision":"full-commit-sha"}`.
Copy the runner from the scenario's `external_runners` and use the current
product commit. Copy the full lowercase 40- or 64-character hash from
`git rev-parse HEAD` in the product repository. The replay object takes only
`runner_ref` and `revision`. Use the payload in
`next_step.example_fields.scenario_results` when `pulse_next` selects the
external test, and replace the example revision and status with your values.
The outer `expected_revision` and `expected_spec_revision` still come from
the same `pulse_next` response.

Set up one project runner for the repository and board. If you have shell
access on the Pulse host, run this yourself from the repository root with the
installed Pulse Lite CLI. Use your runner and repository names and the current
board ID. Use the same `DATA_DIR` as the service or pass its `--home`.

```text
pulse-lite test-runner my-project --project --workspace . --source-ref external:my-project --board-id BOARD_ID
```

This authorizes execution of the repository's tracked tests as the Pulse OS
user. Once enrolled, the same runner serves all Specs on that board for this
repository. If you only have remote MCP access, ask for that host enrollment once.
For each scenario, `pulse_next` returns its `test_selector` alongside the
runner. Create that unittest file and method, write assertions for the
scenario, and commit the test with the work it exercises. The method can
execute a Node or Playwright test and assert its actual result. Existing
individually configured test runners can also be used.

Runner setup guides planning. You can start eligible work, write the tests
and register the project before reporting verification. If setup is still missing
when you need to verify the result, report `blocked` with the concrete prerequisite.
A screenshot
or a successful standalone script can support the checkpoint. To obtain a
receipt, run the registered test through the reporting call. Use the full
commit ID from `git rev-parse HEAD`. Consult `pulse_next` on the Spec for
other eligible work while an external prerequisite is blocked. For the local Pulse API,
provide a registered `verification.manifest_ref` or an inline replay with
`description` and `steps`. A repository path such as `tests/manifest.json`
is a project file. The Pulse runtime manages its own manifests and receipts.
Each HTTP step takes `name`,
a local API `path`, `expected_status`, and `assertions` with `name`,
`kind` (`json_equals` with a JSON field `path`, or `body_contains`) and
`expected`.

Example for a registered external automated test. Replace the runner and
commit with values from the current scenario and repository.

```json pulse_report_progress
{
  "board_id": "board-a",
  "card_id": "task-a",
  "expected_revision": 8,
  "expected_spec_revision": 12,
  "request_id": "task-a-replay-1",
  "scenario_results": [{
    "scenario_id": "scenario-a",
    "validated_revision": 12,
    "status": "passed",
    "verification": {"inline_replay": {
      "runner_ref": "items-save", "revision": "0123456789abcdef0123456789abcdef01234567"
    }}
  }]
}
```

Here is a complete example for an `inspection` scenario. Replace the sample
timestamps, hashes, references and observations with real findings from the
current implementation.

```json pulse_report_progress
{
  "board_id": "board-a",
  "card_id": "task-a",
  "expected_revision": 8,
  "expected_spec_revision": 12,
  "request_id": "task-a-inspection-1",
  "scenario_results": [{
    "scenario_id": "scenario-a",
    "status": "passed",
    "validated_revision": 12,
    "notes": "Inspected validation on the committed revision.",
    "verification": {"report": {
      "schema_version": "verification-report/v1",
      "method": "inspection",
      "report_id": "task-a-inspection-1",
      "observed_at": "2026-01-20T10:00:00Z",
      "sources": [{"reference": "src/items/save.py", "revision": "actual-commit", "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}],
      "inspection_procedure": {"reference": "docs/item-save-review.md", "revision": "actual-commit", "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},
      "observations": [{"observation_id": "empty-name", "criterion_id": "criterion-a", "observation_ref": "src/items/save.py#validate_name", "expected": "Reject an empty item name.", "observed": "Validation returns an error before the write.", "outcome": "passed"}],
      "conclusion": "The handler rejects the invalid item.",
      "result": "passed"
    }}
  }]
}
```

For `demonstration`, supply versioned `procedure` and `environment`
in place of `inspection_procedure`. For `static_analysis`, supply
`tool_name`, `tool_version`, versioned `rules` and `configuration`,
`analyzed_scope` and `findings`. The tool input schema lists the exact
fields. Each report must cover all criteria linked to the scenario.
Use `committed_results.scenarios[].verification_status` and `next.pending` to
confirm current proof. The `verification_id` identifies the stored record. Its
status can be stale even if the scenario outcome is passed. For reports, set
`observed_at` to the actual time the check was run, with a UTC offset. If the
returned reason shows the observation predates the material checkpoint, run
the check again on the current work. If it identifies a source mismatch,
verify the registered revision from the checkpoint. Reuse an observation
only for an identical retry.

## Confirm completion

Resolve blocking entries in `pending` first. When `work.reporting.finalization`
is offered, copy its `arguments` into `pulse_transition` and include a new
`request_id` and the required `report`. Use the supplied action. It is
`complete` for Done or `validate` when the Board requires a Task review.
Read `finalization.impact` when present. If its source is `checkpoint`, Pulse
reuses the current checkpoint impact when the report omits `impact_evidence`.
If its source is `report` and impact is required, save a checkpoint with
impact or send a populated `report.impact_evidence` with your finalization.
When the response includes
`finalization.thresholds`, finish any remaining work or correct the drift
before submitting a report whose real scores fall within those limits.

Set `completeness` from 0 (none of the planned work delivered) to 100
(all planned work delivered). Use the criteria to explain the score.
Set `drift` from 0 (followed the plan) to 100 (work changed completely).
Use concrete deviations from the plan to explain the score, including
why there was no deviation if you use 0. Use the actual results rather
than copying the sample scores below.

```json pulse_transition
{
  "board_id": "board-a",
  "entity_ref": {"type": "task", "id": "task-a"},
  "action": "complete",
  "expected_revision": 294001,
  "request_id": "task-a-complete",
  "report": {
    "conclusion": "Added validation in src/items/save.py and verified the empty-name scenario.",
    "completeness": 100,
    "completeness_justification": "The save and input-error criteria were both delivered and verified.",
    "drift": 0,
    "drift_justification": "The planned save interface and validation behavior were preserved."
  }
}
```

Then call `pulse_next` for the Task again. The persisted
`work.completion_report` shows the recorded scores and justifications.
Report the work as finished only when `lifecycle` is `done` and
`completion.state` is `confirmed`. If `next_actions` offers
`transition:review_task`, review the current criteria, scenario evidence
and effect on the planned behavior. Use the current `transition_revision`,
the threshold values in `pending`, and your actual review findings. Example:

```json pulse_transition
{
  "board_id": "board-a",
  "entity_ref": {"type": "task", "id": "task-a"},
  "action": "review_task",
  "expected_revision": 294002,
  "request_id": "task-a-review",
  "task_validation": {
    "confidence": 95,
    "confidence_justification": "The current results show both configured behaviors.",
    "estimated_completeness": 100,
    "completeness_justification": "Each planned criterion has current verified evidence.",
    "estimated_drift": 0,
    "drift_justification": "Behavior and interfaces follow the original plan.",
    "general_justification": "The reviewed save handler satisfies all current acceptance criteria.",
    "recommendation": "approve"
  }
}
```

If `next_actions` says `request_task_review`, request review from an authorized
reviewer. A successful review advances the Task. Call
`pulse_next` for the Spec immediately and continue the work it returns in
`next_work`. When no eligible Task remains, report any outstanding review or
prerequisite listed in `work_blockers`. A historical Done record can still show
missing proof. Use the pending items to explain what is missing before
reopening it or adding a corrective Bug.

## Repair a missing link

For a Task-to-requirement link, read the Task with `pulse_read`,
`target_type: "card"`, `profile: "detail"`. Use these values from
`result.spec_links`. Set a new request ID, and substitute the Task and
requirement IDs. A complete `pulse_relation_save` example is below.

```json pulse_relation_save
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

Copy the revision and edition from the same `result.spec_links` snapshot.

| Read field | Write argument |
| --- | --- |
| `spec_revision` | `expected_revision` |
| `spec_edition` | `expected_edition` |
| `card_revision` | `expected_card_revision` |

For `link_business_rule_to_requirement`, follow the
[Specification guide](pulse-lite://guides/specification) to edit the rule with
`pulse_requirement_save`. Read the Task again after a link conflict. Rerun
`pulse_next` for the Spec after repairing a reported link.
