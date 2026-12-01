# Pulse Lite MCP contracts

The public Pulse Lite MCP listener advertises 19 tools and 8 resources.
The operation names and responsibilities are specified in [PLAN.md](PLAN.md).
Each operation has a Draft 2020-12 input and output schema under
[`contracts/migration`](contracts/migration). The generator derives shared
models from the captured 0.4.3 contracts and records the delta in
[the schema diff](contracts/schema_diff.md). The
[crosswalk](MCP_TOOL_CROSSWALK.csv) traces each of the 290 tools in the
pinned `v0.4.3` baseline to its replacement, retained application surface
or authorized removal.

Run `python -B scripts/lite_plan_contracts.py --check` with the Lite runtime
installed to verify that regeneration reproduces the versioned contracts.

Knowledge Graph consolidation uses the Board-scoped REST session endpoints
under `/api/v1/kg/boards/{board_id}/consolidation/sessions`. Pass the Board and
session IDs in the path after opening a session. Submit node and edge candidates
as `candidate` in the body. Candidate similarity and reconciliation operate on
the authenticated agent's session.
[Consolidation field mappings](inventory/r5-consolidation-field-parity.json).

Board-scoped REST routes also retain native Knowledge Graph ranking,
supersedence, decision history, constraints, alternatives, Bug Learnings,
takedown timelines and grounding. Use `node_type` on the supersedence route
to request a specific native node type.
[Knowledge Graph query mappings](inventory/r5-knowledge-query-field-parity.json).

The cognitive readiness controls, Bug evaluation, reflective queries and
pending-item updates use the retained REST workflows. The optional `board_id`
on Bug evaluation must match the Bug's Board. The human skip and reopen
controls preserve the generation selector and protect technical debt.
[Cognitive workflow field mappings](inventory/r5-kg-cognitive-field-parity.json).

Use the assigned-agent REST query routes for native Cypher, language search
with source-update filters, and cross-Board digest search. The public
`pulse_knowledge_search` operation provides the Lite knowledge view.
[Native query field mappings](inventory/r5-kg-native-query-field-parity.json).

An active agent can read or update its own profile at
`/api/v1/me/agent-profile` using its local bearer key. Send PATCH with
`description`, `objective` or both. Omit a field or pass null to leave its
value unchanged. Send an empty string to clear it. Board activity and
mentions use the assigned Board's REST endpoints.
[Agent profile, mentions and activity mappings](inventory/r5-agent-activity-field-parity.json).

An agent assigned to a Board can read its analytics at
`GET /api/v1/boards/{board_id}/analytics/metrics`. Omit `metric_type` for the
Board overview. Use `from_date` and `to_date` to filter the native metric
projections. Topic archive and restore, Story conversion, answered Q&A
copy, snapshot history and Board membership use their existing REST routes.
[Collaboration and Analytics mappings](inventory/r5-collaboration-analytics-field-parity.json).

Use the Ideation and Refinement quality assessment routes to submit ambiguity
findings and proposed questions. To replay a Project structure batch or
reorder through the structured entity REST route, use `__collection__` as
the path ID and send the original version, revision, payload and
idempotency key. An agent assigned to the Board can also remove a single
Business Rule or API Contract, or revoke a Decision by ID.
[Structured Spec mappings](inventory/r5-structured-spec-assessment-field-parity.json).

To submit a Spec validation, use `pulse_transition` with action `validate`.
Place the native submission under `spec_validation`. Take the transition
revision, planning manifest and submission fence from one `pulse_next`
validation-cycle read. The native conclusion appears under
`spec_validation` in the response.
[Execution and quality field mappings](inventory/r5-execution-and-quality-field-parity.json).

The generated baseline differences record field mappings for verified native
REST destinations, including global default-board templates and the complete
Resource Gate summary and N/A lifecycle. Those Resource Gate routes retain
the full evidence used by the compact next-action projection.
[Field-level schema differences](contracts/migration/baseline-schema-diffs.json).

For Architecture copy, use the existing Spec-to-Card REST route with
`profile=summary` for copy metadata or `profile=full` for the full copy
envelope. The summary links to the read operation that loads the stored
design and diagram source. Omitting the query parameter returns the design
array used by the frontend.
[Architecture copy contract](inventory/r5-architecture-copy-rest-verification.json).

The retained Spec architecture endpoints list adopted candidates and
classification decisions by Board and Spec. Pass both `candidate_id` and
`source_digest` to read detail. The classification write accepts the native
batch as its request body and returns the original receipt on exact replay.
The requirement verification read accepts a requirement type and ID together,
with `paths_offset` for its criterion paths.
[Architecture and requirement contracts](inventory/r5-architecture-contract-preservation.json).

The former JSON-LD tool uses `GET /api/v1/kg/boards/{board_id}/export/jsonld`
with an active bearer credential assigned to that Board. The response uses
`application/ld+json` with the native PROV-O vocabulary. Pass `next_cursor`
as `cursor` to continue until `last_page` is true. Each edge travels with
the page of its source node.
[JSON-LD export contract](inventory/r5-kg-jsonld-export-verification.json).

