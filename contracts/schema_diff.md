# MCP contract comparison

[The generated comparison](migration/baseline-schema-diffs.json) has one entry
for every operation in the 0.4.3 MCP transport. It records the registered
input and output schemas, the change authority, the corresponding Lite contract and
the old and new envelope field names. An absent baseline output schema is
recorded as `null`, matching the transport's explicit registration.

The [crosswalk](../MCP_TOOL_CROSSWALK.csv) identifies the target or preservation
obligation for each baseline MCP tool. The crosswalk includes source-level
references to named use cases and REST handlers that reference the same
symbols. The `rest_verified_routes` field records explicit destinations
confirmed in installed OpenAPI, including actions whose REST and MCP
wrappers use different names. The installed listener advertises the 19
paired schemas verbatim.
The comparison records envelope fields and the crosswalk tracks preservation
obligations. Field-level equivalence across every legacy caller remains a
release acceptance item. [Installed listener evidence](../inventory/lite-public-wheel-smoke.json).

The installed audit matches all 290 legacy tools to the retained native
registry. The only native schema difference is the wording of three fields
in the Delivery report input. The audit lists the precise schema paths and
the legacy rows still missing a REST or UI route candidate.
[Installed crosswalk audit](../inventory/r5-installed-mcp-crosswalk.json).

## Story, Ideation and Refinement authoring

The six authoring operations use [pulse_discovery_save input](migration/pulse_discovery_save.input.schema.json)
and [output](migration/pulse_discovery_save.output.schema.json). The old
`board_id` stays at the root. The entity selector becomes `kind` and, for
updates, the old entity ID becomes `entity_id`. The editable fields move
into `patch` under the same names. Lite requires a `request_id` and uses
`expected_revision` for edits. The legacy MCP wrappers returned JSON text
without a declared output schema. The success result now contains the native
entity under `entity`, with a write revision and structured lineage edges.

| Legacy tool | Input in `patch` | Legacy success fields and their destination | Retained REST authoring path |
|---|---|---|---|
| `okto_pulse_create_story` | `topic_id`, `title`, `description`, `actor`, `goal`, `benefit`, `labels`, `status` | Full Story from `story` to `entity`, including assignments, mockups and Ideation links | `POST /api/v1/boards/{board_id}/stories` |
| `okto_pulse_update_story` | `topic_id`, `title`, `description`, `actor`, `goal`, `benefit`, `labels` | Full Story from `story` to `entity`. `story_id` becomes `entity_id` on input | `PATCH /api/v1/stories/{story_id}` |
| `okto_pulse_create_ideation` | `title`, `description`, `problem_statement`, `proposed_approach`, `assignee_id`, `labels` | `id`, `title`, `status`, `edition`, `version` from `ideation` to `entity` | `POST /api/v1/boards/{board_id}/ideations` |
| `okto_pulse_update_ideation` | `title`, `description`, `problem_statement`, `proposed_approach`, `assignee_id`, `labels` | `id`, `title`, `status`, `version`, `complexity` from `ideation` to `entity`. `ideation_id` becomes `entity_id` on input | `PATCH /api/v1/ideations/{ideation_id}` |
| `okto_pulse_create_refinement` | `ideation_id`, `title`, `description`, `in_scope`, `out_of_scope`, `analysis`, `decisions`, `assignee_id`, `labels`, `mockup_ids`, `kb_ids`, `architecture_design_ids`, `architecture_propagation_mode`, `delivery_context` | `id`, `title`, `status`, `edition`, `version`, `ideation_id` from `refinement` to `entity`. The native `resource_propagation` result stays at the root | `POST /api/v1/ideations/{ideation_id}/refinements` |
| `okto_pulse_update_refinement` | `title`, `description`, `in_scope`, `out_of_scope`, `analysis`, `decisions`, `delivery_context`, `assignee_id`, `labels` | `id`, `title`, `status`, `version`, `delivery_context` from `refinement` to `entity`. `refinement_id` becomes `entity_id` on input | `PATCH /api/v1/refinements/{refinement_id}` |

Lite creates Stories in Draft. REST retains the native `StoryCreate.status`
input. Use `pulse_transition` for subsequent MCP state changes. Refinement
creation requires `delivery_context` in the input schema, reflecting the
legacy wrapper's runtime requirement. Omit edit fields to preserve their
values. A JSON null or empty collection is an explicit update where the
native DTO and service allow it. Use JSON newlines in text. The legacy
wrappers also translated literal backslash-n sequences. Legacy error strings
are represented by Lite's typed error envelope, including policy rejection,
not found and revision or replay conflicts.

The propagation result records the copy counts for mockups, KB items and
architecture designs, plus the architecture mode and selected and resulting
IDs. The field is optional so receipts saved before this projection was
added can still be replayed. [Discovery integration test](../tests/test_lite_mcp_discovery.py).
