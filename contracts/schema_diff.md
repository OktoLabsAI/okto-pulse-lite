# MCP contract comparison

[The generated comparison](migration/baseline-schema-diffs.json) has one entry
for each of the 290 operations in the pinned `v0.4.3` MCP transport. The
public Lite listener advertises 19 tools and 8 resources. The comparison
records the registered input and output schemas, the change authority,
the corresponding Lite contract and the old and new envelope field names.
An absent baseline output schema is recorded as `null`, matching the
transport's explicit registration.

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

## Gate origin and effective configuration

Each newly evaluated gate in `pulse_next`, `pulse_report_progress` and
`pulse_transition` includes `origin` and `configuration`. `lite_scope_progress`
reports the effective requirements for implementation results, criterion
links and scenario results. `core_sdlc_registry_v1` reports the gate identifier,
request preconditions and policy applicability from the native transition
preview. The output schemas accept existing receipts that precede these
two fields. New records that include metadata must supply both fields and
the configuration for their declared origin. `relational_source` reports the
resolved missing-reference mode for Spec and Card completion. Its configuration
contains only `mode`, either `advisory` or `blocking`. A blocked result can mean
the relational check is unavailable under blocking policy. The source context
permissions also apply when replaying a receipt that contains this origin.
[Installed gate metadata and schema checks](../inventory/r5-public-gate-metadata-verification.json).

## Agent profile, mentions and activity

`GET` and `PATCH /api/v1/me/agent-profile` resolve the agent from the active
local bearer key. The read returns the agent's identity, description,
objective, active state and timestamps. M14/R04 retires the old permissions
and role summary fields. PATCH retains the native success and profile
envelope and accepts only `description` and `objective`. Null and omitted
values keep the stored fields. An empty string clears them. Missing,
invalid and inactive keys return HTTP 401.

The Board mentions routes retain the unseen default, per-agent counts and
seen record replay behavior. Board activity retains Card and action filters,
compact and sanitized detail rows, and its native cursor and offset
semantics. Use `envelope=true` to receive `items` and `next_cursor`.
[Installed contract evidence](../inventory/r5-agent-activity-field-parity.json).

## Board Analytics and collaboration

`GET /api/v1/boards/{board_id}/analytics/metrics` resolves the Board from the
path and verifies the active agent's assignment. It returns the native
overview by default. Set `metric_type` to select the funnel, quality,
velocity, coverage, agents, Board KG, canonical coverage, flow health,
Spec readiness or policy and resource readiness projection. A date-only
`to_date` includes the selected UTC day. A timestamp ends the interval
exclusively. Unknown metrics and inverted canonical windows return HTTP
400. Inaccessible and missing Boards both return HTTP 404.

`GET /api/v1/boards/{board_id}/analytics/coverage/canonical` exposes the
optional `decision_status` and `decision_proof_refs` fields on a Decision
row when the Core projection supplies them. The required fields and the
shape of other obligation rows are preserved. The canonical CSV export
returns these same Decision fields.
[Installed REST and schema comparison](../inventory/r5-decision-coverage-transport-verification.json).

Archive and restore a Topic through its `archived` field. Story conversion
creates an Ideation when the destination is omitted and links to an
existing editable Ideation when it is supplied. Snapshots use the parent-specific
list routes. The membership projections expose the Board owner and the
assigned agents. The migration records each request and response field
for the seven existing operations and the Board Analytics read.
[Field mappings and installed evidence](../inventory/r5-collaboration-analytics-field-parity.json).

## Structured Spec operations and ambiguity

The Project structure tree writer binds collection-level batch and reorder
to the native receipt identity. In REST, send `__collection__` as the path ID
for a collection operation with no node ID. Supply the Spec version,
structure revision and idempotency key. Exact retries through REST or native
MCP return the committed result. A changed submission under the same key
returns HTTP 409.

An assigned agent can call
`DELETE /api/v1/boards/{board_id}/specs/{spec_id}/structured-entities/{target_type}/{entity_id}`
with `business_rule`, `api_contract` or `decision`. The first two return the
removed ID, remaining count and saturation. Decision revocation returns the
retained record. The native Draft and linked-reference checks apply.

For ambiguity writes, send `assessment_kind=ambiguity` and put the score,
summary, findings and proposed questions in the `assessment` object.
The server resolves the Board from the Ideation or Refinement. Exact retries
reuse the accepted receipt and its subject edition after proposed questions
have been materialized in Q&A.
[Field mappings and installed evidence](../inventory/r5-structured-spec-assessment-field-parity.json).

## Knowledge Graph consolidation