The former related-context tool uses
`GET /api/v1/kg/boards/{board_id}/related-context` with an active bearer
credential assigned to that Board. Pass the native `artifact_id` and optional
`min_confidence`, `max_rows`, `rel_types`, `direction`, `max_depth` and
`graph_layer` filters. Relationship types accept commas or pipes. The response
retains the native context hops and provenance.
[Related context contract](inventory/r5-kg-related-context-verification.json).

The former cognitive readiness evaluation uses
`GET /api/v1/kg/boards/{board_id}/cognitive-readiness/evaluate` with an active
bearer credential assigned to that Board. Pass `source_ref` and optionally
`kg_generation_id`. The endpoint returns the Core verdict for registered and
unregistered references. Task and Test references retain the native advisory
semantics. The route reads the ledger without changing it.
[Cognitive readiness contract](inventory/r5-kg-cognitive-readiness-evaluation.json).

The former contradiction query uses
`GET /api/v1/kg/boards/{board_id}/contradictions`. Pass `node_id` to filter
pairs or leave it empty for the Board. Native `max_rows` takes precedence
over the existing REST `limit`. REST returns the native `pairs` and `count`
in the existing `contradictions` and `total` fields.

`GET /api/v1/kg/schema` returns the public native introspection document.
Passing `board_id` uses the accessible Board. Omitting it returns the static
graph contract without looking up a Board.
[Contradictions and schema contracts](inventory/r5-kg-contradictions-schema-preservation.json).

Learning capture uses the retained Bug routes. Read
`GET /api/v1/bugs/{bug_id}/learning-capture-context` with `board_id` and optional
`candidate_query` for the authenticated scenario choices and current source
digest and policy version. Submit the native request body to
`POST /api/v1/bugs/{bug_id}/learning-captures`. The Bug ID comes from the path.
Exact retries under the same author key return the original receipt.
`GET /api/v1/bugs/{bug_id}/learning-captures` uses the native cursor and limit
for durable history.

`GET /api/v1/kg/{board_id}/cognitive-readiness/items` preserves the native
filters, pagination, verdict and enforcement summary. The Board ID is selected
by the path. Omit the generation or leave it empty to read the latest.
Unreadable diagnostic sources return the bounded
`readiness_source_unavailable` error.
[Learning capture and readiness list contracts](inventory/r5-kg-learning-capture-readiness-list.json).

`GET /api/v1/kg/health/profile` selects a Board with `board_id` and the native
`summary`, `detail` or `full` profile. The summary is the default. The response
preserves operational counts and applies Code Traceability visibility before
projection. The dashboard continues to use `GET /api/v1/kg/health`.

`GET /api/v1/kg/health-readiness` uses `board_id` and the `summary` or `full`
profile. The legacy selector produces the summary. Both profiles show
separate technical signals. The Board snapshot leaves artifact completion to
its own gates.
[Health profile contracts](inventory/r5-kg-health-profiles.json).

An assigned agent reads the native cognitive pending page at
`GET /api/v1/kg/boards/{board_id}/cognitive-pending/items`.
Omit the generation to select the latest. The reader applies the status filter
before pagination. The default limit is 100, the maximum is 200, and counts
describe the returned page. `status` takes precedence over `status_filter`.
The dashboard uses its existing generation-wide count at
`GET /api/v1/kg/cognitive-pending`.
[Cognitive pending page contract](inventory/r5-kg-cognitive-pending-list.json).

## Verified read operations

- `pulse_read` resolves a board-scoped entity, Design System catalog item or context and reads versioned
  operational guides. The paginated lineage profile uses the Core lineage
  query. The `dependencies` profile uses the application's lineage overlay
  as a single bounded snapshot and retains edge direction and identity.
- `pulse_list` uses the Core pagination surfaces for board work. Spec
  requirements, criteria, scenarios and decisions require a parent Spec and
  return pages in persisted order. A cursor for a changed collection produces
  a conflict. Project resource pages require a parent entity, use the
  Knowledge Workspace projection and retain provenance and relevance links.

The MCP adapter validates the request before opening a unit of work. It
resolves the credential for the requested board on every HTTP call and
returns structured tool errors for invalid requests, access denials and
changed cursors. Model and transport evidence is in
[`test_lite_mcp_host.py`](tests/test_lite_mcp_host.py) and
[`test_lineage_dependency_graph.py`](tests/test_lineage_dependency_graph.py).

## Project creation

Omit `board_id` from `pulse_project_save` to create a Board. Keep its
`request_id` and the submitted patch for retries. A successful new
creation means the Board and its native graph are available. A retryable
`project_graph_initialization_pending` conflict means the Board was saved
and its graph still needs initialization. Resend the original creation
request to resume and recover the same Board ID.

## Spec precedence

`pulse_relation_save` can add and remove a `precedes` edge between Specs in
the same board. Send the prerequisite as `source` and the dependent Spec as
`target`. Read the dependent Spec with `pulse_read` to obtain its `revision`
and `result.edition`. Send those values as `expected_revision` and
`expected_edition`. Removal requires an audit reason. The result returns the
native relation ID and the dependent Spec's new revision.

