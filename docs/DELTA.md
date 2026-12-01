# Pulse Lite R5 delta

The baseline is the two pinned upstream 0.4.3 tags in
[BASELINE_LOCK.md](../BASELINE_LOCK.md). The authorized deltas come from
[PLAN.md](../PLAN.md) and the generated [change matrix](../CHANGE_MATRIX.csv).

| Surface | Upstream | R5 evidence |
|---|---|---|
| Frontend | Community source and packaged assets | Baseline build and preservation captures in [UI_PRESERVATION_REPORT.md](../UI_PRESERVATION_REPORT.md). |
| MCP | The pinned v0.4.3 catalog contains 290 tools and 54 resources. | The public Lite endpoint lists 19 tools and eight resources. See [MCP_CONTRACTS.md](../MCP_CONTRACTS.md) and the [baseline crosswalk](../MCP_TOOL_CROSSWALK.csv). |
| REST | Registered routes, request/response schemas and frontend references | [api_routes.csv](../inventory/api_routes.csv) and [baseline-openapi.json](../inventory/baseline-openapi.json). |
| Board policy | Typed settings and gate decision contracts | [GATE_MATRIX.csv](../GATE_MATRIX.csv) and source references. |

The A04 file index records each changed path, its tagged and current Git
blobs, the change authority and the corresponding scope reviews.
[File-level before-and-after index](../inventory/a04-file-review-index.csv).

Commit `4fa92deaab6a26c95fd3f823a4c8dd4f2720eed1` imports the full Core Git
history and copies its tree under `upstream/core`. All 5,338 input blobs
matched at the transplant commit, including Git file modes. See
[blob verification](../inventory/transplant-blob-coverage.json).

The exact transplant and a pristine checkout of the two tags returned equal
health, HTML and normalized OpenAPI documents, and equal public MCP
initialization, tools and resources. Both servers used new local stores.
See [runtime comparison](../inventory/transplant-runtime-comparison.json).
This establishes the integration checkpoint before the distribution and
behavior changes.

## Local wheel and startup

`src/core` and `src/pulse_lite` now ship in one wheel. The mechanical
namespace changes are recorded in [module-relocation.csv](../inventory/module-relocation.csv).
The installed wheel retained the baseline's OpenAPI, including the 12
component IDs whose names otherwise changed with their module names.
The packaged SPA, API and MCP ran outside the checkout without Node on the
runtime path.

From the checkout, `uv run --locked python scripts/run_kg_tick_once.py`
runs the native daily Knowledge Graph tick once. It uses the same `DATA_DIR`
as `pulse-lite serve` and requires an initialized Lite database. It holds
the serving lock until the tick finishes and releases its graph and database
handles. The command prints the persisted tick ID and board results.

CI installs and tests the monorepo from one checkout. The separate Python
jobs retain both test trees, and the build job qualifies the frontend,
wheel and image independently. The tag workflow checks one project
version and creates one Lite wheel. Its container gate consumes the
bootstrap key once and checks the same MCP schemas as the installed-wheel
smoke. Before starting the installed CLI, CI and release verify the wheel's
complete runtime payload against the exact build tree, validate its
`RECORD`, and compare the installed files and import origins in the isolated
environment. That environment must contain the Lite distribution without
separately installed Community and Core distributions. The image keeps
the existing health, log, scan, attestation and signature gates under the
Lite image name. The installed paired-runtime matrix is tracked separately
in the [acceptance report](../ACCEPTANCE_REPORT.md).

The unified lock retains the tagged runtime versions, platform markers and
distribution hashes. It adds MiniRacer for Mermaid. The required container
smoke uses explicit Bash so the summary pipeline propagates the test exit
status. [Offline exports and shell replay](../inventory/r5-release-config-verification.json).

The installed Global Discovery recovery suite uses one Lite wheel and an
explicit Grafx artifact. It verifies the installation against the release
payload, then tests the public MCP catalog and native recovery in disposable
homes. Set `OKTO_E2E_GRAFX_WHEEL` for a frozen Grafx wheel or
`OKTO_E2E_GRAFX_REPO` to build it from an explicit checkout. To reuse a
qualified Lite wheel, point `OKTO_E2E_FINAL_WHEEL_DIR` at its directory and
provide `OKTO_E2E_FINAL_LITE_WHEEL_SHA256` and
`OKTO_E2E_FINAL_GRAFX_WHEEL_SHA256` with the two artifact digests.

F16 scans `src/core` and `src/pulse_lite` in the monorepo. Its F14 audit
compares the single distribution's manifest, lock and optional wheel
while requiring each direct import to belong to its source package.
The historical paired audit remains available for the original layout.
The Core matrix now reads Lite package metadata and distinguishes edition
declarations in that distribution from direct imports in Core. The F16
audit passes with zero private-access findings and zero transitional
allowances. CI and release run it against the installed wheel and
verify the README projection.
Knowledge search and proposal citation checks use the existing application
graph boundary and its typed runtime ports.
[Source audit evidence](../inventory/r5-removal-release-verification.json).

The Docker wheel stage includes `contracts/migration` so Linux builds package
the same MCP contracts. The liveness probe allows 240 seconds for cold init
and startup, and the release poll allows 300 seconds. The fresh image passed
the UI, REST, MCP and one-time credential checks using a disposable store.
[Container runtime evidence](../inventory/r5-docker-runtime-verification.json).

The new CLI defaults to `~/.pulse-lite` and accepts `--home` on `init` and
`serve`. It claims the store under the existing process lock and verifies
that its storage paths stay inside the selected home. An unmarked SQLite
fixture was refused and its bytes stayed unchanged. Initialization, restart
and SQLite backup passed the [installed wheel smoke](../inventory/local-wheel-smoke.json).

The Lite preflight refuses shared SQLite files even when the selected home
has an ownership marker. The check covers the database and its WAL, SHM and
rollback journal. The installed CLI returned `STORE_INCOMPATIBLE` from
`init`, `serve` and `storage backup` for all four linked-file fixtures.
The fixture paths, bytes and original database rows stayed unchanged.
[Runtime and storage evidence](../inventory/r5-runtime-storage-architecture-qualification.json).

The explicit 407 → 408 copy uses the frozen format 408 contract. Its 1,043
SQLite definitions and digest match the pristine Community `v0.4.3` tag and
the R5 transplant. The conversion validates the output before publishing
it and verifies the source stays unchanged.

Format 409 adds the Lite result heads and immutable board-scoped mutation
receipts. `pulse-lite storage upgrade-copy` converts an exact 408 source into a
new 409 file. It compares every predecessor schema definition and table
fingerprint and checks the source bytes before publishing the verified copy.
The legacy delivery evidence ledger keeps its original shape and semantics.