The seven legacy consolidation operations bind to REST under
`/api/v1/kg/boards/{board_id}/consolidation/sessions`. Open a session with the
artifact type, artifact ID, raw content and optional deterministic candidates.
The next six operations use the Board ID and session ID. Node and edge writes
take a `candidate` object. The similarity route takes the candidate ID in the
path, with optional `top_k` and `min_similarity` query parameters. Commit
accepts `summary_text` and `agent_overrides`. Abort accepts a `reason`.

The assigned agent who opened the session can operate on it. Success responses
carry the native result models. HTTP 422 reports the rejected field location,
validation code and message. Candidate similarity and reconciliation are
available through these session routes. The public Lite knowledge tools keep
their search and citation-backed proposal contracts.
[Field mappings and installed evidence](../inventory/r5-consolidation-field-parity.json).

## Knowledge Graph queries and audit reads

The decision history, alternatives, constraint explanation and Bug Learning
routes accept the native filters and return their original result fields.
Similarity returns the ranked decisions as `results` and their count as
`total`. Send `topic` explicitly. The ranking window defaults to 10 and
accepts positive integers. Supersedence defaults to `Decision` and accepts
`node_type` for the graph's other native types.

Pass exactly one nonblank selector to the takedown timeline. For grounding,
send the retrieved rows and any explicit entities as JSON arrays. Omit the
entities to use the native inference rule.
[Field mappings and installed evidence](../inventory/r5-knowledge-query-field-parity.json).

## Cognitive readiness and reflective queries

The Bug evaluation route accepts an optional `board_id` query parameter.
Supply it to require a match with the Bug's Board. Missing and mismatched
Bugs return HTTP 404. Omitted and null evidence use the same native
evaluation. The existing human controls handle a skip or reopen. Pass
`kg_generation_id` to target a specific ledger generation.

The reflective query and pending-item update routes require an active local
credential assigned to the Board. Reflective reads use the native filters,
Board deadline and critic budget. Pending updates retain the outcome, evidence
and decision identifiers in the selected generation. The native validation of
summary text and protection for operator-only holds also apply.
[Field mappings and installed evidence](../inventory/r5-kg-cognitive-field-parity.json).

## Assigned-agent graph queries

Use the Board's `/query/natural` route to pass the native confidence, limit,
source-update window, layer and timeout filters. The result reports the
applied layer and its audit. Use the Board's `/query/cypher` route for bound
read-only queries. The result uses the native agent projection and reports
the applied row limit and truncation.

Use `POST /api/v1/kg/query/global` for native cross-Board digest search.
Send an empty object for the default query or give a Board ID to limit the
search to that assignment. The result includes the applied graph layer.
The existing UI query operations retain their response contracts.
[Field mappings and installed evidence](../inventory/r5-kg-native-query-field-parity.json).

## Code Traceability

Seventeen legacy operations use their existing Board-scoped REST endpoints.
The two formal receipt operations retain their native REST contracts. The
comparison records all 19 closed input field lists, path identifiers,
server-owned fields and shared Core use cases. The evidence list uses the
`status` query parameter. Evidence submission and supersession nest the
selector under `selector`, and supersession takes the prior evidence ID
from the path. Implementation target writes keep their selector fields on
the request body. Continue a REST list with its own `next_cursor` and the
same Board and filters.
[Code Traceability field and dispatch comparison](../inventory/r5-code-traceability-field-parity.json).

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

## Story origin and archive restoration

`okto_pulse_link_story_to_ideation` maps to `pulse_relation_save` with
the Story as `source`, the Ideation as `target`, `feeds_ideation` and
`add`. The native link ID is `relation.id`. Read the converted Story
through `pulse_read` with `target_type="story"` and `profile="full"`.

The two legacy Story archive operations and the two planning tree
operations use `pulse_retire` with `archive` or `restore`. The old
type and ID become `entity_ref`. Lite requires a request ID and the
revision from the lifecycle projection. The legacy tree counts are the
number of changed references per family in `impacts`. Families absent
from the list have count zero. The archive flag and status are in the
mutation response, and the full Story is still available through the
Story read. A planning root that is already active can restore archived
descendants. The original REST restore is the archive-only path for
a cancelled root.

[Transport and field mapping evidence](../inventory/r5-authoring-retirement-transport-parity.json).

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

## Spec child authoring

Four legacy create tools for Business Rules, API Contracts, Integration
Requirements and Observability Requirements use `pulse_requirement_save`.
The authored values go in `patch`. The JSON fields for API request bodies,
success and error responses, and integration data contracts use their
typed names without the legacy `_json` suffix. The response uses
`requirement` for the saved child and preserves the native `saturation`.

