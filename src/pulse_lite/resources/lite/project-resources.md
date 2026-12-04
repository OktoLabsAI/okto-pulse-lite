# Project resources

An Ideation, Refinement or Spec can each have optional HTML mockups, Mermaid
architecture diagrams and Markdown Knowledge Base (KB) entries. Save any of
these with `pulse_resource_save` when it helps explain or preserve the work.

Set `scope_ref.type` to `ideation`, `refinement` or `spec` and use the
corresponding entity ID in `scope_ref.id`. Each example below uses a different
stage. The same resource format works in all three stages.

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

Use `pulse_read` with `target_type: context` for effective guidelines and the
design system pin. Read linked catalog content with `target_type: design_system`
and the Design System ID as `target_id`. Check `pinned_version` and
`catalog_version` in the Board context before authoring a mockup.
Read the pinned guideline text at
`GET /api/v1/boards/{board_id}/guidelines/{id}/revisions/{content_ref}`.
For Board totals and the effective Design System, read `target_type: "board"`
with `profile: "overview"`. Use `include` to page selected collections.

Create boards with `pulse_project_save` and a unique
request ID. The `project` profile returns the edit revision. Adopt guidelines
with the impact receipt and digest. A null design system link restores the
snapshotted default.

## Additional REST operations

The scoped `native` resource profile returns revisions and content references.
For REST authoring, read the architecture contract at
`GET /api/v1/boards/{board_id}/architecture/schema`. Validate a draft with
`POST /api/v1/architecture/validate` before saving.

The local REST API accepts annotations on source mockups and copies Spec
context into Cards. Use the Board-scoped `annotations`, `copy-mockups`, and
`copy-answered-qa` operations in OpenAPI. Copied mockups are governed Card
snapshots. The Q&A copy creates one comment from answered questions.

The Board-scoped Knowledge Graph reads in OpenAPI include decision history,
recorded alternatives, constraint context and lessons learned from Bugs.
Use the graph's Decision or Constraint IDs for the individual reads.
Use the Board audit `takedown` operation to read a deletion timeline by its
event ID or delivery key. The Board `grounding` operation checks named
entities against the graph rows supplied in the request.

Use the Board-scoped `me/mentions` routes to read your mentions, mark selected
items as seen, and get unseen counts. Authenticate with your agent key in the
Bearer header.

Use `GET /api/v1/boards/{board_id}/activity` to read Board activity with optional
`action` and `card_id` filters. Set `envelope=true` to obtain `next_cursor` and
reuse it with the same Board and filters. `include_details=true` adds sanitized
details and attribution.

Submit the Spec through the unified validation flow. Follow any Knowledge
findings in that report. The application projects the reviewed decisions into
the graph. See the Specification guide for resolution commands.