The installed and restored format 411 files have all 1,043 original SQLite
definitions and 15 additive objects across formats 409, 410 and 411. The
verification exercised each explicit copy upgrade, compared the complete
schema and predecessor table fingerprints, and measured unchanged source
bytes. The installed CLI refused a disposable copy of the original format
408 home, which still contained only the untouched database.
[SQLite schema and copy-upgrade evidence](../inventory/r5-installed-sqlite-preservation.json).

The wheel also matched the baseline's 97 Grafx board tables and 11 Global
Discovery tables, including their embedding-space definitions and logical
recovery contracts. Both restored board catalogs match the backup source.
The explicit `init` fixture's Global Discovery graph required a checkpoint
on the disposable copy before the read-only comparison.
[Grafx catalog evidence](../inventory/r5-installed-grafx-preservation.json).

`pulse-lite storage restore-copy` verifies a full backup's files and current
SQLite schema before publishing a new home. It resolves registered
attachments from the captured board and upload layout and writes their new
paths into the copied database. [Installed restore evidence](../inventory/lite-restore-wheel-smoke.json).

## Recorded delivery progress

The tagged Delivery views read the original proof and readiness projections.
R5 adds a read-only `GET /api/v1/boards/{board_id}/specs/{spec_id}/scope-progress`
with an optional `card_id`. The route uses the same active scope, result heads
and blocking policy as `pulse_next`. Its response includes separate
implementation and validation counts, a Spec revision, the Card progress
revision when scoped to a Card, and paginated criterion and scenario states.
A cursor is bound to the current snapshot. A changed result or authored
scope invalidates it. The comparison uses the same code in MCP and REST.

Spec Coverage → Implementation and the Card Delivery tab show the recorded
progress alongside the original delivery proof. A zero denominator renders
as `Unknown` with its zero count. The original readiness contracts,
navigation, evidence and history remain available through their existing
endpoints and panels.
[Installed OpenAPI comparison](../inventory/r5-scope-progress-openapi-diff.json).

Delivery Intelligence → Recorded scope progress opens the Board projection.
The Board REST route and `pulse_next` for a Board share the same snapshot
revision and sum completed criteria and passed scenarios over their own
denominators. Archived and cancelled Specs are excluded. Each row shows the
Spec revision and blocking count and opens the criterion and scenario details.
The dashboard loads this projection when the section is opened.
[Installed Board contract comparison](../inventory/r5-board-scope-progress-openapi-diff.json).

Authenticated outcomes accepted by the native scenario writer also feed the
shared Card, Spec and Board progress projection. The reader uses the
operational result from the current Spec edition and requires the authored
scenario digest to match. The newer persisted outcome takes precedence when
both the native writer and a Lite report recorded a result for that digest.
A tie retains the existing declared result. Native publication advances
the linked Card progress revisions in the same transaction, including Bugs
with active corrective scenario links.

Direct Bug regression checks use the same current observation. Signed
reports use the authenticated observation time for the post-Bug requirement.
The projection marks invalidated native history as stale and an
inconclusive current observation as blocked. Prior generations and
editions remain available through native history.
[Native scenario progress verification](../inventory/r5-native-scenario-scope-progress-verification.json).

The status endpoint now accepts the authenticated result from the local HTTP
replay issuer. The verified manifest identifies the operational result within
its reserved scenario generation. Exact retries return the stored acceptance.
Code delivery still requires a run bound to the implementation sources and
revisions. The operational result carries no source revisions.

Changing only the status or evidence of a scenario advances the scenario
policy epoch and refreshes readiness. Authored scenario edits still advance
the Spec revision. A reset retains the previous evidence and acceptance
history while removing that result from current readiness.
[Scenario publication verification](../inventory/r5-community-sharded-qualification.json).

A Lite scenario report now records the current Spec edition and native
verification generation in its stored result. The public request, response
and immutable replay receipt retain their existing shapes. A material
edit, reset or edition change invalidates the previous generation, even if
the edited text is later restored. A cosmetic change retains credit.
Earlier result rows without this metadata retain credit when the scenario
is still in its first generation and has no earlier edition. Ambiguous
prior results remain stored and read as stale until a new report.
The Card, Spec and Board views and the corrective assignment gate use
the same current observation.
[Declared scenario verification](../inventory/r5-lite-declared-scenario-authority.json).

The credential surface audit now resolves its own package in the source
checkout and wheel. Its six allowlist rules apply to the same first-boot
and export functions, including the CLI callback moved into
`_init_local_data`. Explicit source audits also accept the original
package layout. The regression tests check reveal-once delivery and
refuse an unauthorized credential read and print in both layouts.
[Credential surface verification](../inventory/r5-lite-credential-surface-verification.json).

The retained Card status and Readiness scenario runners resolve the
Community test sources from the monorepo or an explicitly configured
checkout. The Card runner isolates nested Pytest runs and checks the Core
model's source path in the child process. The Readiness browser fixture
supplies the native Delivery Summary route and exercises the existing
Details control. The Readiness storage fixture upgrades disposable copies
through schema 411. The previous-binary scenario checks the Community 0.4.2
wheel alongside the Core 0.4.2 wheel it declares as a dependency.
[Tests and source comparison](../inventory/r5-readiness-scenario-verification.json).

Native MCP source checks resolve the relocated Core package. Its generated
catalog uses `core.mcp.tools_catalog_generator` and retains 290 entries for
the native source checks. Lite serves its own public MCP catalog.
[Native MCP source verification](../inventory/r5-native-mcp-source-verification.json).

The REST version history for default board configuration accepts optional
`offset` and `limit` query parameters and returns the native page envelope
when requested. The frontend can continue to read the existing unpaged list.
[Version history contract](../inventory/r5-default-board-version-pages.json).

## Reviewer attribution and Q&A

Board settings retain the historical fields. A saved reviewer mode of
`enforce` now resolves to an advisory warning, and new boards default to
`warn`. Review records retain author, assignee and executor attribution
and reject malformed conclusion history. Q&A permits one actor to ask and
answer. Board settings show the applicable warning choices and remove the
self-answering opt-in control. This implements part of the R02 delta.

The default-template editor and Board Settings fallbacks now use the
same authorship defaults as the API. Stored legacy values still load.
The retained Core task validation tool and bundled guides describe
advisory attribution and the existing threshold and history checks.
Native integration tests cover both outcomes from the executing agent,
the effective policy after a concurrent update, and attribution for an
observation recorded by the Decision's author.

Semantic Guidelines use the same actor policy for blocking and advisory
assessments. The configured confidence and metric thresholds still
govern admission and completion. Assessment records and replay preserve
the actual submitting actor, subject edition, and binding revision.
The existing REST and storage contracts retain their fields and the
legacy inadmissibility code remains readable.

Ideations can move directly from Draft to Evaluating and return to Draft for
revision. The original Review path and the completion gates remain available.
The transition permissions use a new introduction generation, keeping the
historical permission fingerprint.