A basic API Contract edit takes `kind=api_contract`, `requirement_id`
and a typed patch. It returns the revised contract and the native
`changed_fields`. Use the retained structured entity REST routes for
the full command and its native impact, acknowledgement and lifecycle
results. The field comparison lists the routes and body parameter mappings.

Scenario creates use `pulse_scenario_save` and retain `saturation`.
Edits take the scenario ID and use `patch.clear` for explicit clears.
The response preserves the native `updated_fields` and
`evidence_invalidated` fields. Decision creates use
`pulse_decision_save` with a Spec `scope_ref` and retain the total,
including any superseded predecessors. Lite writes take the current
Spec version and a stable request ID.
[Spec child transport evidence](../inventory/r5-spec-child-authoring-transport-parity.json).

## Architecture and screen mockups

In `pulse_resource_save`, the parent type and ID move to `scope_ref`. The legacy
`design_id` or `screen_id` becomes `resource_id`. Design `diagrams` and mockup
`html_content` move to `content`. Descriptive fields, entities, interfaces,
change summary, warning acknowledgement and Design System fields use `patch`.
The Lite writer requires `request_id` and uses the resource revision from the
previous read as `expected_revision` on edits. The success envelope returns
resource metadata, a revision and a preview reference. Use `content: []`
for an architecture design without diagrams and `content: ""` for a mockup
placeholder. Mockup saves include the native Design System gate outcome.
Use retained REST for the full architecture design and the native mockup
page for full screen records.

| Legacy tool suffix | Retained input and output |
|---|---|
| `add_architecture_design` | Create on an Ideation, Refinement or Spec using the existing `POST` to the parent's `architecture` collection. REST returns the native design, including diagrams and their payload references. |
| `update_architecture_design` | `PATCH /api/v1/architecture/{design_id}` keeps the partial design fields, `expected_version`, warning acknowledgement and native conflict response. |
| `delete_architecture_design` | `DELETE` at the same path takes `expected_version` in the query and returns HTTP 204 after deletion. |
| `get_architecture_design` | `GET` at the same path retains `include_payloads` and the full design, including copy ancestry. The Lite native resource read returns the scoped revision and preview metadata for source designs and governed Card copies. |
| `get_architecture_design_schema` | `GET /api/v1/boards/{board_id}/architecture/schema` returns the original contract, examples and semantic node registry for the selected Board. |
| `list_architecture_designs` | Parent REST collections return direct design summaries. Read a design with `include_payloads=true` for its diagram payloads. `pulse_list` with `entity_type=resource` and `filter.resource_type=architecture` returns effective items with provenance and a cursor. |
| `list_architecture_propagation_report` | `GET /api/v1/architecture/propagation-report` keeps the Board, limit, offset, `include_clean` and parent type query. The report carries source eligibility, finding keys and remediation. |
| `dump_architecture_diagram` | `GET /api/v1/architecture/{design_id}/diagrams/{diagram_id}/payload` returns the typed payload, format, size and content hash. The legacy MCP envelope also returned the adapter's text serialization of the payload. |
| `import_excalidraw_architecture_diagram` | `POST` to the design's `diagrams/import-excalidraw` path uses `payload` for `payload_json`. Title, type, ordering, replacement ID, summary and expected version retain their roles. REST returns the updated design. |
| `validate_architecture_design_payload` | `POST /api/v1/architecture/validate` takes the assembled candidate, including the design ID when available, and returns validity, issues, warnings and fixes. For the former `commit=true` flow, submit accepted changes through the gated create or patch operation and use its design response. |
| `add_screen_mockup` and `update_screen_mockup` | `POST /api/v1/{entity_type}/{entity_id}/screen-mockups` and `PATCH` at the corresponding screen ID keep the HTML, screen type and Design System fields. Updates still evaluate the native gate when a relevant field changes. |
| `list_screen_mockups` | Use `pulse_list` with `entity_type=resource`, `projection=native` and `filter.resource_type=mockup`. The parent can be a Story, Ideation, Refinement, Spec or Card. Move `screen_type` and `include_content` under `filter`. Offset and limit remain at the root. `items` carry the native screen projections and `mockup_page` carries the applied page window. |
| `annotate_mockup` | Post `text` to `/api/v1/boards/{board_id}/{entity_type}/{entity_id}/screen-mockups/{screen_id}/annotations`. The response contains the saved annotation. |
| `copy_mockups_to_card` | Post optional `screen_ids` to `/api/v1/boards/{board_id}/specs/{spec_id}/cards/{card_id}/copy-mockups`. The native result reports copied counts and fallback reasons. |
| `delete_screen_mockup` | Read the source Story, Ideation, Refinement or Spec and patch its `screen_mockups` collection with the selected ID removed. For a Spec, send the read version and the mockup snapshot fence. |