Use the same `request_id` with the same arguments to retry an add or remove.
The ledger scopes receipts by board, actor and operation. Native authorization
and conflict checks cover both endpoints. The integration test checks replay,
conflicting arguments, concurrent writers, graph direction and tombstones in
SQLite. See [the persistence test](tests/test_skm_spec_dependency_persistence.py).

## Card authoring and precedence

Use `pulse_card_save` with a board, owning Spec and `card_type` of `task`,
`test` or `bug`. Omit `card_id` to create a Card in `not_started`.
Tests need scenario IDs. Bugs need an origin from the owning Spec, a
severity and the expected and observed behavior. An optional governed
Knowledge selection can attach a reference or snapshot at creation.
On creation, `knowledge_propagation` returns the native selection state,
operation ID, Knowledge revision and assignments. The top-level revision
identifies the Card. Existing creation receipts replay their original shape,
so the new property is optional in the response schema.
Exact retries require current read access to the Card, its original and
current Spec, and the protected diagnostics included in the saved response.
[Card authoring contract](inventory/r5-card-authoring-field-parity.json).

On edit, supply `card_id` and the current `revision` from `pulse_next`
or the previous save as `expected_revision`. Missing fields preserve
their values. An explicit `patch.depends_on` replaces the active Card's
same-board prerequisite list. Send an empty list to clear its edges.
The response includes the native Card and current blocking items.

To change one `precedes` edge, call `pulse_relation_save` with the
prerequisite as `source`, the dependent Card as `target` and the
dependent Card's current `revision` as `expected_revision`. The native
Card dependency guard checks both endpoints and rejects cycles.
Retry the same arguments with the original `request_id` for exact replay.

## Traceability report

Use `pulse_read` with `target_type="traceability"` and
`traceability.view="sdlc"` for the consolidated Board report. You can select
an Ideation, a Spec or both with `traceability.ideation_id` and
`traceability.spec_id`. Compact reports list artifact IDs and counts.
Follow `artifact_drilldown.arguments` or set `include_artifacts=true`
inside `traceability` to load the native artifact and reference detail.

The same operation accepts the native `bugs`, `coverage`, `impact`
and `lineage` query objects inside `traceability`. Read the requested
payload under `result`. On paged queries, send `result.next_cursor` in
the same query. For Bug clusters, pass `result.window.from` and
`result.window.to` as `traceability.date_from` and `traceability.date_to`.
[Legacy mappings and transport evidence](inventory/r5-traceability-report-transport-parity.json).

## Card traceability links

Use `pulse_relation_save` with `relation_type="link_task"` and
`operation="add"`. Set `source.id` to the Card ID and `source.type`
to `card` or the Card's actual type. To attach a Card to a Spec, set
`target.type="spec"` and use the Spec ID as `target.id`.

For a Spec child, pass its parent `spec_id` and the child's ID and type
in `target`. The supported child types are `test_scenario`,
`functional_requirement`, `business_rule`, `decision`,
`technical_requirement`, `api_contract`, `integration_requirement`
and `observability_requirement`.

Read the Spec's current version and edition for `expected_revision` and
`expected_edition`. Use the Card's `pulse_next` revision for
`expected_card_revision`. The response includes the committed Spec and
Card revisions, whether the link changed and the linked Card IDs. Child
links also return native saturation. Functional Requirement coverage
continues to derive from linked Business Rules. Use the original request
ID and body to retry the write.

When a Test Card creation, edit or link exceeds the Board's scenario limit,
`pulse_card_save` and `pulse_relation_save` return `POLICY_BLOCKED` with
`max_scenarios_per_card_exceeded` in `error.details.reason`. The details
carry `facts.provided_count`, `facts.max_scenarios_per_card` and the native
remediation. The rejected request leaves both sides of the link intact.
[Legacy field mappings and transport checks](inventory/r5-task-link-transport-parity.json).

## Knowledge search

`pulse_knowledge_search` accepts a `query` of up to 2,000 characters.
With a `board_id` or a Board `scope`, it searches up to 100 ranked hits in
the board's canonical graph using the native query policy. Without either,
it searches the global discovery index for matching canonical digests in
boards the credential can read.

An Ideation, Refinement, Spec or Card `scope` searches the native effective
Knowledge, architecture and mockup collections by title and available text.
Pass a `board_id` to bind the entity to that board, or omit it to resolve
the board from the entity and recheck the credential there.

Each hit includes its board, source, bounded excerpt and revision. Resource
hits carry the effective scope and the native revision when available.
Graph hits and unstamped resources carry a content fingerprint. A cursor
is valid for the same query, scope and result revisions.

## Knowledge detail

Use `pulse_read` with `target_type: "resource"`, `profile: "knowledge"`,
the Knowledge ID as `target_id` and `scope_ref` naming the Ideation,
Refinement, Spec or Card. Set `scope_ref.type` to `card` for Task, Test
and Bug items. The result includes the body, MIME type, content hash and
governance. For an effective Spec or Card item, it also carries any native
source and assignment metadata. The response includes `profile: "knowledge"`
and a revision identifying the returned projection.
[Field mappings and transport evidence](inventory/r5-knowledge-detail-transport-parity.json).

## Knowledge lists and Card assignments