Refinements can move from Review to Done under the same completion policy as
Approved to Done. Both paths retain validation of pending questions, ambiguity,
resources, cognitive readiness, and code traceability. The existing approval
path remains available for optional review. Both Review and Approved accept
Refinement ambiguity assessments. The configured threshold and the current
assessment apply to either completion path.

The Ideation and Refinement modals show Board policy when the loaded
settings belong to the entity's Board. The shared Quality panel shows
why a disabled gate permits progression, including an edition with no
recorded assessment. The installed replay verifies blocked transitions at
threshold 3 and successful transitions after disabling the gates and
restarting the store.
[Ambiguity gate visibility](../inventory/r5-ambiguity-gate-visibility-verification.json).

A completed Spec can resume execution in its current edition. The transition
checks planning coverage, evaluation, execution readiness and dependencies
under the existing fences. The prior review remains available in history.

Spec planning coverage accepts a scenario linked to an active Task, Test or
Bug. The regression gate accepts eligible direct Bug scenario links or a
regression Test Card. For direct links, completion requires a conforming pass
recorded after Bug creation. These paths keep the underlying configuration,
scope checks and existing Test Card flows.

The Lite progress guide used to place every pending item's action before
its available transitions. In a Test Card with waived coverage, the
three-action limit could hide an admitted Done edge. The guide now places
`transition:done` first when the native preview and the current scope
allow it. Scenario results, their blocking flags and both transport
decisions are still evaluated by the existing policy.

## Transition gate diagnostics

The Card move route uses the native Code Traceability error envelope on
HTTP 409. The previous response exposed the human message as a string.
The response now carries `detail.code`, `detail.message`, `detail.details`
and `detail.remediation`, in the same shape as Spec transitions. The
existing frontend client reads the message and preserves the code and
details. The gate can report an expired receipt or insufficient trust,
and the rejected request leaves the Card in its original state.
[Installed Card move evidence](../inventory/r5-board-traceability-mode-verification.json).