Cards carry governed copies of architecture and mockups. The Lite native read
exposes their resource references. Refresh copies through the existing REST
operations. Source authoring and content access continue through the routes above.
[Field-level transport evidence](../inventory/r5-architecture-mockup-field-parity.json).
[Architecture and mockup transport evidence](../inventory/r5-architecture-resource-transport.json).

## Knowledge detail

`okto_pulse_get_ideation_knowledge`, `okto_pulse_get_refinement_knowledge`,
`okto_pulse_get_spec_knowledge` and `okto_pulse_get_card_knowledge` use
`pulse_read(target_type=resource, profile=knowledge)`. The parent ID
becomes `scope_ref.id`, the parent kind becomes `scope_ref.type`, and
`knowledge_id` becomes `target_id`. The native Knowledge object is
returned under `result`, including the Card tool's former `knowledge`
object. Lite adds `profile`, `revision` and the parent `provenance`.
[Field mappings and transport evidence](../inventory/r5-knowledge-detail-transport-parity.json).

## Knowledge lists and Card assignments

`okto_pulse_list_knowledge` uses `pulse_list(entity_type=resource, projection=native)`.
The legacy entity type and ID become `filter.parent_type` and
`filter.parent_id`. Move `filters.mime_type` to `filter.mime_type`.
`items` carries the metadata from `knowledge_bases`, `total_hint` is
the filtered count, and `knowledge_page` carries the parent type and ID.
Lite adds paging with a default limit of 25 and a maximum of 100.

For `get_card_knowledge_propagation` and the three assignment writers,
REST resolves the Board through the authorized Card. Put the Card ID in
the path and submit each legacy `request` as the whole JSON body. The
mutation response carries the native fields directly, including revision,
replay and the assignment state. The legacy MCP adapter adds `success`.
[Field mappings and transport evidence](../inventory/r5-knowledge-list-and-assignments-transport-parity.json).

## Delivery and Decision review

All paths below start with `/api/v1/boards/{board_id}`. The original REST
permissions, entity scope, revisions and idempotency keys apply.

| Legacy operation | REST contract |
|---|---|
| `get_delivery_evidence` | GET `/specs/{spec_id}/delivery-evidence`. The optional legacy arguments become query parameters, including the progress, ledger, resume and readiness view selector. |
| `get_delivery_readiness_summary` | GET `/specs/{spec_id}/delivery-readiness-summary` reads the published Board, Spec and Card summaries. |
| `get_persisted_delivery_readiness` | GET `/specs/{spec_id}/delivery-readiness-projection` keeps `card_id`, `unit_limit` and `cursor`. The cursor stays bound to the generation. |
| `requeue_persisted_delivery_readiness` | POST `/specs/{spec_id}/readiness/requeue` takes `edition`, `expected_target_revision`, `idempotency_key` and `reason` in the body. `/specs/{spec_id}/delivery-readiness-projection/requeue` is the compatibility alias. |
| `get_decision_reviews` and `record_decision_reviews` | GET and POST `/specs/{spec_id}/decision-reviews` read the diagnosis and submit a review. The legacy `review` becomes the entire POST body. |
| `record_delivery_evidence` | POST `/cards/{card_id}/specs/{spec_id}/delivery-evidence` accepts the closed Card proof, batch or report body from `evidence`. |

The Card report schema retains its structural fields and constraints.
The descriptions of conclusion and completeness reflect the approved R5
lifecycle changes. The retained endpoints expose optional native Delivery
history and reviews alongside the R5 progress flow.
[Transport comparison](../inventory/r5-delivery-and-decision-review-transport-parity.json).

## Guideline revisions, adoption and assessments

The retained REST paths use the original closed policy contracts. The
Board context in `pulse_read` carries active bindings in priority order.
Use its `id` and `content_ref` at the exact revision path to fetch the title,
body and historical metric definitions. The revision response also includes
the separate catalog head and retirement record when available. Publishing a
head leaves the Board on its pinned revision until adoption succeeds.

