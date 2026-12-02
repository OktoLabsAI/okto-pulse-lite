# Project resources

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

Use `pulse_resource_save` for KB, diagrams, HTML mockups and Card attachments.
These resources are optional. Attach them when they clarify the work.
Link new architecture diagrams to their parent with `format: "mermaid"` and
Mermaid text as `adapter_payload`. Record decisions in the description and
use the Architecture tab to preview Mermaid. The scoped `native` profile returns the revision
and content reference, including for read-only architecture and mockup snapshots
on Cards. Refresh Card snapshots through the native copy operations.

Read the native architecture contract at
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
