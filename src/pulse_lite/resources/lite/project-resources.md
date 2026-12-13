# Project resources

An Ideation, Refinement or Spec can each have optional HTML mockups, Mermaid
architecture diagrams and Markdown Knowledge Base (KB) entries. Save any of
these with `pulse_resource_save` when it helps explain or preserve the work.

Set `scope_ref.type` to `ideation`, `refinement` or `spec` and use the
corresponding entity ID in `scope_ref.id`. Each example below uses a different
stage. The same resource format works in all three stages.

### Apply the board rules

Read `pulse_read` with `target_type=context` and follow `result.next_cursor`.
For each applicable `effective_guidelines` entry read the bound revision
using its `id`.

```json pulse_read
{"board_id":"board-1","target_type":"guideline","target_id":"guideline-id","profile":"full"}
```

Apply `result.content` according to scope, priority and enforcement. Compare
`result.content_ref` and `result.content_sha256` with the context entry.
Refresh the context if the binding changed. If access is missing, identify
the affected rule and request access before relying on it.

For interface work check `result.design_system` in the context. If configured
and resolvable, use `effective.design_system_id` with `profile=effective` to read the pinned payload.

```json pulse_read
{"board_id":"board-1","target_type":"design_system","target_id":"design-id","profile":"effective"}
```

Check `result.state=available` and `result.pinned_version`. When the
catalog differs, request the correct snapshot or a binding decision. Do not
label newer tokens with the pinned version. If there is no configured design,
the design check does not apply. A broken binding needs an owner decision.

### Architecture diagram

Use `resource_type: "diagram"` and submit the editable Mermaid source in the
`content` array.

```json pulse_resource_save
{
  "board_id": "board-1",
  "scope_ref": {"type":"spec","id":"spec-1"},
  "resource_type": "diagram",
  "request_id": "architecture-1",
  "patch": {"title":"Architecture","global_description":"The API writes to the data store."},
  "content": [{"id":"services","title":"Service topology","format":"mermaid","adapter_payload":"architecture-beta\n  service api(server)[API]\n  service db(database)[Database]\n  api:R -- L:db"}]
}
```

Preview the diagram in Architecture.

### Mockup

Use `resource_type: "mockup"` and send the HTML as `content`. Use one resource
per screen.

```json pulse_resource_save
{
  "board_id": "board-1",
  "scope_ref": {"type":"ideation","id":"ideation-1"},
  "resource_type": "mockup",
  "request_id": "mockup-1",
  "patch": {"title":"First play screen"},
  "content": "<main><h1>Signal puzzle</h1><button>Start</button></main>"
}
```

Stories also accept mockups using `scope_ref.type=story`. For an applicable
Design System supply the actual ID, version and evidence in `patch`. An
advisory check can save with a warning. A blocking check requires matching
evidence before saving. Inspect `design_system_gate` in the result.
Only cite tokens or components used by the submitted HTML.

```json pulse_resource_save
{
  "board_id":"board-1","scope_ref":{"type":"spec","id":"spec-1"},
  "resource_type":"mockup","request_id":"mockup-design-1",
  "patch":{"title":"Save state","design_system_ref":"design-id","design_system_version":2,
           "design_system_evidence":{"tokens":["surface","text"]}},
  "content":"<main style='background:var(--surface);color:var(--text)'>Saved</main>"
}
```

### Knowledge Base entry

Use `resource_type: "knowledge"` for a KB entry scoped to the selected artifact.
Send Markdown as `content`.

```json pulse_resource_save
{
  "board_id": "board-1",
  "scope_ref": {"type":"refinement","id":"refinement-1"},
  "resource_type": "knowledge",
  "request_id": "kb-1",
  "patch": {"title":"Keyboard interaction","mime_type":"text/markdown"},
  "content": "# Keyboard interaction\nEnter activates the focused tile."
}
```

To edit a resource, use its returned ID as `resource_id` and its revision as
`expected_revision`. Supply a new request ID.

### Reuse and verify resources

Before creating more material read the artifact's consolidated context
with `pulse_read`, `profile=context` and `context.profile=full`. Check
inherited mockups, architecture, Knowledge and answered Q&A. Read a selected
resource with `target_type=resource`, `profile=native`, `scope_ref`,
`resource_type` and its actual `target_id`. Reuse effective material.
Use [Knowledge](pulse-lite://guides/knowledge) to search prior decisions
and [Specification](pulse-lite://guides/specification) to resolve conflicts.

### Authorized board administration

Only create a board when requested. First check the board directory.

```json pulse_project_save
{"request_id":"new-board-1","patch":{"name":"Product discovery"}}
```

For an authorized edit read `target_type=board` and `profile=project` to
obtain `expected_revision`. A new board can bind known guideline revisions.
For an existing board, list authorized catalog revisions with
`pulse_list` using `entity_type=guideline`. Follow `next_offset` with `offset`.
Preview the selected revision before changing its binding.

```json pulse_project_save
{"board_id":"board","request_id":"preview-1","expected_revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
 "guideline_preview":{"guideline_id":"rule-id","revision_id":"revision-id","priority":2,
 "enforcement":"advisory","minimum_confidence":70}}
```

Read `impact.items`. Only after approval, submit the returned `adoption`
as the sole entry in `patch.guidelines` with the same project revision and
a new request ID. Repeat the preview after any conflict.
A null design link restores the snapshotted default. Refresh the effective
context after a change. Use `profile=overview` for board totals.

### Optional checks and snapshots

```json pulse_resource_save
{"board_id":"board","resource_type":"diagram_preview","request_id":"preview-diagram","mermaid":"flowchart LR\n A --> B"}
```

Syntax preview saves nothing. To annotate an editable mockup, send
`resource_type=mockup_annotation`, `scope_ref`, `resource_id`, the current
resource `expected_revision` and `text`. Check the updated resource.
Use inherited content by default. Only if requested, copy selected Spec
mockups (`resource_type=copy_mockups`, `screen_ids`) or answered Q&A
(`copy_answers`) to a Task with `spec_id`, `card_id`, `expected_spec_revision`
and `expected_card_revision`. Supply `board_id` and a new `request_id`.
The copy is a snapshot. Recheck its source after changes.

For board activity use `pulse_list` with `entity_type=activity`, optional
`action` or `card_id`, and follow `next_cursor`. Use `entity_type=mention`
for your own inbox, `include_seen` for history and `next_offset` for paging.
Reading leaves mentions unseen. Mark only reviewed IDs with
`pulse_message_post` using `board_id`, `request_id` and `mark_mentions_seen`.