| Legacy tools | Contract mapping |
|---|---|
| `create_guideline` | `POST /api/v1/guidelines` takes title, content, tags and scope. Use `scope=inline` with the Board ID for a Board-owned Guideline. Global creation uses the authenticated catalogue. |
| `list_guidelines`, `get_board_guidelines` | The global REST catalog takes `offset`, `limit` and `tag`. Its authentication is local and it returns the records as an array. The Board REST array includes ordered global and inline bindings with full revision content. |
| `create_guideline_revision` | Post the partial title, content and tags patch, declared semantic version and idempotency key to the Board revision collection. Under A1-13, existing metric definitions carry forward on the new revision. |
| `list_guideline_revisions`, `get_guideline_revision` | The Board paths bind the Guideline ID and, on detail, the exact revision ID. The list takes the native cursor and limit and uses `projection` for the legacy `profile`. |
| `preview_guideline_impact`, `get_guideline_impact`, `list_guideline_impact_items` | The preview accepts priority, enforcement, confidence, optional target revision and idempotency key. A1-13 preserves the effective threshold map in the sealed response. REST uses `receipt_id` for `impact_receipt_id` on reads and `projection` for `profile` on the filtered item list. |
| `adopt_guideline_revision`, `unlink_guideline_from_board`, `retire_guideline` | REST adoption takes the receipt ID, digest and idempotency key. The Lite project `adopt` uses the same receipt and requires the current project revision and a request ID. REST `DELETE` and Lite `unlink` remove the active Board link. REST retirement accepts an explicit `retirement_id` or issues the native ID from the Board and idempotency key. The retirement record is terminal and the revision history stays readable. |
| `list_default_guideline_candidates`, `update_default_guideline_refs` | Read the default catalogue with optional scope and template ID. Post exact immutable revision pins to the template's `guidelines` route. Updating an active template creates a new version. |
| `record_semantic_guideline_assessment_v2` | The REST v2 submission keeps the closed subject, binding, revision, confidence and metric draft fields. The Core derives the assessor, currentness and result identity. |
| `get_current_semantic_guideline_assessment`, `get_semantic_guideline_assessment`, `list_semantic_guideline_assessments`, `list_semantic_guideline_findings` | REST uses `subject_type` for `entity_type` and `projection` for `profile`. The historical assessment projections use `validation_edition` for the MCP `subject_edition`. The current v2 response keeps `subject_edition`. |
| Semantic Guideline waivers | The Board `policy-waivers` collection accepts the original finding, metric result, receipt and evidence references. REST requires `expires_at`. Send `null` when migrating a legacy MCP request without expiry. Read and list at the requested `evaluated_at`. Review, revalidation and revocation keep the current waiver revision and idempotency key in the body. |

[Guideline transport comparison](../inventory/r5-guideline-transport-parity.json).
[Guideline field mappings](../inventory/r5-guideline-field-parity.json).

## Card authoring and prerequisites

Create and update use `pulse_card_save`. The legacy `normal` type maps to
`task`. Move editable fields into `patch` and use the Card read to obtain
the parent Spec, type and revision before editing. Card creation returns the
native Knowledge selection state and assignments alongside the Card and its
blockers. Reuse `request_id` to replay the original result.

Card dependency writes use `pulse_relation_save` with `precedes`. The
prerequisite (`depends_on_id`) goes in `source` and the dependent
(`card_id`) in `target`. The expected revision belongs to the dependent.
The dependency ID appears under `relation.id` after adding the edge.
[Card field mappings and transport evidence](../inventory/r5-card-authoring-field-parity.json).

## Design System catalog and board pins

Read a catalog item with `pulse_read` using `target_type=design_system`,
the legacy `design_system_id` as `target_id` and the authorized `board_id`.
The response carries the native record as `result`, the catalog's numeric
version as `revision` and the item ID as provenance. The default `full`
profile returns the structured payload. `summary` reports payload availability,
while `detail` and the compatibility profile `legacy` also carry the payload.
The native catalog read treats inaccessible and missing items alike.

The previous Board-effective lookup maps to `pulse_read` with
`target_type=context`. Its `design_system.effective` object distinguishes the
active board link or inherited default snapshot, pinned version, current
catalog version, resolvability and gate mandate. After a catalog edit,
the catalog can be newer than the Board pin. Use the version reported by
the Board context when submitting a mockup under its validation policy.

The retained REST catalog uses its existing summary cursor pages and scoped
detail profiles. Create and update keep the structured payload and the native
version rule. Legacy link and unlink map to `patch.design_system` in
`pulse_project_save`, with a string ID to link and null to remove the explicit
link. REST applies the existing Board operations. Template default changes
use the operator's REST route and the original global active-catalog rule.
[Field mappings and transport evidence](../inventory/r5-design-system-transport-parity.json).

## Topic mutations and discussion maintenance

