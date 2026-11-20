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

## Code Traceability

Seventeen legacy operations use their existing Board-scoped REST endpoints.
The two formal receipt operations retain their native REST contracts. The
comparison records all 19 closed input field lists, path identifiers,
server-owned fields and shared Core use cases. REST nests the implementation
target selector, uses `lifecycle_status` for the evidence filter and takes
the superseded evidence ID from the path.
[Code Traceability input and dispatch comparison](../inventory/r5-code-traceability-transport-crosswalk.json).

## Checklist execution and receipts

The live Board binding uses `GET /api/v1/boards/{board_id}/checklist-bindings/spec/spec_validation`.
When the original call supplies a Spec ID, read `binding` from the
Spec's `checklist-state` response. REST names the binding revision
`expected_revision`. Starting and submitting an execution use the same
version fields and item results in the body, with the Board and Spec IDs
in the path. The submit path and body carry the same execution ID. Receipt
lookup keeps the full immutable payload inside its Board scope.
[Checklist transport comparison](../inventory/r5-checklist-transport-parity.json).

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

## Spec authoring

Both [Spec mutations](migration/pulse_spec_save.input.schema.json) preserve
`board_id` at the root. The edit still uses `spec_id` and now requires an
`expected_revision`. Both writes take a `request_id` for replay. The
existing text, relationship and structured collection fields move into a
typed `patch`. The legacy MCP wrappers returned JSON text and registered no
output schema. The [Lite output](migration/pulse_spec_save.output.schema.json)
includes the native Spec DTO, a revision and the current validation summary.

| Legacy tool | Input in `patch` | Legacy payload in Lite | Retained REST authoring path |
|---|---|---|---|
| `okto_pulse_create_spec` | `title`, `description`, `context`, `functional_requirements`, `technical_requirements`, `acceptance_criteria`, `status`, `assignee_id`, `labels`, `ideation_id`, `refinement_id`, `delivery_context`, `delivery_context_override_reason` | The native `spec` projection includes ID, title, lifecycle, edition, version and the original requirement and criterion collections, including integration and observability requirements. The optional root `resource_propagation` describes creation from a Refinement | `POST /api/v1/boards/{board_id}/specs` |
| `okto_pulse_update_spec` | `title`, `description`, `context`, `functional_requirements`, `technical_requirements`, `acceptance_criteria`, `delivery_context`, `delivery_context_override_reason`, `assignee_id`, `labels` | The native `spec` projection includes project structure, its revision and digest, and delivery context and provenance. The former root `missing_link_context` is now `spec.missing_link_context` | `PATCH /api/v1/specs/{spec_id}` |

The public Lite write creates Draft Specs. The existing REST DTO keeps its
native status field. Creation without a Refinement requires explicit
`delivery_context`. A completed Refinement can supply it. For partial edits,
omit a field to preserve it and use null to clear fields that permit it.
Use an empty array to clear a collection allowed by the current lifecycle.
Scenario and mockup replacement carries the native snapshot fences. The
legacy JSON error strings become typed policy, conflict and validation
responses in the aggregated transport.

The effective resource result carries the original per-type source and
copy counts. The field is optional for direct creates, updates and saved
responses from before its introduction. The link diagnostic uses the same
permission-scoped projection as the retained REST read and edit.
[Spec integration test](../tests/test_lite_mcp_specs.py).

## Installed REST registry and schema diff

The wheel retains the 424 OpenAPI operations and the internal readiness
requeue registered by the tag. The registry adds 32 operations classified in
the change matrix. The whole-surface diff lists changed declarations and
records the before and after values for the nine modified component schemas.
It also resolves the guideline export references and compares their wire
shape. [Installed REST diff](../inventory/r5-a92-installed-rest-contract.json).