Call `pulse_list` with `entity_type: "resource"` and `projection: "native"`.
Set `filter.parent_type` to `ideation`, `refinement`, `spec` or `card`
and pass the parent ID as `filter.parent_id`. Optionally set `filter.mime_type`
for an exact match. The page carries native Knowledge metadata, governance,
the exact filtered count, and a cursor tied to the credential and collection
revision. Repeat the filter and limit with that cursor. Use `offset` to start
at a numeric position, and the Knowledge detail profile to read a body.

Use the native Card REST paths for selection management. The Card's
`knowledge-assignments` route supports GET and PUT. Its `drop` and
`refresh` subpaths support POST. All three writes use the native request
with the idempotency key and expected revision.
[Field mappings and transport evidence](inventory/r5-knowledge-list-and-assignments-transport-parity.json).

## Knowledge proposals

Use `pulse_knowledge_propose` with a board, `scope_ref`, a title and body,
at least one source reference and a stable `request_id`. You can cite an
entity, an effective resource, a Spec decision or a canonical graph node
in the board. Copy the source's `revision` when you want the tool to detect
a change since you reviewed it. A resource or decision can carry its own
`scope_ref`. When omitted, the writer uses the proposal's scope.

The writer verifies the citations and records their current revisions.
For a global search hit it records the cited digest revision alongside
the verified canonical graph revision.
If you include `supersedes`, list the IDs of sources the proposal would
replace. An accepted submission returns a proposal ID, revision 1 and
status `pending`. Read it again using `pulse_read` with
`target_type: "knowledge_proposal"` and its ID. The original request
ID and body replay the same response.
Other readers need access to the scope and cited sources.

## Corrective Bugs

To add a `corrects` relation, send the Bug as `source` and its native origin
Card as `target`. Use the Bug guide's `revision` as `expected_revision`.
`criterion_ids` and `scenario_ids` identify pending work to take on. For that
assignment, the Bug needs a criterion of its own and both endpoints need to
be in the same Spec in progress. The operation checks authority at both Cards
when assigning work or removing a link.

A delegated implementation criterion has one effective owner. Its authored
Card link remains in the Spec. An existing corrective link must release its
claim before another Bug can take it on. A shared scenario contributes a single result
to the Spec and to each relevant Card's guide. `pulse_next` on the original
Card includes the active `related_bug`. The source-lineage path includes the
relation ID.

Removal requires a reason. The write keeps the link history and refuses to
detach a currently completed delegated implementation criterion. Both
operations preserve Card status. Retry the same request ID and body to recover
the committed response.

## Progress and next actions

`pulse_next` returns the current target lifecycle, native transition
previews, effective board policy, versioned guide references and paginated
pending items. Implementation and validation use separate denominators.
A Spec counts a shared scenario once. A Card counts the scenarios linked to
it and the criteria it owns. A zero denominator returns `unknown`.
The guide recommends up to three distinct next actions. When the native
preview and current scope allow Done, `transition:done` comes first.
Advisory work stays visible in the pending list.

To report progress, pass the Card guide's `revision` as `expected_revision`
and its `spec_revision` as `expected_spec_revision`. A scenario patch also
supplies the Spec revision that was used to validate it as
`validated_revision`. The report stores result patches and optional metadata
and returns the updated guide in the same transaction. A shared scenario
write advances the revisions of its linked active Cards. Repeat the same
request body and `request_id` to recover the original response.

The Card retains its lifecycle state. A completed Card can receive the first
result of a scenario whose creation history follows the Card's completion.
Semantic changes invalidate prior scenario results. Editorial changes and
unrelated scope additions preserve results for the affected scope.

The completion guide and native Done transition evaluate current scope
results under the same board policy. Blocking delivery policy requires
current results. Advisory delivery policy keeps its pending items visible.
A configured task validation gate still requires current passing scenarios,
and a blocking missing-link policy still enforces structure. The Card guide's
revision combines its native version with progress changes. Progress reports
and corrective links preserve the separate guideline subject version.

The existing Delivery panel offers a native transition using recorded
progress. Operators can still submit a detailed execution report. The board
impact evidence policy applies when it requires an execution report.

## Lifecycle transitions

`pulse_transition` takes a Board and an entity reference for a Story,
Ideation, Refinement, Spec, Task, Test or Bug. Use the entity guide's
`transition_revision` as `expected_revision`. Each move changes that
revision, including when a pair of moves returns the entity to its
original state. Use the existing `revision` for authoring and progress.

The action names follow the Lite lifecycle. For example, `evaluate`
sends a Draft Spec to review and `block` sends an active Card to On Hold.
Use `cancel` with a reason. The active state and Card type determine
which actions are available. A Card's `validate` and `complete` actions
accept the native execution report fields when a Board policy needs them.

`start` can move a Spec from Review to execution after the native
planning, Checklist, architecture, evaluation and dependency checks.
When the board requires Spec Validation, call `validate` from Review with
the native `spec_validation` payload. Use the latest planning manifest,
edition, technical version and validation head from the Spec's validation
cycle. The response includes the native assessment conclusion. A failed
assessment retains Review and advances the validation head. After a
successful assessment and planning checks, call `start` from Validated.
The `approve` action is available for optional approval.