The four legacy Topic writers retain their REST operations. The Board
selects the create scope. Patch and delete resolve the Board through the
Topic ID. Merge takes the source ID in the path and the destination ID in
`target_topic_id`. It archives the source, counts active and archived
Stories and keeps each moved Story's existing Ideation links. A Topic
with Stories returns a conflict on a direct delete.

Legacy comment updates and deletes also use `pulse_message_post`. The
Board and Card reference establish the discussion scope. Pass the
original `comment_id`, the current thread `expected_revision` and a
`request_id` with `message_type=comment_edit` or `comment_delete`. The
legacy update `content` becomes `body` in Lite. Edits return the native
message. Deletes return `deleted_comment_id`. Both return the committed
thread revision and preserve exact request replay. REST retains the
author-owned PATCH and DELETE operations. Card and planning Q&A deletion
use the native REST paths, which return HTTP 204.
[Field mappings and transport evidence](../inventory/r5-topic-discussion-transport-parity.json).

## Questions and discussion

Text questions, comments and choices move their content to `body` in
`pulse_message_post`. The parent type and ID use `scope_ref`. Choice
options move to `choices` and require stable IDs. Assign `opt_0`, `opt_1`
and subsequent IDs in the original order to reproduce the legacy tool
output. Text and choice answers take the original question or comment
ID in `reply_to` and the current thread revision in `expected_revision`.
The response provides the saved native record in `message`.
With only the Card question ID, the retained
`POST /api/v1/qa/{qa_id}/answer` route takes the answer directly.

The former Card comment and planning Q&A lists use `pulse_read` with
`discussion` or `questions`. The planning Q&A filters `asked_by` and
`status` move under `qa_filter`. An answer counts as recorded when it has
an `answered_at` timestamp, including a choice submitted without text.
A filtered page carries the revision of the whole thread so it can also
be used to answer a question. The cursor carries the filter and revision.

To migrate the standalone poll-response read, pass the comment ID as
`target_id` with `target_type=choice_comment` and `profile=choice_responses`.
The Card is resolved within the Board. The result contains the native
comment and response count.
[Conversation transport evidence](../inventory/r5-conversation-transport-parity.json).

## Native deletion and attachment listing

| Legacy operations | Equivalent path and selectors |
|---|---|
| Card, Ideation, Refinement and Spec delete | The DELETE path identifies the entity. The service resolves and checks its Board and applies the native cascade. |
| Ideation, Refinement and Spec Knowledge delete | The DELETE path contains the parent and `knowledge_id`. The item must belong to that parent. |
| Attachment delete | The DELETE path contains `board_id`, `card_id` and `attachment_id`. A successful response is empty with status 204. |
| Attachment list | `pulse_read` with `profile=full` and the appropriate `task`, `test` or `bug` target returns `result.attachments`. REST Card detail exposes the same items. Use `original_filename` for the filename returned by the old MCP list. |

[Field mappings and transport evidence](../inventory/r5-native-deletion-transport-parity.json).

## Spec decomposition evaluations

The old Spec and evaluation IDs map to `target_id` and `evaluation_id`
under `pulse_read` with `profile=evaluations`. Native history keeps its
`view`, `offset` and `limit` fields. The list adds edition currentness and
the single-record lookup returns the original stored fields.

The old submission fields move under `evaluation` in `pulse_transition`
with `action=submit_evaluation`. The action records the native evaluator,
dimensions, recommendations and edition. `action=delete_evaluation` takes
`evaluation_id` and returns `deleted_evaluation_id`. The Spec state and
the new evaluation revision accompany both responses. The evaluation revision
uses the ledger and Spec state, edition and version. Rejection by the native
full-context check keeps its decision audit. No REST route is added by this binding.
[Field mappings and transport evidence](../inventory/r5-spec-evaluation-transport-parity.json).

## Planning context

The old `ideation_id`, `refinement_id` or `spec_id` becomes `target_id` in
`pulse_read` with the matching `target_type` and `profile=context`. Put the
old projection `profile` and include flags in `context`. The native profile
defaults and section filters apply. `result` carries the native response and
retains its section structure, bounded projection metadata and resource references.
The outer revision digests the visible result. It can change after an edit
that leaves the entity version unchanged.

The Spec reader returns the native missing Checklist binding diagnostic beside
the context. The Checklist reports `allowed=false` and a null mode while its
configuration is unavailable. Reading never initializes or repairs the binding.
[Field mappings and transport evidence](../inventory/r5-planning-context-transport-parity.json).

## Card context