The Refinement move route now returns the native Code Traceability envelope
with HTTP 409. It previously returned the diagnostic as a string in HTTP 400.
The REST preview and public MCP guide still resolve the configured evidence
requirement for the current Refinement version. The runtime check covers all
three saved policy values and verifies completion after adding a current
materiality link. The generated Refinement router OpenAPI matches the prior
source router.
[Refinement evidence admission](../inventory/r5-board-traceability-mode-verification.json#refinement_evidence_attestation_verification).

The Bug preview and write path use the same regression eligibility service.
For a Bug with a current passed direct regression scenario, the preview
reports remaining configured completion blockers from the recorded scope.
The native transition probe calls the existing REST route and `pulse_next`.
The REST and MCP response schemas retain their existing fields.

The disabled In Progress action in the Spec modal describes the reason
returned by the service. When the service reports blocked dependencies, the
existing link still opens the Dependencies tab.
[Installed gate and restart verification](../inventory/r5-gate-policy-verification.json).

Typed Board Settings edits preserve the stored qualitative threshold for
Spec evaluation. Flow Health saves and restores preserve that threshold
under the existing policy revision check. In SQLite, equivalent JSON
formatting is accepted. The write fence still checks that the stored
settings have not changed since the comparison.
[Installed threshold persistence evidence](../inventory/r5-legacy-qualitative-threshold-verification.json).
[Installed compact settings evidence](../inventory/r5-compact-board-settings-verification.json).

## Guideline board association

Removing a default-materialized Guideline from a board appends an unlink
binding with the existing template ID, template version and pinned Guideline
revision. The original binding remains in history. The tagged server rejected
the append because those fields were missing on the new row. The UI now
reports a successful unlink after HTTP 204 and uses its existing error state
for unsuccessful responses. The original route, schema and validation guards
apply.
[Paired Guideline verification](../inventory/r5-guidelines-parity-verification.json).

The retirement REST body accepts an omitted `retirement_id`. The REST and
native MCP handlers resolve the same deterministic ID from the Board and
idempotency key through the shared policy use-case module.
[Installed Guideline contract evidence](../inventory/r5-guideline-field-parity.json).

Waiver requests over REST require `expires_at`, as in Community 0.4.3.
Send `null` when migrating a legacy internal MCP request that omits expiry.
[Waiver REST contract evidence](../inventory/r5-waiver-rest-contract-verification.json).

## MCP preparation and progress

Eight versioned guide bodies, their byte budgets and content hashes are in
`src/pulse_lite/resources/lite`. The resource provider lists manifest metadata
and reads the guide body on demand. The guide and lineage bindings validate
board access. A transport test compares the lineage page, direction and
`precedes` provenance with the original REST route. The wheel at this
checkpoint serves the original catalog while production cutover is pending.

The board context binding reads the effective settings, pinned guideline
revisions and design system link from the same database snapshot. It returns
the guideline selection reason and content digest and invalidates guideline
pagination when the context changes.

The work list binding reuses the Core board-scoped pagination surfaces for
Stories, Ideations, Refinements, Specs, Tasks, Tests and Bugs. An isolated
SQLite integration test compares the Story page order and total with REST.
Spec collections keep their authored order and reject a cursor when the
underlying content changes. Resource pages reuse the existing Knowledge
Workspace projection and keep source revisions and structured relevance links.

The test composition now verifies both read tools through the MCP protocol.
The streamable HTTP test exercises request-scoped credential extraction,
board access and unit-of-work binding. The dependency view returns the same
native graph as the application service, including directional `precedes`
edges. The MCP client also verifies that all eight guides load on demand and
match the fallback reader. The production catalog cutover remains pending.

`pulse_relation_save` routes Spec-to-Spec `precedes` mutations through the
native Core dependency service. It preserves the prerequisite-to-dependent
graph direction, checks the dependent Spec revision and edition and uses the
same SQLite ledger, audit trail and graph read model as the preserved REST
surface. Endpoint-based removal resolves the active edge inside the native
transaction. Other Card relations still require bindings.

The Lite host exposes the independent scope metrics through `pulse_next`
and implements `pulse_report_progress` on the verified format 409 store.
It reuses native transition previews and board governance settings. A report
validates the Card and Spec revisions, records only items in the Card's
active scope, and validates and serializes the updated guide before commit.
Replays return the original snapshot. Shared scenario results advance the
revision of each linked active Card. Completed Cards accept an initial result
only when native history records the scenario's creation after completion.

The existing structured-criterion create and scenario collection endpoints
can extend an executing Spec. The criterion write requires its current Spec
version and accepts one owner in the Spec's active Card scope. The scenario
write requires the current collection snapshot and version. It accepts the
existing prefix plus new Draft scenarios without execution evidence. The writes
keep the Spec edition, validation record and prior structured content. The
Add Test Scenario panel sends the same snapshot-backed request. Native
scenario creation events provide the history required for a first result on
a completed Card.

`pulse_criterion_save` calls the structured child writer, preserving the
typed requirement references, verification profile and Card links.
`pulse_scenario_save` calls the guarded Spec scenario append on creation and
the native scenario body editor on an update. The body editor's existing
immediate-commit behavior remains the default. The Lite adapter commits it
with the receipt after validating the response. Both operations check the
parent Spec revision and support exact retry on the existing format 409
receipt table.

`pulse_requirement_save` delegates all six requirement kinds to the native
structured entity writer. It preserves the kind-specific content, stable
identity and verified references. `pulse_decision_save` delegates ordinary
edits to the same writer. Creation with a predecessor uses the native
decision supersession use case and requires the separate supersession
permission. Both tools commit the Spec revision, its history and the receipt
together after response validation.

`pulse_relation_save` records `corrects` for a Bug and its existing same-Spec
origin. The progress projection preserves the authored origin and criterion
links. It assigns delegated criteria to one effective owner and shares
scenario results across the affected Cards under one Spec result. The write
advances both active endpoint revisions, keeps removal history and never
changes lifecycle state. The existing source-lineage panel shows the
corrective edge and the ID of the record that declared it.

Storage format 410 adds the corrective link table. The explicit 409 → 410
copy preserves every source row, including Lite progress and mutation
receipts. The source database remains available with its original format.

Lite completion evaluates the current result heads under the existing
delivery, task validation and linkage policies. It shares the evaluator
between guides, native completion and the lifecycle preview. Test Cards
use validation scope. Corrective Bugs can satisfy the configured regression
gate with a current eligible scenario recorded after the Bug was created.
The native resource, guideline, lineage and dependency gates remain active.

The Delivery panel can request a native transition using recorded progress.
The existing report and evidence flows stay available, including configured
impact evidence requirements. Format 411 keeps the progress revision
separate from the semantic version used by the guideline engine. A 410
source stays intact when preparing a verified 411 copy.

`pulse_transition` delegates each Lite lifecycle action to its native move
command. The revision from `pulse_next` combines the current entity revision
with the latest native move event. This lets the transport reject a stale
command even when the entity has since returned to the same state.
The native history, lifecycle mutation and receipt commit together after
response validation. An identical retry recovers the recorded result.

Entering Spec Review freezes the edition's Checklist binding, requirement lint
rules and semantic Guidelines scope. When the board requires Spec Validation,
the existing modal and REST operation and the Lite `validate` action accept
technical evidence from Review. A failed assessment preserves the status and
records the attempt. A successful assessment can move the Spec to Validated.
Starting execution still applies planning, Checklist, architecture, evaluation
and dependency checks. Boards can also use the optional Approved path.

The Lite catalog exposes native Spec decomposition history and details under
`pulse_read`. Submission and deletion by the original author use
`pulse_transition` with an evaluation revision and request ID. Both writes
retain the Spec state. The original REST submission and list retain their
native request and response contracts.
[Spec evaluation transport evidence](../inventory/r5-spec-evaluation-transport-parity.json).

`pulse_read` serves the native Ideation, Refinement and Spec context projections.
The public envelope adds a revision for the returned view and its entity reference.
The Spec projection reports a missing Checklist binding as unavailable alongside
the planning content and keeps its native validation diagnostic.
[Planning context transport evidence](../inventory/r5-planning-context-transport-parity.json).

The same context profile serves Tasks, Tests and Bugs through the native Card
projection. The Card, dependency and Spec queries share a single snapshot.
The native `full` gate-only profile retains its size limit, validation policy
and content manifest. Foreign Spec references and foreign dependencies are
excluded from the visible context.
[Card context transport evidence](../inventory/r5-card-context-transport-parity.json).

`pulse_read` can return the compact native Card detail and `pulse_list`
can return the native Board-wide Card status list. Both reuse the
retained MCP projectors. The list keeps archive selection, the native
status, Spec, priority and assignee filters, and both page totals.
[Card detail and list evidence](../inventory/r5-card-read-transport-parity.json).

The Board entity list reuses the same native SQL pages for Specs,
Ideations, Refinements, Stories and Topics. The Lite response retains
entity-specific filters, page-local counts and both pagination totals.
[Board entity list evidence](../inventory/r5-board-entity-list-transport-parity.json).

The Lite Board overview reuses the native settings, totals and Design
System projection. The relational adapter uses scoped SQL counts and
projects selected collection pages from that same read snapshot.
[Board overview evidence](../inventory/r5-board-overview-transport-parity.json).

The Lite MCP Board directory uses the authenticated agent's stored grants
and realm. It returns the native identity and Board fields using a scoped
SQL count and a bounded read from the same snapshot.
[Board directory evidence](../inventory/r5-board-directory-transport-parity.json).

The Lite Knowledge detail profile uses the native single-item readers for
Ideation, Refinement, Spec and Card. It carries the body, fingerprint,
governance and effective source metadata.
[Knowledge detail evidence](../inventory/r5-knowledge-detail-transport-parity.json).

The Lite native Knowledge list pages the entity's original metadata
projection and MIME filter. Card assignment read, replace, refresh and
drop remain on their native REST paths, with the same revision and replay
contracts.
[Knowledge list and assignment evidence](../inventory/r5-knowledge-list-and-assignments-transport-parity.json).

The Delivery evidence, readiness and Decision review operations continue
through their native REST routes and contracts. The Card report schema
describes the approved R5 lifecycle in its conclusion and completeness fields.
[Delivery and Decision review evidence](../inventory/r5-delivery-and-decision-review-transport-parity.json).

The Lite Spec detail uses the native projection while deriving its revision
from the returned data. A historical Spec can also use the typed full
profile with a null execution contract.
[Spec detail evidence](../inventory/r5-spec-detail-transport-parity.json).

`pulse_read` with `profile: "allowed_transitions"` uses the native Core
lifecycle registry for Story, Ideation, Refinement, Spec, Card and executable
scenario transitions. It supports entity-scoped previews and status-only
discovery, and retains permission-based Policy Compliance redaction.
[Allowed transitions transport evidence](../inventory/r5-allowed-transitions-transport-parity.json).

The Spec and Card reference notices now show the relational gate when the
reference check passes or blocking is disabled. They use the existing
`missing_link_context` returned on the entity detail routes. The Lite guide
includes the same mode and decision when the caller can read that context.
Progress and transition receipts containing the gate require current access
to the reference context on replay.

The Lite MCP history profile reuses native projections for Ideation,
Refinement and Spec. Page rows and totals share a read snapshot. Versioned
Ideation and Refinement snapshots remain accessible through the existing
application routes.
[Planning history and snapshot evidence](../inventory/r5-planning-history-transport-parity.json).

The Lite native Spec collection listing uses the Core use cases and the
upstream business-rule, API-contract and scenario projectors. It preserves
active status filtering, linked and unresolved references, scenario filters
and whole-Spec coverage alongside bounded pages.
[Spec collection transport evidence](../inventory/r5-spec-collection-transport-parity.json).

The baseline's separate create and update tools for Story, Ideation and
Refinement now share `pulse_discovery_save`. The Lite transport uses the
same structured fields and native writers. Story topics are available
through the existing paged read in `pulse_list`. A Refinement still uses
its completed Ideation for scope, context and inherited resources.

The older Story link command is available through `pulse_relation_save`
as `feeds_ideation`. It persists the existing origin link and converts the
Ready Story. REST can read the same edge. The Lite discovery revision
includes native edit activity, which catches field changes that preserve
the underlying semantic version.

`pulse_message_post` aggregates the baseline's question, answer,
comment and choice writers. It delegates to the existing Q&A and Card
discussion services, preserves native option metadata and records the
mutation, activity and Lite receipt together. `pulse_read` pages native
questions and Card discussions with a revision bound to their contents.

Card comment edits and poll responses now write an explicit timestamp
with subsecond precision. The thread revision can detect repeated
responses with identical option IDs, including writes from REST.
Message receipt replay now applies the same parent and thread visibility
checks as a direct read. The receipt key, request digest and stored reply
retain their existing formats. Read-only callers can retrieve receipts
for their own earlier writes while they can still read the thread.

`pulse_spec_save` aggregates direct Spec creation and edits over the
existing commands. The writer pins completed Refinement provenance,
propagates eligible resources, verifies the current Spec version and
uses the native scenario and mockup collection fences. The saved Spec,
validation summary and replay receipt share the write transaction.

Spec creation and bulk updates return HTTP 409 with
`test_scenario_identity_conflict` when a test scenario ID is duplicated
within a Board. `pulse_spec_save` returns a non-retryable `CONFLICT` with
the same reason. A corrected MCP submission can reuse its request ID.
[Installed scenario identity verification](../inventory/r5-spec-scenario-identity-conflict-verification.json).

`pulse_card_save` uses native Card authoring, traceability links and
optional Knowledge selection. It can replace a Card's prerequisites in
the same transaction as its content. A `precedes` edge between Cards
uses the same native add and remove commands. Native changes to the
dependency graph advance the dependent Card's revision for both tools.

`pulse_card_save` and `pulse_relation_save` retain the native Test Card
scenario-limit facts and remediation in the Lite error envelope. Both
callers resolve the current Board limit through the native Card service
and reject the write before persisting either side of the link.
[Scenario limit evidence](../inventory/r5-scenario-limit-board-verification.json).

`pulse_relation_save` checks the Board and actor's existing request IDs
across the native Spec dependency ledger and the Lite relation receipts.
Reusing an ID across relation writers or across native Spec add and remove
returns `request_id_reused`. Exact retries use their original writer and
receipt, including when an older store contains an acceptance in each ledger.
[Relation idempotency evidence](../inventory/r5-mcp-relation-idempotency-verification.json).

`pulse_knowledge_search` reuses the native canonical graph and global
discovery index for semantic search and the Knowledge Workspace reader
for an explicit entity scope. The global path filters search to the key's
current board assignments in the local realm. The per-board query
requests source details for its ranked hits using an existing graph.
The shared graph query budget clamps the remainder to the configured
timeout even when monotonic clock arithmetic rounds up at admission.

`pulse_knowledge_propose` stores board-scoped updates in the existing
curation proposal table with a new operation discriminator. It checks
native work, effective resource and canonical graph references, pins
their revisions, and writes the pending proposal and replay receipt in
one SQLite transaction. The Lite read projection selects the new
operation and verifies the stored plan digest. Native consolidation
continues to compute reconciliation hints for existing callers.

`pulse_retire` calls the native Story archive, planning tree cascade,
and cancellation or reopen command. The archive impacts come from
the board's native archive events in the same SQLite transaction.
Archive and restore events advance the lifecycle token consumed by
both Lite mutation tools and the new read profile for archived work.
`GET /specs/{id}/validation-cycle` and the Lite writer use the same
validation summary calculation.

`pulse_transition` delegates Spec Validation receipt lookup and admission
to the native writer after checking the current outer revision. The
writer can recover a recorded conclusion from Validated. A fresh
submission still needs an eligible lifecycle state. A validation key
reused with different contents returns a non-retryable conflict.

The Lite create path inherits effective Knowledge from the Refinement or
its eligible ancestor as native versioned snapshots. The Spec writer
preserves the existing Resource Gate and native
propagation of mockups and architecture.

## Project and resource authoring

`pulse_project_save` stages the native Board, checklist and scoped Agent
grant in one SQLite transaction. The enrolling user owns the Board and the
authenticated Agent appears in its audit history. A Board edit checks the
revision from the project read profile. Design system linking and guideline
adoption use their normal permissions and native revision controls.

Project creation commits the graph setup record with the Board and its
mutation receipt. The MCP listener initializes the native graph after that
commit and returns success when setup completes. An interrupted setup can
resume by replaying the original creation request. The same request ID with
different arguments still conflicts. Earlier Boards retain their graph state.

`pulse_resource_save` stages native Knowledge, Architecture Design and
mockup saves. Attachment saves compensate the file write if the SQLite
transaction rolls back. The native resource read profile gives clients the
current revision and a board-scoped copy reference. The UI provides rich
previews and the REST API serves attachment downloads.

The resource writer checks the caller's scope and write permissions before
looking up a recorded request. An identical retry returns the committed result
even after the native editor deletes the resource. Reusing that request ID with
different contents returns `request_id_reused`. New edit requests resolve the
current resource and compare its revision before writing.

## Public MCP listener

`pulse_lite/main.py` serves the Lite FastMCP projection on the CLI MCP port.
The listener uses the existing runtime composition, API key sessions, bounded
admission and trace sink. The active catalog publishes the 19 Lite operations
and eight guides. The REST API and the Lite operations call the same Core
services. The installed smoke verifies the catalog after startup, restart and
restoration of a new data home. [Wheel evidence](../inventory/lite-public-wheel-smoke.json).

The API and MCP listeners bind to loopback by default. Public Lite tool calls
require an active locally issued API key. The board assignment alone
determines which boards that key can access through MCP. Each assigned key
receives the same workflow operations.
Project edits also require the board owner to match the key's issuing owner
or the agent itself. Project creation assigns the new board to the caller.
Unscoped Knowledge search queries only boards assigned to the key in the
local realm. Native lifecycle, content and concurrency checks still apply.
Existing credentials and board assignments are reused. The Agents dialog
manages key creation and rotation and grants or revokes whole-board access.
The header no longer lists the former preset manager. The existing preset
records and compatibility endpoints preserve access to legacy data.

The local human operator's capabilities come from the server-issued identity.
Earlier releases derived the operator's board-scoped capabilities from the
first agent enrolled under that user. The REST capability response, workflow
operations, delivery readiness and quality projections now resolve local
operator authority directly. Board ownership, realm boundaries and share
types still constrain each operation. The REST response keeps the same fields
and reports a null preset name for the local operator.

Core's native MCP initialization guide condenses repeated fetch and pre-flight
instructions within the existing character budget. It keeps the five named
pre-flight sequences, the trust and cache rules, and the 24 resource links.
The native resource manifest records the updated guide digest.
[Installed bootstrap evidence](../inventory/r5-native-bootstrap-budget-verification.json).

The retained Requirement Lint reference describes Review and Approved as
valid input states and assigns repository inspection and lint analysis to the
external agent. The retained errors reference describes the refresh under the
Board fence before Task validation.
[Tagged and installed MCP catalog comparison](../inventory/r5-mcp-operational-catalog-verification.json).

The Core credential-usage gate resolves the package from the wheel or either
source layout. It keeps the canonical finding labels and allowlist. A source
root without Python files raises an error before a report can approve the scan.
[Installed credential-usage gate evidence](../inventory/r5-retained-pytest-execution.json#credential_gate_layout_and_ownership_retest).

The UnitOfWork gate scans the relocated Core use-case directory and blocks
an empty scan. The existing application port is explicit on 11 parameters.
Repository resolution distinguishes a checkout named `core` from the
package inside it.
[Installed UnitOfWork gate evidence](../inventory/r5-retained-pytest-execution.json#uow_session_layout_retest).

The retained cognitive-control tests seed the native ledger item shape.
The fixture update restores coverage of human skip and clear audit and
technical debt blockers. The reader still rejects incomplete stored items.
[Cognitive-control fixture evidence](../inventory/r5-retained-pytest-execution.json#cognitive_control_native_ledger_retest).

The README documents the installed Lite catalog and the separate Core catalog.
The architecture source map covers all recorded edition adapter modules.
[Catalog and architecture evidence](../inventory/r5-retained-pytest-execution.json#readme_public_mcp_and_saas_boundary_retest).

## Starter Knowledge Graph

First boot records the starter Board and its pending graph initialization in
the same SQLite transaction. Serve runs the edition's existing routed schema
initializer before the API finishes startup and clears the pending record
after success. An interrupted boot can resume with the original Board
and agent key. Explicit init also completes pending starter initialization.
This startup change applies to the recorded starter Board. Graph reads
and ordinary Board activation still use the existing route.

## Help and About

The local Quickstart documents `pulse-lite serve`, fresh data homes and
the reveal-once Agent connection flow. The Agents & MCP topic points to the
eight guides and describes the public catalog of 19 operations using the active
tool names. The Spec and Bug topics describe optional review, the current Board
gates and the remaining bound Test Card requirement for cross-Spec regression
coverage. The Analytics topic points to recorded implementation and validation.
About displays the Lite edition and packaged version below the original Okto
Pulse name, alongside the inherited Grafx attribution, license and notices.

## Architecture diagrams and Mermaid

The pinned `ArchitectureDiagramFormat` describes legacy format variants
including Mermaid. The active 0.4.3 architecture authoring validator
accepts `excalidraw_json` and directs Mermaid to descriptive text. The
existing `ArchitectureDiagramEditor` edits native Excalidraw scenes. The
Markdown renderer can display Mermaid in descriptive content.

R5-A1 accepts editable Mermaid source in `adapter_payload` with
`format: "mermaid"` in native architecture resources. The existing
Excalidraw canvas and import flow remain available. Mermaid is the initial
format in the new architecture form.

The REST create and update routes and Lite MCP use the same syntax validator
before the native write. Vite packages its Mermaid grammar during the build.
The installed Python process runs the parser in a bounded V8 isolate.
The Architecture tab renders the source in a sandboxed browser frame that
loads the packaged renderer and blocks network requests from the diagram.

The current native payload read continues to serve the diagram source.
`GET /api/v1/architecture/{design_id}/diagrams/{diagram_id}/payload?version=1`
reads the exact Mermaid source in the first immutable design snapshot.
Snapshots created before this change may lack the historical source.
Current and prior sources are available after later successful edits and
after a rejected syntax error.
The SDLC lineage contract remains under A1-11.
[Addendum crosswalk](../inventory/r5-addendum-crosswalk.csv).

The Lite `pulse_read` native resource profile accepts architecture and mockup
snapshots attached to Cards. It verifies the Board, Card and resource scope
before returning the revision and preview metadata. The authoring schema keeps
direct writes on the source entities. The Card copy operations use the native
propagation rules, with the copied diagram payload available through REST.
[Transport evidence](../inventory/r5-architecture-resource-transport.json).

### Layout of the imported canvas

The tagged `ArchitectureTab.tsx` always allocated 260 px and 320 px to the
side panels. In a 390 px viewport the Spec dialog clipped the fullscreen
button. The Lite workspace uses one column below 640 px of available width,
two below 940 px, and the original three columns at wider sizes.

The legacy fullscreen wrapper in `ArchitectureDiagramEditor.tsx` inherited
the embedded canvas dimensions. The fullscreen layout now sizes it from
the existing 16 px insets. The native Excalidraw import returned the same
payload in each installation and remained stable through the browser read.
[Tagged and installed verification](../inventory/r5-architecture-legacy-pair-verification.json).

## Design System editor

`DesignSystemPanel.tsx` displays a mixed payload as editable structured JSON.
Previously the editor displayed only the `content` string when a payload also
contained tokens or component rules. Saving from that editor could replace
the full record with the text. Payloads consisting solely of `content` still
open in the plain-text editor. The existing REST payload, version fields,
catalog scopes and board pins serve both authoring forms.

`lite_mcp_host.py` dispatches the Design System catalog projection to
`lite_mcp_read.py`. The command uses the existing scoped catalog use case
and returns its native payload and version. `lite_mcp_access.py` enables
the existing Design System read capability after Board assignment checks.
The Board context reports the pin and catalog version separately so an
agent can detect when the catalog version has advanced.
[Transport evidence](../inventory/r5-design-system-transport-parity.json).

## Lineage from nested entity details

`LineageGraphModal.tsx` previously put the graph and the entity detail at the
same stacking level. A graph launched from a nested Spec could render under
the detail's backdrop, which intercepted pointer events on the links.

The graph now opens above its source detail. When a node opens a linked detail,
the graph retains its state and returns to the foreground on Back. Escape
closes the foreground graph and returns focus to its launcher. The packaged
frontend carries the same correction. The existing lineage unit harness
provides the modal stack, and the installed regression covers pointer and
keyboard navigation through the original Spec and Task details.
[Matrix and verification evidence](../inventory/r5-cross-reference-verification.json).

On narrow viewports, the original graph heading and controls wrap onto
separate lines inside the dialog. This keeps both graph modes, Source paths,
Refresh, Fullscreen and Close reachable in both layouts. The packaged
Chromium regression checks each control at 320, 390 and 430 px.
[Responsive lineage evidence](../inventory/r5-lineage-narrow-verification.json).

The stage legend, selected-node panel and Status colors occupy a separate
scrollable area on narrow viewports. The existing React Flow canvas keeps
its own space for pan, zoom and the minimap. The desktop dialog retains
the original overlay positions.
[Lineage overlay evidence](../inventory/r5-lineage-overlays-verification.json).

## Mockup lineage on collection edits

The public `ScreenMockup` shape carries authorable fields. The 0.4.3
full-collection update used that shape as the stored record and could
discard the parent and root of a copied mockup. Core now retains stored
metadata for surviving IDs in Story, Ideation, Refinement and Spec
collections. The existing patch still controls the authored values and
the collection membership. The Card preview continues to show the
governed snapshot copied from its Spec. A direct Card write remains
rejected by the existing guard.

## Draft repair of legacy scenario types

The existing Spec PATCH can replace an unsupported stored scenario type with
an explicit valid type while the Spec is in Draft. Without a client snapshot,
Core compares the stored scenario JSON before and after acquiring the Spec
write fence. A concurrent collection change still returns
`scenario_snapshot_conflict`. The final collection passes the same closed
scenario validation, so an omitted type cannot silently repair a legacy
value. Client-provided tokens still use the existing public snapshot
projection.

## Resource Gate transition errors

The native Ideation and Refinement transition routes project a Resource Gate
rejection as HTTP 409 through the shared REST adapter. The response gives
the gate code, message and details, including each missing resource when
applicable. The previous Ideation route let that exception reach HTTP 500.
The Refinement route reduced it to a generic HTTP 400 string. The gate still
uses native rules and inheritance. A blocked transition keeps the original
state and revision.

## Topic merge and Card comment upkeep

Topic merge selects Stories using the source Board and Topic. Older data
can contain a Story in a different Board with a reference to the source
Topic. The merge preserves that Story and moves the counted Stories in
the source Board. The original Story–Ideation edges remain attached to
the moved Stories.

Lite comment edits and deletes use the native author checks and deferred
commit. The reply and its replay receipt are validated before commit.
The edit reads the flushed comment timestamps so the returned thread
revision matches a subsequent read from a new SQLite transaction.
[Transport and regression evidence](../inventory/r5-topic-discussion-transport-parity.json).

## Native decision identity in Knowledge Graph projection

The deterministic worker applies the existing Spec-child identity validator
while building the decision supersedence index. A titled decision without a
valid native ID now fails with `spec_child_identity_required`, the same result
as an invalid ID in the other Spec collections. Valid decisions retain their
authored IDs, source references, requirement links and explicit supersedence.

The Board graph's supersedence route forwards the optional `node_type` to the
same bounded native traversal used by the original tool. The default is
`Decision`, and the native type allowlist applies before graph access.
The Board's similarity route forwards the original native ranking window and
treats a supplied empty topic as a query. It still returns `results` and
`total` for existing consumers.
[Knowledge Graph query field parity](../inventory/r5-knowledge-query-field-parity.json).

The Bug cognitive-closure endpoint binds an optional Board selector before
invoking the existing verdict service. The Board resolved from the persisted
Bug remains the default. Passing null evidence invokes the same native
evaluation as omitting it.
[Cognitive workflow field parity](../inventory/r5-kg-cognitive-field-parity.json).

The assigned-agent workflow router exposes the three native query contracts
over REST. Language search applies source-update filters and the Board
deadline. Global search resolves the credential's assigned Boards and selects
the requested layer. The Cypher route reuses the original read-only handler's
query bounds, result projection and hit accounting.
[Native query field parity](../inventory/r5-kg-native-query-field-parity.json).

## Spec planning resource diagnostics

The planning projection in REST validation cycles and `pulse_next` uses the
existing `state`, `mode`, `applicable`, `native_result` and `reason_codes` fields.
Architecture now reports `architecture_not_required_by_board_policy` when
Board settings disable that check. A saved Architecture N/A mark resolves
to `ready`, `blocking`, `applicable=false`, `not_applicable`, with the reason
`architecture_marked_not_applicable`. The native Resource Gate supplies the
effective resource state. This projection runs after the existing read checks.

Resource allocation returns `resource_task_coverage_disabled_by_board_policy`
or `spec_validation_disabled_by_board_policy`, according to the effective
Board setting. The validation panel renders both reasons alongside Off and
labels a native inapplicable Policy Compliance result as Not applicable.
[Installed verification](../inventory/r5-spec-planning-resource-status-verification.json).

## Bug regression settings

Board Config exposes the saved regression flag and minimum Bug severity.
Each edit sends only `require_test_task_for_bug` or
`bug_test_gate_min_severity` through the existing Board patch. With the
gate off, the selected threshold remains visible and becomes editable again
when the operator enables the gate. Global Default stages the two fields
in its existing draft and saves them in an immutable template version.

The controls use the native defaults of enabled and Minor. The native
predicate applies the selected severity and above to Bug execution advances.
Eligible direct scenarios and linked Test Cards supply regression coverage.
[Installed verification](../inventory/r5-bug-regression-settings-ui-verification.json).

## Guided Help while editing Board Settings

The app shares the Board dialog's open state with Guided Help. While
the Board dialog is active, the current popover is hidden and its anchor
tracking pauses. The provider resumes the same step when the operator
closes the dialog. The resumed popover leaves keyboard focus on the
control that opened Board Settings. Contextual Help keeps its own
surface when it opens from Board Settings.
[Installed browser verification](../inventory/r5-board-tour-pause-verification.json).

## Spec coverage exception precedence

The Spec validation summary counts a coverage exception when a planning
component reports the Spec as the source of the effective bypass. A
Board-wide bypass takes priority. When the operator clears it, the saved
Spec exception applies again. Acceptance criteria and Test planning share
one exception. The same count feeds the existing validation cycle projection.
[Installed verification](../inventory/r5-planning-exception-precedence-verification.json).

## Spec validation cycle for local MCP credentials

The fixed local Board grant includes the native Guideline assessment and
waiver read permissions. A Board-assigned agent can read Policy Compliance
and the effective exception count through `pulse_next` with
`validation_cycle.include_planning`. The existing Board membership check
also applies to an agent's subsequent requests after its grant is revoked.
The native projections retain per-component visibility checks for limited
actors.
[Installed verification](../inventory/r5-mcp-planning-board-read-verification.json).

## Knowledge Graph agent guidance

The Knowledge Graph Help topic listed the Core tool names for query,
consolidation and the cognitive ledger. It now points to callable Lite MCP
tools for canonical knowledge and proposals, and to the retained REST
operations for native graph queries, consolidation, ledger status and health.

The Global Discovery result panel now names the REST search route and
identifies canonical knowledge search as the MCP option. Saved query results
still include the application operation identity and parameters. The
discovery catalog, request data, result rows, graph type filters and
drill-down keep their existing contracts.

[MCP guidance verification](../inventory/r5-knowledge-mcp-guidance-verification.json).

## Decision review and Delivery evidence error remediation

`src/pulse_lite/api/code_traceability.py` returns a scoped REST `GET` action
for Decision review and Delivery evidence errors, including idempotency
conflicts. The action uses the existing Board and Spec read route. The error
keeps its HTTP status, code, message and domain details. Clients can follow
`remediation.method` and `remediation.path` to read the current state before
retrying. Failed writes retain the existing rollback behavior.

Card and Spec completion refusals use the same scoped REST recovery. A
Delivery gate refusal points to `delivery-evidence?view=readiness`, with a
Card filter when the assessment applies to a Card. Other atomic report
gates point to the existing Card detail read and retain the native gate
details. The native Core error and readiness assessment are shared with
the original transport. The Lite REST adapter supplies the recovery URL.

Readiness query errors now provide a `GET` action on the corresponding
Delivery read. The action keeps the Board, Spec, valid filters and page
size. It starts a fresh page without the expired cursor, snapshot or
snapshot-bound issue reference. A requeue conflict points to the current
persisted projection so the caller can inspect it before deciding whether
to requeue again. HTTP status, cache policy and native diagnostics keep
their existing contract.

## Card resume follow-up actions

The REST representation of `delivery-evidence?view=resume` supplies scoped
`GET` paths for active implementation targets, linked Test Card ledgers, the
current Card ledger and progress, and the Spec rollup. Its gate action calls
`pulse_read` with the existing Card context profile.

The adapter reuses the native 128 KiB response budget after it assembles the
public actions. Progress pages retain every item and their original cursor.
The Core catalog continues to use its native follow-up representation.

## REST readiness diagnostic actions

Readiness summaries and issue details retain the native action IDs, order,
states, dependencies, permissions and known inputs. The Lite REST
representation maps Decision review, lifecycle inspection and evaluation
recovery to existing `GET` routes. It maps evidence association to the
existing Card-scoped `POST` route with `arguments.evidence` as the body.
Forbidden, unavailable or incompletely scoped actions carry no route.

The Core paginator measures the rendered REST envelope before choosing the
page and cursor. Native clients retain the original renderer. The UI shows
the same REST method, path and body reference in its existing action details
and diagnostic text. The displayed actions do not submit requests.

## Structured Spec disclosures

The existing Integration, Observability, Business Rule, Contract, Decision
and Test Scenario headers use native buttons with a visible keyboard focus
outline and an expanded state. Tab reaches the disclosure before the
separate authoring actions. Enter and Space toggle the details. Readiness
navigation uses the same reference and disclosure selectors to expand the
exact row.

## Discovery activity and saved versions

Activity entries with a diff and saved versions in Ideation and Refinement
use native disclosure buttons. Tab reaches each control with visible focus.
Enter and Space open or close its details, with an expanded state exposed
to assistive technology. Entries without changes remain static.

Activity headings in Ideation, Refinement, Spec and Card wrap their labels,
summaries and metadata within the panel. Wide panels keep them on the same
row when they fit. Narrow panels put the summary and metadata below the
action label.

## Shared MCP input definitions

The Project, Resource, Requirement and Card save contracts now reference
shared definitions within their own JSON Schema documents. Each document
still resolves locally. Expanding the new references yields the previous
schema, including required fields, defaults, descriptions and edit
constraints.

## Policy Compliance in Review

Refinement freezes its effective guideline bindings when Draft first enters
Review, using the existing edition-scoped lifecycle record. Refinement and
Spec accept semantic guideline assessments in Review with the original
subject, edition, version and binding fences. Both retain assessment
admission in Approved.

The Refinement source compatibility resolver recognizes the exact
Draft-to-Review projection audit written by that admission. The existing
adjacent-version and equal-content digest checks still determine whether
an attestation applies to the reviewed version.

## Checklist diagnostics on Spec transitions

Lite MCP keeps the native Checklist cause, enforcement mode and stale
reasons when a Spec move or validation submission is refused. The error
includes the public `pulse_next` arguments for reading the affected Spec's
validation cycle.

## Spec Validation receipt read access

Native recovery and exact Lite retries share one read-authorization rule
for saved Spec Validation receipts. A conclusion that includes decomposition
IDs requires current evaluation read access. A validation-only receipt
requires current Spec and validation read access.

## Spec cancellation modal ownership

SpecModal suspends its modal announcement while the existing cancellation
dialog is open. The parent resumes its modal state when the user dismisses
the child. The original cancellation request, required justification,
layout and status rules are preserved.
[Spec cancellation keyboard verification](../inventory/r5-spec-cancellation-keyboard-verification.json).

### New Story field labels

A62 and K01 cover the association between visible labels and their inputs
in the original Story dialog. The three required controls expose their
required state. The shared Topic and Status selectors keep distinct IDs
within each dialog, and Status references the existing conversion
explanation. The layout and save payload use the original controls.

### Agent submission and policy guidance

`SubmissionGuideDialog.tsx` previously gave Refinement and Task operators
copyable instructions for the upstream MCP catalog and its formal receipt
workflow. M02, M13, R03 and R08 authorize the guidance to use published
Lite resources and the 19-tool catalog. The same dialog and contextual
launchers now copy Board-scoped reads and point to the applicable native
REST evidence paths and Lite progress operation. `HelpPanel.tsx` directs
Policy Governance readers to the published Project Resources guide and
local OpenAPI.
[Installed agent guidance evidence](../inventory/r5-installed-agent-guidance.json).

### Optional target receipt authentication

Under M14, the native resolution and execution receipt handlers use
the local key provider and Board assignment check already used by
Code Evidence. They previously received an operator principal, which
the existing agent admission check refused. Their request schemas,
revision checks and persistent audit events use the original Core
contracts. The ordinary Lite progress workflow keeps receipts optional.
[Installed REST evidence](../inventory/r5-target-receipt-rest-admission.json).

### Agent guide clipboard feedback

The Submission guide confirms a copy after the browser accepts it. If
clipboard access is denied or unavailable, the guide provides the same
workflow in a read-only field and announces the failure. Keyboard focus
stays on Copy and can move to the field to select the text. Both variants
use the Board-scoped workflow already defined under M02.
[Installed clipboard evidence](../inventory/r5-guide-clipboard-verification.json).