One transaction records the native move, lifecycle history and request
receipt. The response gives the new state, the next transition revision
and any visible gates. Repeat an identical request with the same
`request_id` to recover its response, including after a later move.

If you have the original native Spec Validation submission but its Lite
`request_id` is unavailable, read the current `transition_revision` first.
Send a new outer `request_id` with that revision and the original
`spec_validation` object, including its original fences and
`idempotency_key`. For a changed submission, use a new validation key.
Reusing the validation key with changed contents returns a non-retryable
`CONFLICT`.

Use the native REST `/move` route to pass a destination status explicitly,
reposition a Card, or send a partial execution report. The route uses the
current lifecycle registry. To record Ideation scope scores and their
justifications, call `POST /api/v1/ideations/{ideation_id}/evaluate`.
This updates the assessment while the Ideation is evaluating. The
`pulse_transition` action `evaluate` enters that state.
[Field mappings and transport evidence](inventory/r5-lifecycle-transition-transport-parity.json).

## Validation cycle and history

For an active Spec, pass `validation_cycle: {}` to `pulse_next` to include
the native manifest, submission fence and current result when authorized.
Inside `validation_cycle`, set `include_planning: true` for readiness and
`include_previous: true` to page previous results with `offset` and `limit`.
Pass `planning_manifest` as `spec_validation.expected_planning_manifest`.
Copy the fence's edition and head revision. Its `expected_subject_version`
becomes `expected_spec_version`. Use `transition_revision` as the outer
`expected_revision`.

For a Task, Test or Bug, pass its `validation_id` to `pulse_next` to include
the public review record in `task_validation`. Native REST retains detailed
and historical reads, including archived records. Submit Task reviews
through `POST /api/v1/cards/{card_id}/validate` and read review history through
`GET /api/v1/cards/{card_id}/validations`. Spec validation history is available
through `GET /api/v1/specs/{spec_id}/validations`.
[Field mappings and transport evidence](inventory/r5-validation-transport-parity.json).

## Requirement Lint and quality receipts

Read the Spec's edition, revision and ruleset digest through
`GET /api/v1/specs/{spec_id}/requirement-lint/preflight`. Submit external
Lint evidence through `POST /api/v1/specs/{spec_id}/requirement-lint` or
`POST /api/v1/specs/{spec_id}/quality-assessments`. Both accept the
legacy optional `assessment.evaluated_rule_count`. Omit the count to use
the capacity derived from the Spec's requirements. Omit `assessment.findings`
if the legacy call used `null`. Reuse the original idempotency key and payload
for retries.

Inspect the preserved receipt through
`GET /api/v1/quality-assessment-receipts/{receipt_id}` or page its findings
through `/findings`. The Ideation ambiguity exception uses the human
`PATCH /api/v1/ideations/{ideation_id}/ambiguity-gate-skip` control, with
the current edition and version and an audit reason. The local service
reports publishing health at `GET /api/v1/metrics/publish-health`.
[Field mappings and transport evidence](inventory/r5-quality-and-publish-health-transport-parity.json).

## Scenario evidence and Bug allocation repair

Use `POST /api/v1/specs/{spec_id}/scenarios/{scenario_id}/evidence/execute`
to select an installed `manifest_ref`, a local `replay` JSON string, or
both `runner_ref` and `revision`. The replay uses the native bounded local
GET steps and binds them to the selected scenario. Use
`POST /api/v1/specs/{spec_id}/scenarios/{scenario_id}/evidence/reports`
to authenticate an authored verification report.

Publish issued evidence through
`PATCH /api/v1/specs/{spec_id}/scenarios/{scenario_id}/status` with the
returned `evidence` object. The existing publication gates apply.
`pulse_report_progress` records Card-scoped declared outcomes and returns
the updated progress guide.

Preview a Bug allocation repair through
`GET /api/v1/boards/{board_id}/specs/{spec_id}/bugs/{bug_id}/allocation-repair`.
POST to the same path with the selected link IDs, the preview's Spec
version and scope digest, and an idempotency key.
[Field mappings and transport evidence](inventory/r5-scenario-and-bug-repair-transport-parity.json).

## Board blockers

Pass `target_type: "board"`, set `target_id` to the Board ID and add
`board_blockers: {}` to `pulse_next` for the native triage report. Set
`board_blockers.stale_hours` to change the default of 72 hours and use
`board_blockers.filter_type` to select a category. The report includes the
counts, affected entities and evidence permitted by Board access.
The REST endpoint uses the same filters and projection. The progress guide
continues to return its own pending items and cursor.
[Field mappings and transport evidence](inventory/r5-board-blockers-transport-parity.json).

## Spec decomposition evaluations

Use `pulse_read` with `target_type: "spec"`, the Spec ID as `target_id`
and `profile: "evaluations"`. Supply `evaluation_id` for the original
record, or use the native `view`, `offset` and `limit` page selectors.
The page defaults to `all`, offset zero and 25 records. It includes the
native counts and distinguishes current and previous editions.