The legacy `card_id` becomes `target_id` under `pulse_read` with
`target_type=card` and `profile=context`. The old projection, scope and
include flags move under `context`. `full` with `context_scope=gate`
retains the native 32 KiB payload limit and the omitted-content manifest.
Card, Spec, history and dependency projections share a read snapshot. A
Card with a foreign Spec is unavailable in this view. Dependencies shown
in the view are scoped to its Board.
[Field mappings and transport evidence](../inventory/r5-card-context-transport-parity.json).

## Boards available to the credential

`okto_pulse_list_my_boards` uses
`pulse_list(entity_type=board, projection=native)` with the same MCP
credential. `agent_id` and `agent_name` keep their field names, and
`boards` becomes `items`. The Lite result adds `total_hint` and
`next_cursor` for paging. Use `limit` with at most one of `offset`
and `cursor`.
[Field mappings and transport evidence](../inventory/r5-board-directory-transport-parity.json).

## Board overview

`okto_pulse_get_board` uses `pulse_read(target_type=board, profile=overview)`.
The legacy CSV `include` becomes a typed array. Expand `*` to all four
collection names. Collection previews add an offset window and
`collection_page.next_offset`. The Board fields, stored settings, exact
counts and effective Design System remain available in the default overview.
[Field mappings and transport evidence](../inventory/r5-board-overview-transport-parity.json).

## Board entity lists

`okto_pulse_list_by_board` uses `pulse_list(projection=native)` for each
of its five entity types. Move `filters` to `filter`, and use `parent_id`
for the old Refinement `ideation_id` or Story `topic_id`. Unset filters
may be omitted. `items` carries the native fields, including page-local
derivation and association counts. The legacy window, scope and totals
appear under `board_page`.
[Field mappings and transport evidence](../inventory/r5-board-entity-list-transport-parity.json).

## Spec detail

`okto_pulse_get_spec` uses `pulse_read(target_type=spec, profile=detail)`.
`spec_id` becomes `target_id`. The native payload appears in `result`,
and Lite supplies a digest in `revision` and the Spec reference in
`provenance`. The detail returns the Board and effective code-evidence
coverage flags and keeps the native visibility rules for integration and
observability requirements. The `full` profile uses the typed Spec
projection and permits `execution_contract: null` for stored historical
records. The REST response continues to use its native Spec schema.
[Field mappings and transport evidence](../inventory/r5-spec-detail-transport-parity.json).

## Card detail and status list

`okto_pulse_get_card` uses `pulse_read(target_type=card, profile=detail)`;
`card_id` becomes `target_id`. The compact detail appears under `result`.
The outer revision identifies the returned view.

`okto_pulse_list_cards_by_status` uses `pulse_list(entity_type=card,
projection=native)`. The legacy `spec_id` becomes `filter.parent_id`, and
status, priority, assignee and archive selection go in `filter`. Omit empty
optional selectors. `items` contains the native rows and `card_page` the
Board total, filtered total and offset window. Lite bounds explicit limits at
200 and supports a cursor tied to the Board, credential, filters and limit.
[Field mappings and transport evidence](../inventory/r5-card-read-transport-parity.json).

## Allowed transitions

`okto_pulse_get_allowed_transitions` maps to `pulse_read` with
`profile=allowed_transitions`. `entity_type` becomes `target_type` and
`entity_id` becomes `target_id`. Omit empty optional selectors. The result
keeps the Core registry fields and the full, redacted and subject-required
Policy Compliance decisions.
[Field mappings and transport evidence](../inventory/r5-allowed-transitions-transport-parity.json).

## Lifecycle writes

The five legacy move tools map to `pulse_transition` and their native REST
`/move` operations. In Lite, the legacy entity ID becomes `entity_ref.id`
and the destination status determines the action from the current state.
Supply a `request_id` and the `transition_revision` returned by `pulse_next`.
Native REST accepts explicit status, Card position and the native report fields.

`okto_pulse_evaluate_ideation` records scope assessment in the existing
`POST /api/v1/ideations/{ideation_id}/evaluate` operation. Omit empty legacy
fields and send actual line breaks in justifications. The operation keeps
the Ideation in its current lifecycle state.
[Field mappings and transport evidence](../inventory/r5-lifecycle-transition-transport-parity.json).

## Validation reads and Task review

The legacy Spec validation cycle takes `target_type=spec` and renames
`spec_id` to `target_id` in `pulse_next`. Move the four optional selectors
under `validation_cycle`. The returned cycle contains the native manifest,
edition and head revision when the credential can read Spec validation.
The equivalent REST route keeps the original query parameter names.