Pass that read's `revision` as `expected_revision` to `pulse_transition`
with a Spec `entity_ref` and `request_id`. Use `action: "submit_evaluation"`
with the native `evaluation` input, or `action: "delete_evaluation"` with
the `evaluation_id` of a record you authored. The response provides the
updated evaluation revision and the current Spec state. An identical retry
returns the original response when the caller can still read the Spec and
its evaluations. Lifecycle receipts also check current target visibility.
Spec validation receipts require access to the validation record. Use
`pulse_next` for the current lifecycle gates.
[Field mappings and transport evidence](inventory/r5-spec-evaluation-transport-parity.json).

## Planning context

Use `pulse_read` with `profile: "context"` and an Ideation, Refinement or
Spec reference. Select `summary`, `detail` or `full` in `context.profile`.
The native default is `full` for Ideations and Refinements and `summary`
for Specs. The `context` object also accepts the native Knowledge, mockup,
Q&A and architecture include flags. Specs accept `include_superseded`.

The result contains the native projection and the outer `revision` identifies
that returned view. Use the entity's lifecycle revision for a transition.
An unavailable Spec Checklist binding is reported in `gate_readiness`
alongside the planning content.
[Field mappings and transport evidence](inventory/r5-planning-context-transport-parity.json).

## Card context

Use `pulse_read` with `target_type: "card"`, the Card ID as `target_id`,
and `profile: "context"` for a Task, Test or Bug. The default native
projection is `summary`. Supply `context.profile` for `detail` or `full`.
`context.context_scope: "gate"` requires `context.profile: "full"` and
returns the bounded readiness view and content manifest. The native include
flags and `include_superseded` go in `context`.

The response uses a single read snapshot for Card details, its Spec and the
native gate inputs. The returned `revision` identifies the view. Use the
separate lifecycle revision for a transition.
[Field mappings and transport evidence](inventory/r5-card-context-transport-parity.json).

## Boards available to the credential

Call `pulse_list` with `{"entity_type":"board","projection":"native"}`
to discover the Boards granted to your MCP credential in the local realm.
The result includes `agent_id`, `agent_name` and the exact `total_hint`.
Each item contains the Board ID, name and description. Boards are ordered by
name and then ID. The default limit is 25 and the maximum is 100. Use
`offset` or follow `next_cursor` with the same credential and limit.
[Field mappings and transport evidence](inventory/r5-board-directory-transport-parity.json).

## Board overview

Use `pulse_read` with `target_type: "board"` and `profile: "overview"`
for Board settings, counts and the effective Design System, including
the pinned and catalog versions. Counts include archived Cards and all
member agents. Ideation and Spec counts cover unarchived records.

Pass `include` as an array of `ideations`, `specs`, `cards` or `agents` to
request those collections. Each uses the supplied `offset` and `limit`,
with a default limit of 25 and maximum of 100. Follow
`collection_page.next_offset` or request a single collection to page it
independently. Cards are ordered by ID. The other collections use native
timestamp ordering with ID tie breaks.
[Field mappings and transport evidence](inventory/r5-board-overview-transport-parity.json).

## Board entity lists

Use `pulse_list` with `projection: "native"` for `spec`, `ideation`,
`refinement`, `story` or `topic`. Use `filter.parent_id` for the required
Ideation ID on a Refinement list or the optional Topic ID on a Story list.
Filters are specific to the entity. Spec accepts status, labels and assignee.
Ideation and Refinement accept status, labels and pending derivation. Story
accepts status and linked or converted flags. Each supports archive selection.

`board_page` includes the overall and filtered counts. The default page size
is 100, with a maximum of 200. Page with integer `offset` or the returned
`next_cursor`. Derived counts come from the same Board-scoped read.
[Field mappings and transport evidence](inventory/r5-board-entity-list-transport-parity.json).

## Spec detail

Use `pulse_read` with `target_type: "spec"`, `profile: "detail"` and the Spec ID.
The result includes the native requirement families, scenarios, decisions,
project structure, compact derived Cards and effective coverage policy.
The revision tracks the returned projection, including Board policy changes.
The typed `full` profile returns the stored execution contract or `null`
for historical Specs where it is absent.
[Field mappings and transport evidence](inventory/r5-spec-detail-transport-parity.json).

## Card detail and status list

Use `pulse_read` with `target_type: "card"`, `profile: "detail"` and the
Card ID as `target_id` for the compact native detail, including attachment
metadata, questions, answers, comments and cancellation attribution.

Use `pulse_list` with `entity_type: "card"` and `projection: "native"` to
list Tasks, Tests and Bugs on one Board. The optional `filter` accepts
`status`, `parent_id` (Spec ID), `priority`, `assignee_id` and
`include_archived`. The `open` status covers active states. By default
archives are excluded and pages contain up to 50 entries. Use an integer
`limit` up to 200 and either `offset` or the returned `next_cursor`.
`card_page` contains the native overall and filtered totals and page bounds.
[Field mappings and transport evidence](inventory/r5-card-read-transport-parity.json).

## Allowed transitions

Use `pulse_read` with `profile: "allowed_transitions"` and a `target_type` of
`story`, `ideation`, `refinement`, `spec`, `card` or `test_scenario`. Supply
`target_id` for an entity-scoped preview, or `current_status` for the registry
edges from that state. When both are supplied, the stored entity status takes
precedence. A status-only preview reports `policy_subject_required` on
applicable edges. Entity-scoped results expose Policy Compliance detail
according to the credential's assessment-read permission. Use the
`transition_revision` from `pulse_next` when submitting a transition.
[Field mappings and transport evidence](inventory/r5-allowed-transitions-transport-parity.json).

## Planning history and snapshots

Use `pulse_read` with `profile: "history"`, a planning entity ID as
`target_id`, and `target_type` of `ideation`, `refinement` or `spec`.
The default page is 30 entries. Supply integer `limit` and `offset` to read
a different page. The result includes ordered field changes, author, time,
version, the exact total and `next_offset`. The response revision identifies
the page returned.

The app and REST API serve the immutable Ideation and Refinement snapshots
by entity ID and version via their `/snapshots/{version}` routes.
[Field mappings and transport evidence](inventory/r5-planning-history-transport-parity.json).

## Native Spec collections

Use `pulse_list` with `projection: "native"` and the Spec ID in
`filter.parent_id`. For `entity_type: "requirement"`, choose
`filter.kind` from `business_rule`, `api_contract`, `integration` and
`observability`. The default lists active entries. Use
`filter.include_inactive: true` for all statuses. Each entry carries the
native projection in `detail`, including resolved and unresolved links.

With `entity_type: "scenario"`, filter by `status`, `scenario_type` and
`linked` inside `filter`. Supply either `offset` or `cursor` for a page.
The native scenario page defaults to 50 entries and accepts up to 200.
`scenario_coverage` reports the authored links and summary for the entire
Spec. Use `pulse_next` for current validation progress.
[Field mappings and transport evidence](inventory/r5-spec-collection-transport-parity.json).

## Discovery authoring

`pulse_discovery_save` creates or partially updates a Story, Ideation or
Refinement through the native authoring commands. List a board's active
topics with `pulse_list` and `entity_type: "topic"` to select the Story's
required `topic_id`. A new Refinement requires a completed Ideation and
the native delivery context. When it is created, `resource_propagation`
reports the native copy and reference outcomes, including counts, source and
target IDs, and selected and resulting architecture IDs. Use the existing
lifecycle actions to advance or revise the work.

Link a Ready Story to an editable Ideation with `pulse_relation_save`
and `relation_type: "feeds_ideation"`. Supply the Story's current
transition revision. The native command converts the Story and records
its durable origin link.

For edits, pass the saved result's `revision` or the current
`pulse_next.transition_revision` as `expected_revision`. The token
accounts for metadata-only updates as well as native content versions
and lifecycle changes. Patches preserve omitted fields and may clear
fields supported by the native editor. The response includes the full
entity and its direct source and derivation edges. Repeat the same body
and `request_id` for exact replay.

## Questions and discussion

Use `pulse_message_post` with `message_type: "question"` on an
Ideation, Refinement, Spec or Card. The same author can answer using
`message_type: "answer"`, the question ID as `reply_to` and the current
thread revision as `expected_revision`. Planning questions and answers
use the native Draft rules, and open questions still gate evaluation.

On a Card, `comment` posts text and `choice` creates a native discussion
poll. On an Ideation, Refinement or Spec, `choice` creates a Q&A item.
Use `choice_mode` for `choice` or `multi_choice`. Planning Q&A also
accepts `single_choice`. One option is enough to create a choice.
Send the chosen option IDs in `selected` and set
`reply_kind: "choice_comment"` when answering a Card poll.
Plain Card comments and Card Q&A use separate threads.

Read the thread with `pulse_read`, the subject reference, and
`profile: "questions"` or `profile: "discussion"`. Use
`target_type: "card"` with a Card ID, or pass its concrete type.
For planning Q&A, `qa_filter` accepts `asked_by` and the answer state
`answered`, `unanswered` or `open`. Continue with the same filter and
the returned cursor. The revision represents the whole thread.
Read one poll by its comment ID with `target_type: "choice_comment"` and
`profile: "choice_responses"`. It returns the poll, response count,
Card reference and current discussion revision.