Task validation detail uses the matching Card target type in `pulse_next`
and the existing `validation_id` selector. The nested `task_validation`
matches the REST DTO. The native ledger retains its request, digest and
receipt data. Task submission, Task history and paged Spec history use
their native REST routes.
[Field mappings and transport evidence](../inventory/r5-validation-transport-parity.json).

## Quality and publishing health

Requirement Lint preflight, writing and receipt lookup use native REST.
The write sends `assessment_kind=requirement_lint` and nests the score,
summary, findings and optional `evaluated_rule_count` under `assessment`.
The optional count reaches the original scale and idempotency calculation.
It is available through both existing write routes. The preflight alias
requires `assessment_kind=requirement_lint` as a query parameter.

The human Ideation ambiguity control takes the legacy flag with a reason
and the current version and edition. Local publishing health uses the
edition's parameterless REST endpoint and its redacted projection.
[Field mappings and transport evidence](../inventory/r5-quality-and-publish-health-transport-parity.json).

## Scenario evidence and Bug allocation repair

Scenario execution takes `status` and exactly one of three source forms.
The native REST execution operation now accepts the legacy `replay` JSON
string alongside the existing manifest and registered runner forms.
The string reaches the native parser with its original JSON keys. Report
admission moves the legacy `report` object into the request body.

Publish authenticated scenario status through REST with the decoded
`evidence` object. Lite declared progress uses the selected Card, scenario,
current Card and Spec revisions, and an idempotency key.

Bug allocation repair keeps the same Board, Spec and Bug selectors in
the route. The apply body carries its original preview fences, selected
link IDs and idempotency key.
[Field mappings and transport evidence](../inventory/r5-scenario-and-bug-repair-transport-parity.json).

## Board blockers

The legacy `okto_pulse_list_blockers` call maps to `pulse_next` on a Board.
Put `stale_hours` and `filter_type` inside `board_blockers`. The opt-in
result uses the same property for the native report. The REST route
`GET /api/v1/boards/{board_id}/analytics/blockers` retains the query
parameters and diagnostic results.
[Field mappings and transport evidence](../inventory/r5-board-blockers-transport-parity.json).

## Planning history and snapshots

The three planning history tools use `pulse_read` with `profile=history`.
Their entity ID becomes `target_id`. Send the old decimal `limit` and
`offset` values as integers. The native fields and pagination metadata
appear under `result`. The rows and total are read in one snapshot.

The immutable Ideation and Refinement version tools map to the existing
`GET /api/v1/{entity collection}/{entity_id}/snapshots/{version}` routes.
The authenticated parent Board supplies scope. The REST response includes
the snapshot ID and, for Refinement, delivery and provenance fields.
[Field mappings and transport evidence](../inventory/r5-planning-history-transport-parity.json).

## Native Spec collections

The legacy lists of business rules, API contracts, Integration Requirements,
Observability Requirements and test scenarios use `pulse_list` with
`projection=native`. The Spec selector and collection filters move under
`filter`. Native records appear under `items[].detail` in persisted order.
`total_hint` counts the filtered records and cursors identify the requested
view. For scenarios, legacy `offset` and `limit` remain available,
and the native criteria, coverage and summary fields appear under
`scenario_coverage`. Omit empty optional selectors.
[Field mappings and transport evidence](../inventory/r5-spec-collection-transport-parity.json).

## Installed REST registry and schema diff

The research decision list takes `cursor=` for the first native keyset page
and its `next_cursor` for subsequent pages. Existing requests use the
offset envelope. Append and supersedence accept an optional
`expected_refinement_version` alongside the existing head fence. The
Ideation and Refinement derivation routes accept `mockup_ids`,
`architecture_design_ids` and `architecture_propagation_mode` alongside
governed Knowledge selection. Use the same selection and idempotency key
when replaying a derivation.
[Planning and derivation field mappings](../inventory/r5-planning-derivation-field-parity.json).

The subject quality assessment and finding routes accept the native MCP
cursor. Send `cursor=` to start, then use `next_cursor` for continuation.
The cursor page includes ordering and `has_more`. The default REST page
retains its offset envelope. Regression preview uses the repeated
`candidate_scenario_ids` query parameter. Omission discovers candidates
and an explicit empty value selects none.
[Execution and quality transport evidence](../inventory/r5-execution-and-quality-field-parity.json).

The wheel retains the 424 OpenAPI operations and the internal readiness
requeue registered by the tag. The registry adds 32 operations classified in
the change matrix. The whole-surface diff lists changed declarations and
records the before and after values for the 16 modified baseline component schemas.
It also resolves the guideline export references and compares their wire
shape. [Installed REST diff](../inventory/r5-a92-installed-rest-contract.json).