To edit or delete
your own Card comment, use `comment_edit` or `comment_delete` as
`message_type`, with `comment_id` and the current `expected_revision`.
An edit takes `body` and returns the saved record. A deletion returns
`deleted_comment_id`. Both return the new `thread_revision`. Retry an
identical mutation with its original `request_id` for exact replay. Replay
requires current read access to the parent and its question or discussion
thread. The original caller can recover a receipt with read-only access.
[Conversation field mappings](contracts/schema_diff.md#questions-and-discussion).

## Architecture and mockup resources

Use `pulse_resource_save` with `resource_type=diagram` or
`resource_type=mockup` and the source entity in `scope_ref`. A design can
start with `content: []` and a screen can start with `content: ""`. Mockup
saves report the native `design_system_gate`, including advisory warnings.
For a blocking outcome, the typed error includes the required Design System
details.

To read a parent's stored screens, use `pulse_list` with
`entity_type=resource`, `projection=native` and
`filter.resource_type=mockup`. Provide `filter.parent_type` and
`filter.parent_id`. Use `filter.screen_type` to filter and
`filter.include_content=true` to include HTML. Pass `offset` and `limit`
for the next page. The response reports the applied window in `mockup_page`.
[Architecture and mockup field mappings](contracts/schema_diff.md#architecture-and-screen-mockups).

## Spec authoring

Use `pulse_spec_save` to create a Draft with an explicit delivery context
or a completed Refinement whose snapshot supplies that context. The native
writer preserves the parent relationship and propagates eligible resources.
Effective Knowledge from the completed Refinement or its eligible ancestor
is inherited as a versioned snapshot. The `resource_propagation` result
reports the effective source and counts for Knowledge, mockups and architecture
when the Spec is created from a Refinement.
Use `request_id` for exact replay and the current Spec version as
`expected_revision` for partial edits. The response includes the saved
Spec and the native validation summary from the same transaction. The
permission-scoped link diagnostic is available in `spec.missing_link_context`.
Exact retries require current read access to the Spec, its recorded sources
and any protected information in the saved response. An authorized retry
returns the saved revision after later edits.

Replacing scenarios or mockups requires the corresponding
`expected_scenario_snapshot` or `expected_mockup_snapshot` from the same
read. Use `[]` for an explicit empty collection. The execution-stage
scenario append still follows the native rule for preserving authored
scenarios and their results. New Card links must point to active Cards
of the same Spec. Use the native Project Structure editor for changes
to an existing project tree.

## Spec child authoring

The criterion, scenario, requirement and decision save operations take the
current Spec `revision` as `expected_revision` for creation and updates.
Omit the child ID to create and pass it to update. Updates apply only the
supplied fields, and the existing Draft rule governs changes to authored
items. A new criterion or Draft scenario can be appended to a Spec in progress.

Use `pulse_requirement_save` with a `spec_id` and a supported kind. The six
values are `functional`, `technical`, `business_rule`, `api_contract`,
`integration` and `observability`. Native validation checks typed fields
and references. Explicit Card links require Cards from the same Spec.
Structured requirement receipts include native `saturation`. An API
Contract edit also returns `changed_fields`. The retained Spec child
REST routes accept the full API Contract command, including lifecycle
actions, impact acknowledgement and Card links.

Use `pulse_decision_save` with a Spec `scope_ref`. To supersede an active
decision, create a successor with its ID in `patch.supersedes_decision_id`.
The writer requires supersession permission, retains the predecessor with
status `superseded` and returns its ID in `supersedes`.
`decisions_total` includes superseded decisions.

Criterion patches use the native `linked_task_ids`, `requirement_links` and
`verification_profile` fields. Each requirement link identifies its type
and ID in the same Spec. A new scenario can cite existing criterion IDs and
link to active Cards of that Spec. Scenario body edits use the native
`clear` list for `notes`, `linked_criteria` or `verification_method`.
A scenario create returns `saturation`. An edit returns `updated_fields`
and `evidence_invalidated` from the native writer. These diagnostics are
optional in the published schemas so clients can still replay earlier receipts.
[Spec child field mappings](contracts/schema_diff.md#spec-child-authoring).

Retry with the same body and `request_id` to recover the exact response.
The change, its history and the receipt commit together after successful
response validation.

An exact retry of progress, a corrective relation, a structured Spec child
or a resource save can recover its committed response after the target is
archived. The requester still needs current Board, target and operation
permissions. A fresh write against archived work returns `NOT_FOUND`.

An exact progress retry can also recover the saved response after a Card
is detached or moved to another Spec on the same Board. Access to the
original Spec is still required. An unlinked Card needs a Spec before a new
progress report can be submitted.

The wheel ships all 38 schema files. The public listener exposes 19 tools
and eight operational guides. The
[acceptance report](ACCEPTANCE_REPORT.md) tracks the remaining integration
and operational validation.

## Retirement and restoration

Use `pulse_retire` for reversible withdrawal. `archive` and `retire`
archive a Story or an Ideation, Refinement or Spec tree. Tree operations
include the native descendant cascade. For Cards, `retire` uses the
native cancellation transition. Use `cancel` for any supported native
cancellation and include a reason.

`restore` restores archived Stories and planning trees, or reopens
cancelled work where its native lifecycle allows it. An active planning
root can restore descendants that are still archived. For a cancelled root,
use the archive-only REST restoration when you need to preserve its lifecycle.
Restore an archived Card through its parent Spec. Supply the current `expected_revision`
and a `request_id`. Read with `pulse_read` using `profile: "lifecycle"`
to get the revision even when the target is archived. Active targets
also expose this token as `pulse_next.transition_revision`.

The write returns lifecycle status, archive state, updated revision and
references for the entities changed. Archive operations and archive
restorations record the optional reason. Reopening cancelled work uses
the native reopen command and adds the optional reason to its activity history.
Exact retries return the original receipt while the caller can still read
the target, including an archived root.

The legacy permanent deletes for Cards, Ideations, Refinements, Specs,
their planning Knowledge entries and Card attachments use the native REST
paths. A successful delete returns HTTP 204. The attachment path includes
its Board and Card. The Knowledge path includes its planning parent.

For the old attachment list, use `pulse_read` with the Card subtype,
the Card ID as `target_id` and `profile: "full"`. Read the `attachments`
array in the result. The same array is in the native REST Card detail.
[Field mappings and transport evidence](inventory/r5-native-deletion-transport-parity.json).
