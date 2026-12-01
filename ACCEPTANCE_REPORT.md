# R5 acceptance report

This report tracks completion against [PLAN.md](PLAN.md). Evidence applies to
the exact upstream tags in [BASELINE_LOCK.md](BASELINE_LOCK.md).
The table below gives the current status. Later sections retain the
results and status recorded at each checkpoint.

**Current acceptance is 89 of 92.**

| Criterion | Verified evidence | Remaining for acceptance |
| --- | --- | --- |
| A03 · Partial | The hosted suites reconciled 15,845 Core and 8,001 Community case IDs. Both installed editions returned matching materialized cognitive inventory payloads after native warm-up and restart and the same typed HTTP 503 when graph metrics were unavailable. | Obtain successful replays for the four inherited REST failures confirmed on the qualified payload and complete the remaining inventory behavior checks. [Current REST gaps](inventory/r5-current-rest-qualification-gaps.json) · [REST operations](#remaining-a03-positive-rest-paths) · [Cognitive inventory](inventory/r5-cognitive-inventory-rest-replay.json) · [Writer tests](inventory/r5-retained-writer-adapter-verification.json) |
| A62 · Partial | Paired installed tests reproduced focus issues in investigation receipt revocation, Guideline impact preview, the mobile Spec prerequisite selector and the sandboxed HTML export preview. At 390 pixels, the Board stage strip clipped the focused Specs and Ideations buttons. Both editions also showed a zero-width mobile Guideline title and a URL mismatch when closing Cognitive Action Center from KG Health. | Decide how to handle the inherited behaviors and complete the remaining keyboard checks. [Receipt focus](inventory/r5-receipt-revocation-keyboard-verification.json) · [Guideline impact focus](inventory/r5-terms-guideline-configuration.json) · [Mobile Guideline catalog](inventory/r5-policy-dialogs-verification.json) · [Spec prerequisites](inventory/r5-spec-dependency-dialogs-verification.json) · [KG Health navigation](inventory/r5-installed-navigation-verification.json) · [HTML export preview](inventory/r5-entity-export-viewport-pair.json) · [Board stage keyboard](inventory/r5-board-stage-keyboard-verification.json) · [Current keyboard tests](inventory/r5-accessibility-file-deltas.json) |
| A92 · Pending | The integrated inventory and installed replays establish the evidence recorded below. | Resolve the two partial criteria and qualify the final release across the required surfaces. [Acceptance matrix](inventory/acceptance-cases.csv) |

Corrections to the inherited REST and keyboard behavior are
`UNDECIDED_BLOCKING` under DEFAULT KEEP. The current REST census found
the same four gaps across the 425 tagged application routes.

Every file referenced by the 92-row acceptance register is versioned in
this checkout. The current installed Delivery replay regenerated its
synthetic SQLite fixture on D:. Both native browser cases and both
installed browser cases passed. The wheel preserved four evidence records
and added one human test record under `local-user`. The replay checked the
fixture digest before and after the installed test. The historical result
and its original digest remain recorded.
[Current Delivery replay](inventory/evidence/changed-standard-replay/current-installed/) ·
[Historical Delivery replay](inventory/evidence/changed-standard-replay/installed/).

The source installation guide in the README now directs operators to the
single Lite checkout, the `pulse-lite` CLI and a separate Lite home.
The wheel rebuilt and installed successfully with that README. Its 1,485
package members matched the qualified payload byte for byte. The rebuild
changed `METADATA` and `RECORD`, leaving the metadata headers intact.
The F16 closure audit checked 9,891 ownership rows and returned zero
findings. The rebuilt wheel also passed a replay outside the checkout on
D: using the verified dependency directory. The replay checked all 19
MCP tools and eight resources, the packaged UI and REST, restart, and full
backup and restore. It verified refusal of a disposable unmarked store
without modifying its database.
[README and installed wheel comparison](inventory/evidence/current-pinned-file-delta/ci-readme-lite-wheel.json).

The hosted Core run recorded all 15,845 selected cases. It reported 15,803
passes, 27 failures and 15 skips across eight jobs. The failures included
21 graph health admission cases, four Readiness frontend setup failures,
one missing predecessor wheel and one shared SQLite fixture failure.
Frontend tests, the installed wheel and the Docker image passed.
[Hosted run](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46614915785).

The next Core run reconciled the same 15,845 cases and returned 15,805
passes, 25 failures and 15 skips. Refinement and Readiness SC23 passed.
The three remaining Readiness browser failures followed the runner's
Chromium installation error on Ubuntu 26.04. The Python jobs now pin
Ubuntu 24.04, which provides download URLs for the locked Playwright
1.59.1 Chromium binaries. SC24 still requires the retained Community
wheel. The 21 graph admission cases are still open.
[Readiness runner log](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46633350920/job/142593350947) ·
[Runner selection evidence](inventory/evidence/current-pinned-file-delta/ci-core-shards.json).

Ubuntu 24.04 installed the locked Chromium. The next three browser
failures came from a Playwright filter that selected zero tests when
the file name preceded the scenario title. The portable filter selected
all four original browser cases. The three Readiness entry points
passed locally, and all 27 Python case IDs in the module matched
the previous CI collection.
[Readiness selector evidence](inventory/evidence/current-pinned-file-delta/ci-readiness-portable-selector.json).

The primary Ubuntu 24.04 run recorded all 15,845 Core case IDs,
with 15,808 passes, 22 failures and 15 skips. SC19, SC20, SC21 and SC23
passed on the hosted runner. The 22 failures comprise 21 graph cases
reproduced on the pinned Core and SC24, whose retained Community wheel
was unavailable to the runner.
[Complete Core outcomes](inventory/evidence/current-pinned-file-delta/ci-core-complete-63e2b1aa.json).

The original Ubuntu 24.04 Core shard 5 runner exhausted its disk.
The smaller-session replay preserved all 1,946 case IDs and completed
20 sessions of at most eight modules. It recorded 1,929 passes,
13 skips and four graph write failures. The largest test fixture
directory used 4,411,088 KiB. The Core workflow now uses eight modules
per session for shard 5. The primary run with this limit completed the
same 1,946 case IDs. It recorded the same outcomes and no disk exhaustion.
[Core storage replay](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46647013149/job/142640822575) ·
[Primary shard 5](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46652173770/job/142658954086).

The current Community suite collected 8,001 selected cases. Collection
across four jobs verified the same case identities with zero duplicates.
[Community collection evidence](inventory/evidence/current-pinned-file-delta/ci-core-shards.json).

The primary Ubuntu 24.04 run recorded all 8,001 Community cases with
7,975 passes, 25 skips and one inherited Linux SIGINT failure. Every
case had the same outcome as the preceding Ubuntu 24.04 run. All four
shards completed without disk exhaustion.
[Complete Community outcomes](inventory/evidence/current-pinned-file-delta/ci-community-complete-63e2b1aa.json) ·
[Hosted SIGINT test](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46652173770/job/142658954210).

The Ubuntu 26.04 Community jobs on shards 1, 2 and 4 completed every
selected case. Shard 2 logged 19 missing-RTK failures and shard 4 logged
five missing-Core-checkout failures. The next Python workflow supplies
RTK 0.48.0 from its checksum-verified release archive and uses the
immutable monorepo checkout for the Outbox module. All five Outbox
scenarios passed locally with both the detached Core tag and the
monorepo Core. The RTK setup accepted the official archive and
rejected a modified copy.
[Community prerequisite evidence](inventory/evidence/current-pinned-file-delta/ci-core-shards.json).

The sequential and four-job Ubuntu 26.04 Community runs each completed
the same 8,001 selected cases with 7,951 passes, 25 failures and 25 skips.
The same test IDs failed in both runs. The retained SIGINT test passed
on Windows. In Linux replays of the installed tagged and Lite wheels,
each edition handled two signals delivered by the operating system and
restored the default handler. Direct invocation of the registered POSIX
handler delivered no callbacks, and both editions left a preexisting
custom handler unrestored.
The Ubuntu 24.04 Community rerun recorded the same 8,001 cases with
7,975 passes, 25 skips and the retained SIGINT failure. All 19 Digest
Reconciliation cases and all five Outbox cases that previously failed
on setup passed.
[Shutdown signal evidence](inventory/evidence/current-pinned-file-delta/ci-shutdown-signal-posix.json).

Three of the hosted graph cases passed in isolated Linux runs on both
Lite and the pinned 0.4.3 sources. Both editions reported `at_risk` with
unavailable metrics. An additional Lite run on the Windows-mounted drive
passed the test bodies and hit a probe teardown timeout. The ordered
198-case hosted batch also passed in the local Linux environment.
On the Ubuntu 24.04 runner, the isolated positive cognitive closeout
case failed on the pinned sources and Lite. Each edition returned
`recovery_needed` with `graph:wal_or_commit_errors.present`. The ordered
Lite replay returned the same state, with 197 other cases passing.
The Grafx reads failed with `read_only_consistency`. In both editions,
the last committed WAL position was 213 and the checkpoint was at 0.
Grafx refused the read-only open before the health gate deferred the
graph mutation. Checkpointing the disposable fixture after its seed
transaction let the same case pass on both editions. Graph Health
still reported unavailable metrics and returned `at_risk`. This
control covers the positive cognitive closeout case on both sources.
[Paired Linux graph probe](inventory/evidence/current-pinned-file-delta/ci-graph-health-linux-probe.json) ·
[Hosted paired results](inventory/evidence/current-pinned-file-delta/ci-graph-health-hosted-diagnostic.json).

The full paired Ubuntu 24.04 replay ran the 21 graph case IDs from the
hosted failures against both editions. All 21 failed in both. Every case
returned `recovery_needed` after Grafx refused a read with
`read_only_consistency`. The committed WAL and checkpoint positions matched
between editions for each case. Eighteen cases matched every recorded
detail. Three differed only in whether the health classification listed
the graph snapshot probe as unavailable. The probe made no checkpoint
changes to the disposable stores.
[Case-by-case evidence](inventory/evidence/current-pinned-file-delta/ci-graph-health-hosted-all-cases.json) ·
[Hosted replay](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46651411137/job/142656300106).

The full checkpoint control then passed all 21 cases on each edition.
The probe performed one checkpoint per case in its temporary graph before
the first health query. Both editions reported `at_risk` across the 21
cases and logged zero `read_only_consistency` failures. The primary suite
continues to exercise the original fixture behavior.
[Hosted checkpoint control](https://github.com/OktoLabsAI/okto-pulse-lite/actions/runs/46653785973/job/142664659436).

Local Readiness replays passed SC19, SC20, SC21, SC23 and SC24. The SC24
replay verified the SHA of the retained Community 0.4.2 wheel and used
the published Core 0.4.2 wheel in a disposable directory. The hosted runner
still requires the retained Community artifact for that scenario. The
Community wheel published as 0.4.2 on PyPI already uses schema 405. The
SC24 predecessor requires schema 401 and the recorded wheel digest.
[Hosted test and replay evidence](inventory/evidence/current-pinned-file-delta/ci-core-shards.json) ·
[Published wheel control](inventory/evidence/current-pinned-file-delta/ci-core-complete-63e2b1aa.json).

The installed Board Config and Global Default tabs kept visible
keyboard focus within the viewport at 320 and 390 CSS pixels. Enter
activated the focused tab. Tab entered the panel, Shift+Tab returned
to its tab, and Escape restored the Board menu focus.
[Current Board tab replay](inventory/evidence/board-tabs-focus-current/result.json).

**A02 passes.** The pinned inventory includes 290 tools, 425 application
REST registrations, 3,762 UI declarations, 4,327 domain declarations,
78 tagged status transitions, 63 gate contracts and 58 typed Board
Settings fields. The audit regenerated the frozen tables and reconciled
all 1,166 gate candidates. Each of the 526 JSX renderers has a record.
Direct captures cover 146. Another 346 link to a captured entrypoint.
Three bootstrap declarations link to the installed Board replay and
31 link to isolated component checks. A03 tracks individual behavior
and the remaining REST failures.
[A02 inventory qualification](inventory/r5-a02-inventory-qualification.json).

**A04 passes.** The strict audit checked 5,338 tagged files. All 820
changes beyond the recorded namespace rewrites map to approved MODIFY
entries. The index links 182 strict reviews and 638 scoped reviews.

The last five reviews cover the CI workflow, the Spec REST adapter,
the native MCP server and KG tools, and the native services. The
four runtime files match the qualified wheel. Nine focused replays
recorded 393 passing cases on D:. Six Core tests joined to a Community
run failed at authentication setup and passed in the isolated Core
replay. The local CI review checked the pinned Grafx prerequisite and
the preserved build commands. The first hosted inventory check exposed
an unpublished historical source commit required by the file auditor.
The eight independent audit snapshots are now reachable from the
[R5 evidence branch](https://github.com/OktoLabsAI/okto-pulse-lite/tree/evidence/pulse-lite-r5).
The [draft pull request](https://github.com/OktoLabsAI/okto-pulse-lite/pull/1)
tracks the hosted rerun from a fresh checkout.
[A04 file index](inventory/a04-file-review-index.csv) ·
[Final file evidence](inventory/r5-final-runtime-file-deltas.json) ·
[CI source prerequisite replay](inventory/evidence/current-pinned-file-delta/ci-grafx-test-source.json).

The next hosted run passed the full inventory audit. Its build failed
at npm 11.19.1 and its Core suite hit a fixed Card ID collision in
RKG-01. A Linux replay on D: installed 600 packages with npm 11.6.1
and preserved the tagged lockfile checksum. All 12 RKG-01 cases passed
in a fresh process. CI now runs that module separately. The split
selects the same 15,845 Core cases, with each case collected once.
[Build and fixture replays](inventory/evidence/current-pinned-file-delta/ci-npm-and-rkg01.json).
[Core collection comparison](inventory/evidence/current-pinned-file-delta/ci-core-collection-identity.json).

The hosted build generated the frontend and wheel. Of 3,192 frontend
tests, 3,190 passed. The two retained R4 scope checks could not open
their Windows checkout paths on Linux. The runner now maps those
paths to detached v0.4.3 worktrees. Both checks passed locally with
the pinned worktrees and rejected the injected out-of-scope changes.
The hosted Core worker also exhausted its disk. The test jobs now
report available space and retain the temporary fixtures from failed
tests. The local control verified that successful fixtures were removed.
[Runner filesystem replays](inventory/evidence/current-pinned-file-delta/ci-runner-filesystem.json).

The installed operations review covers nine files and 111 cases on D:.
All eight cases for the installed recovery suite passed. The hard-kill
case used a fresh disposable campaign with the required directory name
and verified same-run adoption, exactly-once crash charging, and
completion. The standalone installed tests also verified concurrent
SQLite initialization, crash recovery, preservation of incompatible
store bytes and sidecars, and deterministic graph projection parity.
[Installed operations evidence](inventory/r5-installed-operations-file-deltas.json).

The retained frontend review covers 15 changed runtime components.
The evidence links 572 passing Vitest cases to original authoring,
Board settings, Code Traceability, Agent management, Help, the Knowledge
Graph and lineage. Four suites passed unchanged in isolation after the
combined run failed in those suites. Chromium also exercised the
installed Board and Knowledge Graph entrypoints.
[Retained frontend runtime evidence](inventory/r5-retained-ui-runtime-file-deltas.json).

The browser and frontend test review covers 14 changed files.
Thirty Chromium cases and three credential-scan cases passed on D:.
The installed package served the matching wheel asset on a disposable
store, and the Sigma canvas matched the pinned light and dark images.
The readiness cases ran against the existing browser fixture.
The native empty-Board case passed in isolation after its first run
timed out in the graph's busy retry state.
[Browser and frontend test evidence](inventory/r5-browser-file-deltas.json).

The retained REST and Code Traceability review covers seven packaged
runtime files and six inherited test files. All 89 cases passed on D:.
The replays cover Board-scoped agent authentication, durable
attestation and Decision evidence, exact replay, and read-only recovery
links for delivery conflicts.
[Retained REST transport evidence](inventory/r5-retained-transport-file-deltas.json).

The policy and lifecycle review covers ten packaged runtime files and
five inherited test files. All 162 cases passed in the focused replays
on D:. The cases cover guideline binding history and legacy thresholds,
the authorized lifecycle edges, native validation gates, and durable
checklist results. The two Core receipt cases passed in their own process
after a combined run failed during test authentication setup.
[Policy and lifecycle evidence](inventory/r5-policy-lifecycle-file-deltas.json).

The Knowledge Graph and operations review covers 11 packaged runtime
files, 14 inherited test files, and the manual KG tick script. On D:,
193 focused cases passed across reader admission, query deadlines,
independent health probes, retained knowledge routes, and native tick
admission with isolated data stores.
[Knowledge Graph and operations evidence](inventory/r5-knowledge-operations-file-deltas.json).

The delivery and verification review covers 13 packaged runtime files
and 18 inherited test files. All 261 focused cases passed again with the
installed package, dependencies, caches, and temporary data on D:. The tests
cover current evidence after a scenario changes, direct Bug regression
links, native readiness and completion gates, and exact retries of
quality assessments that materialize questions.
[Delivery and verification evidence](inventory/r5-delivery-currentness-file-deltas.json).

The resource and lineage review covers 11 packaged runtime files and
10 inherited test files. The two focused runs passed all 172 cases.
They exercised persisted `precedes` edges, concurrent dependency edits,
resource inheritance, and versioned Mermaid. Stored Core results also
cover REST copy profiles, execution-source states, and planning policies.
[Resource and lineage evidence](inventory/r5-resource-lineage-file-deltas.json).

The startup and storage review covers eight runtime files and 18 test
files. All 278 cases passed across the two focused Pytest runs. The final
wheel initialized and restarted on disposable stores, refused an unmarked
store, and served the restored full backup with 19 MCP tools and eight
resources. The SQLite backup and the graph and upload data in the full
backup were verified during the replay.
[Startup and storage evidence](inventory/r5-startup-storage-file-deltas.json).

The Core test review matched 54 files and all 1,047 collected cases.
One case failed on Python 3.13 because the interpreter rendered the
same validation gate AST differently. The corrected test hashes the
structure directly. Its fingerprint matches on Python 3.11 through
3.14, and both tests in the corrected file passed. The replay also
matched all 14 replaced test selectors to passing cases.
[Core test evidence](inventory/r5-core-behavioral-test-file-deltas.json).

The frontend runtime review matched 25 changed source files to their
tagged and release blobs. The focused Vitest replays passed all 498 cases
across 29 suites, with specific case results linked to the files they
exercise. Prior installed observations are linked to the matching source
files and retain their original wheel provenance.
[Frontend runtime evidence](inventory/r5-frontend-runtime-file-deltas.json).

The frontend review matched the remaining 27 changed unit-test files.
All 552 Vitest cases passed. The recorded file reviews cover keyboard
navigation, Board settings, validation and guide updates. The audit
binds seven renamed cases to the tagged title, current title and passing
execution. The remaining frontend differences include application and
browser-test sources.
[Frontend test evidence](inventory/r5-frontend-test-file-deltas.json).

The lifecycle and reviewer review matched 20 paths and
289 passing Pytest cases. It covered shared command transactions,
the supported lifecycle transitions, reviewer attribution, and the retained
structural gates. Eleven source modules match the final wheel.
[Lifecycle and reviewer evidence](inventory/r5-lifecycle-review-file-deltas.json).

The Mermaid and credential review matched 10 paths. The suites
passed 184 Pytest and 27 Vitest cases, covering versioned Mermaid
source and validation, local authentication, and scoped Board grants. The
whole-file review remains open for the existing diagram editor keyboard
and fullscreen changes and the separate progress-store registration.
[Mermaid and credential evidence](inventory/r5-mermaid-credential-file-deltas.json).

The Delivery test now checks the exact follow-up links for each transport
and requires exact equality of the shared payload. Seven Pytest and four
Playwright cases passed across the source and wheel replays. The native
readiness generation advanced, both progress measures stayed at 42%,
and the gate stayed blocked. The installed SPA served the exact wheel
entry point and stored one new association on the copied database.
[Native Delivery evidence](inventory/r5-native-delivery-test-file-deltas.json).

The graph and planning review matched 24 paths. 376 Pytest cases passed.
The runs exercised architecture classification and candidate reads, Decision
history, filtered graph queries and recovery. Fourteen runtime modules
match the final wheel.
[Graph and planning evidence](inventory/r5-graph-planning-file-deltas.json).

The retained MCP destination review matched 18 files. It replayed
Amendment coverage, Board template history, knowledge graph filters,
and Readiness admission and response budgets. The current runs passed
146 Pytest and 108 Vitest cases. 9 runtime files match the final wheel.
[Retained route evidence](inventory/r5-mcp-retained-route-file-deltas.json).

The retained Pytest review linked 30 changed files to 445 passing
cases and verified the preserved test declarations. The Board reviewer
review matched nine native guides to the final wheel. The Board settings
and reviewer attribution runs passed 87 Vitest and 89 Pytest cases.
The isolated replays resolved the failures seen when Core and Community
shared one Pytest process. The archived summaries include both runs.
[Retained Pytest evidence](inventory/r5-retained-fixture-deltas.json) · [Packaged guides and Board review evidence](inventory/r5-readiness-and-packaged-guides-qualification.json).

The Delivery and validation review matched 40 inherited paths and
one added Readiness module. The current suites passed 289 Core,
321 Community and 144 frontend cases. Thirteen runtime
and documentation files also match the qualified wheel.
[File scope index](inventory/a04-file-review-index.csv) · [Delivery and validation evidence](inventory/r5-delivery-validation-file-deltas.json).

The A1-13 file review matched 17 before-and-after Git pairs.
All 53 frontend and 116 Community cases passed, along with the
TypeScript check. The installed packages completed 38 HTTP checks.
Lite returned typed HTTP 400 responses to all eight metric authoring
requests. Text revisions, the native confidence control, dry-run
and revision history worked across restart. The Community control
authored and exported a metric and previewed a threshold of 76.
Current source tests also exercised historical Lite metrics and adoption.
[Guideline file and installed contract evidence](inventory/r5-guideline-metric-file-deltas.json) ·
[Guideline metric compatibility report](docs/GUIDELINES_CUSTOM_METRICS_DELTA.md).

The remaining 35 file deltas under M01/K17 now have exact Git receipts.
All 489 selected Core cases and 30 Community cases passed. The paired
Readiness benchmark returned five summaries and three reads per mode
in each edition. Both editions reproduced the same duplicate Card ID
error with three Cards per Spec. The isolated Lite stress fixture
completed 12 service reads with zero errors and parity across two scopes.
A04 remains partial for the other authority groups.
[Retained package evidence](inventory/r5-retained-package-deltas.json).

All 33 declarations without a source application path are KEEP and share
the same Git blobs in Community and Lite. In the paired local production
builds, 26 belong to modules outside the build graph. The other seven
belong to five modules with identical rendering measurements. Two of
those modules emit code for sibling exports. All 79 rebuilt Lite assets
match the qualified wheel. The Community comparison uses a rebuild of
the tag, with 46 matching packaged assets. The paired component checks
passed 167 cases in Community and 168 in Lite.
[Build and component evidence](inventory/r5-unlinked-jsx-renderers.json).

The current frontend passed 1,612 Vitest cases across 130 files. The
qualified Lite wheel also passed eight Chromium cases for Delivery and
Onboarding. Delivery used intercepted API responses. Onboarding used
the installed application and browser storage. The review matches the
tag and current Git blobs for 41 files. All 15 changed test files and
22 of 26 production files have fresh test links. Four production files
use retained installed observations. The inherited keyboard issues
remain open.
[Accessibility source and case evidence](inventory/r5-accessibility-file-deltas.json).

**A16 passes.** The user can edit the retained gate settings, read them
back after restart, and observe their native decisions. The audit
reconciled 63 gate contracts, 58 persisted Board Settings paths, 45 typed
gate controls and six separately stored gate configurations. The final
first-start replay reopened both installed editions. In each, the Spec
with three saved architecture classifications started and wrote one
status history entry. The control with one pending candidate returned
HTTP 409 and left its Spec and Cards intact.
[A16 gate effect index](inventory/r5-a16-gate-policy-coverage.json) ·
[Installed architecture start evidence](inventory/r5-architecture-first-start-gate-verification.json).

The integrated audit with replay artifact verification passed at
`1555bd47`. It validated all 33,587 matrix and inventory identities and
their links to 435 evidence paths. The audit checked Task impact reports
and native delivery selection, the architecture boundary editor, the
installed Lineage keyboard captures, the guidance and clipboard replays,
and the cited REST, MCP and storage evidence. It also reproduced the
archived pinned-file audit from Git, checked both installed writer
results against the pinned test sources and wheel archives, and reconciled
the four Spec editor saves with their readbacks after restart. The replay
checked the complete directed endpoint matrix and the paired materialized
graph observations, including the HTTP 503 cognitive inventory responses.
The local replay of the default CI inventory command passed at `9ac050ab`
with the same 33,587 identities and verified all 60 projection cases in
each installed edition from the archived JUnit transcripts.
The acceptance status above also reflects functional cases that still
need separate evidence.
[Integrated inventory audit](inventory/r5-integrated-inventory-verification.json).

The latest 28 November 2026 filesystem check found `D:/tmp` absent.
The R5 JSON reports still contain 3,411 unique SHA-256 references to
that location across 242 reports. The architecture closeout rerun
replaced its missing logs and JUnit files with verified copies committed
under `inventory/evidence/architecture-closeout`. The consistency
snapshot records inventory and evidence-link consistency. The stage
creation comparison now has fresh captures and browser observations in
the repository. Its two tagged wheels were rebuilt with the original
SHA-256 values and the replay used the current qualified Lite wheel.
Fresh New Story accessibility observations, package checks and JUnit
results are now stored in the repository too. The replay rebuilt both
historical Story packages from their recorded source commits and
preserved the previous archive digests for earlier evidence references.
The keyboard import replay in Excalidraw also has fresh captures,
observations and test results in the repository. Both native imports
retained their diagram metadata and JSON payload after restart. The
strict inventory verification passes the recovered Story and Excalidraw
sections.

The installed tagged and Lite CLIs replayed all nine SQLite copy
migrations from the pinned 0.4.2 schema. Six rejection checks preserved
their source and output paths. The qualified Lite wheel also verified a
full backup of 1,789 files and restarted with the restored copy. The
SQLite verifier checked eight archived databases against 1,043 tagged
schema definitions and 15 authorized additions. The archive contains
disposable databases, native migration receipts and the backup manifest.
[Migration evidence](inventory/r5-installed-storage-migration-chain.json) ·
[Schema and backup evidence](inventory/r5-sqlite-schema-object-inventory.json).

The Grafx replay opened read-only copies of 11 catalogs from the tagged,
initialized, installed and restored fixtures. All 123 physical
definitions matched the pinned catalog. The restored fixture comes
from the verified backup run described above. The TypeScript navigation
extractor ran again and found no differences across 1,005 checked
declarations.
[Grafx schema replay](inventory/r5-grafx-schema-object-inventory.json).

Installed Community and Lite passed 32 navigation scenarios across the
two viewports. Both left KG Health visible at the Board URL after closing
the Cognitive Action Center. Both fixture databases passed integrity
checks and retained their recorded Boards and domain counts. A62 remains
partial for the inherited behavior.
[Installed navigation evidence](inventory/r5-installed-navigation-verification.json).

Python 3.12 and 3.13 regenerated the same five tagged frontend
inventories. Three controls rejected an omitted declaration, a changed
API call, and an omitted API module. A shell replay of the CI step
confirmed that a failed inventory command stops the step. The shell
replay stubbed the build and test commands.
[Tagged frontend evidence](inventory/r5-tagged-frontend-inventory-replay.json).

The qualified Lite wheel served all 79 manifest assets over HTTP in a
disposable installation. The verifier compared the served bytes with the
wheel and all 80 packaged frontend files with the reviewed Git tree.
[Installed asset evidence](inventory/r5-current-generated-frontend-review.json).

The historical Task Validation wheel from `c8bc8195` and Lineage wheel
from `16946546` were rebuilt with their original SHA-256 digests. Their
1,409 non-frontend members match byte for byte. The reconstruction used
the qualified backend payload and the committed frontend trees.
[Historical wheel verification](inventory/evidence/historical-wheels/rebuild.json).

The same threshold tests reproduced the three missing accessible field
names with the preceding form blob. All 87 tests in the current Board
Settings and Global Default suites passed. The focused JUnit evidence
is stored in the repository.
[Threshold source replay](inventory/r5-task-threshold-labels-verification.json).

The reconstructed Task Validation wheel served the recorded frontend
assets and exposed all three named inputs. Keyboard saves changed Board
Min Confidence from 74 to 75 and Global Default Max Drift from 39 to 40.
Native REST confirmed the changes, preserved the preceding template
version and retained the unrelated Board settings. The mobile browser
showed both saved values.
[Installed threshold evidence](inventory/r5-task-threshold-labels-verification.json).

The historical Lineage and Task Validation frontend replays covered the
same 309 test files. The full commands ran from the checkout root, so
six files in each run used the wrong working directory for source
reads. Those six files passed all 63 cases when rerun from `frontend/`
with the same revision overrides. The verifier replaces only those
failed file results and checks their collected case identities. It
qualifies 3,188 Lineage cases and 3,191 Task Validation cases. The only
additions are the three threshold accessibility tests.
[Historical full-suite evidence](inventory/r5-task-threshold-labels-verification.json).

The exact historical Task Validation wheel also passed the installed
restart and recovery sequence. The environment was provisioned offline
from the lockfile. The local runtime served 19 MCP tools and eight
resources without Node on its runtime path. The restore verified all
1,789 files, both Board graphs and the synthetic upload through the three
startup and shutdown cycles. The strict Task Validation check now
validates the frontend, browser and recovery evidence together.
[Historical installation and recovery evidence](inventory/r5-task-threshold-labels-verification.json).

The paired KG route replay replaced the missing server and browser
records. Both wheels completed the six view and viewport cases through
keyboard navigation. Four screenshot pairs match pixel for pixel.
The Diagnostics captures record the displayed scheduler and graph
health states.
[KG route comparison](inventory/r5-kg-route-comparison.json).

The installed dialog and Analytics replay exercised 14 Community and
Lite pairs. Ten pairs matched pixel for pixel. Flow Health differed in
its recorded timestamps, Board policy identifiers and approved mobile
date layout. Mobile Onboarding differed behind the overlay and desktop
KG Effectiveness showed different graph diagnostics. Both disposable
fixtures passed SQLite integrity checks and retained the same domain
counts. [Paired dialog and Analytics captures](inventory/r5-retained-dialog-analytics-captures.json).

Both installed editions opened and collapsed the expanded Kanban column
with Enter and rendered the same 11 card titles. The desktop Community
capture showed a card progress update status and the mobile crops
differed by six pixels. Both Guideline editors closed with Escape. The
retained permission component suite passed 28 cases. The disposable
databases passed integrity checks and retained all 11 fixture cards.
[Standalone editor evidence](inventory/r5-standalone-editor-comparison.json).

The installed Spec dialog replay covered six desktop and mobile pairs.
Both editions reached the planning readiness state. Lite returned keyboard
focus to the cancellation and Excalidraw launchers and to Close spec
after dismissing planning validation. Both fixtures retained their Specs
and validation records. [Spec dialog capture record](inventory/r5-installed-spec-dialogs.json).

The installed first-access Terms and Guideline replay captured six pairs.
Both editions enabled Terms acceptance after scrolling, and their
disposable homes contained zero acceptance files after shutdown. Both
Guideline dialogs displayed the active v1.0.0 revision, disabled saving
the existing configuration, and retained the same stored binding.

For a new Board Guideline, the impact dialog focused Close on entry
and lost focus during the automatic preview on both editions and at
both widths. One Tab reentered the dialog, where Shift+Tab and Tab
wrapped in both directions. After Escape, Lite restored focus to the
launcher. Community required seven Tabs on mobile and eleven on desktop
to reach it. Preview and cancellation preserved the empty Board binding.
Enter adopted the exact previewed revision once in each of the four
cases. The two tagged preview screenshots are linked to the impact
dialog declaration.
[Terms and Guideline capture record](inventory/r5-terms-guideline-configuration.json).

The four Spec verification editor comparisons now have their original
server and browser evidence stored in Git. All seven archived files
match their recorded hashes. Both Decision editor pairs matched pixel
for pixel. The Scenario method preview left the stored method unchanged.
The installed save replay then wrote a Decision verification plan and
set the Scenario verification method to `inspection` on desktop and
mobile. Each edition returned HTTP 200 for both writes and advanced
each disposable Spec from revision 1 to 3. All four Specs returned the
same obligation, inspection condition, scope and method after restart.
[Spec verification editors](inventory/r5-spec-verification-editors.json).

The installed Global Discovery replay exercised four pairs of node
dialogs with controlled GET responses for the graph, search, node and
source. Lite opened the result with Enter and Community used the result
row. Escape preserved the search term. The disposable databases passed
integrity checks and retained their recorded Boards and domain counts.
[Global Discovery evidence](inventory/r5-installed-node-detail-modal.json).

The governance gate review reran the nine regression suites on the
qualified source revision using disposable stores. All 153 cases
passed, including all seven cases in the graph runtime suite.
[Governance gate review](inventory/r5-governance-gate-candidate-review.json).

The same checkout replay passed 237 Code Traceability and cognitive
evidence cases and 112 readiness projection cases. The Core and
Community suites used isolated test homes. The raw JUnit files and
terminal records are archived in Git.
[Evidence gates](inventory/r5-evidence-cognitive-gate-candidate-review.json) ·
[Projection gates](inventory/r5-projection-gate-candidate-review.json).

The qualified checkout also passed 418 validation cases, 251 graph
recovery cases, 64 Resource Gate cases, and 58 cases for the final
candidate review. Each report binds the new terminal results to the
original suite declarations.
[Validation](inventory/r5-validation-gate-candidate-review.json) ·
[Graph recovery](inventory/r5-kg-recovery-gate-candidate-review.json) ·
[Resource Gate](inventory/r5-resource-gate-candidate-review.json) ·
[Final gate review](inventory/r5-gate-candidate-final-review.json).

The Delivery Readiness suites passed 254 cases. Across the eight
gate reviews, 1,547 case executions passed and their terminal
records are archived in Git.
[Delivery Readiness](inventory/r5-delivery-readiness-candidate-review.json).

The permission dispatch, cognitive providers, and readiness scope probes
each reproduced five expected results against both the reviewed source
and the installed wheel. The verifier checked the imported module bytes
against the reviewed Git revisions. Full strict verification reached the
27 native readiness scenarios and stopped at their missing historical
JUnit file, `projection-readiness-census-79851dac/core.xml`.
The new replay collected all 27 native scenario selectors and verified
passing results for each. It preserves the first 23 successes and all
four retries. SC19 and SC20 passed through the native runner with a
90-second browser budget while keeping the assertions intact. SC25 and
SC27 passed with the locked `psutil` test dependency in an isolated
overlay.
[Native scenario replay](inventory/r5-projection-gate-candidate-review.json).

An earlier full strict run verified this native replay and the current
test source rechecks. It then stopped at the missing historical failure
log `D:/tmp/r5r74/community-01.log`.
[Historical failure replay](inventory/r5-current-historical-failure-replay.json).

New runs on the recorded historical Git revision reproduced all case
identities and outcomes for Community 01, Core 01 and the separate Code
Traceability end-to-end selection. The completed replay supplies evidence
for all 18 historical run references. Across 439 distinct case executions,
434 passed, three failed, one was skipped, and one reported a setup error.
Six case identities previously recorded as nonpassing passed during the
rechecks. One isolated Card frontend execution covers two references to the
same selector. The verifier checks the full set of case identities, the
listed changes to passing outcomes, terminal exits, and artifact digests.
The report retains the historical paths and digests.

The Core 06 replay used Python 3.12 for the existing AST source formatter
used by the Spec validation hash guard. The historical and qualified Git
revisions generated the same method hash within each interpreter version.
The ten Spec takedown variants, including TS8, passed in one grouped run
on the qualified Lite source. The historical mixed TS8 record remains in
the manifest.
[Archived historical replays](inventory/r5-current-historical-failure-replay.json).

The pre-fix KG Health replay reproduced the missing digest mismatch when
the graph probe exceeded its budget. The parity timeout control passed.
On the qualified Lite source, all 13 focused tests and all 56 Core
boundary tests passed, including Spec takedown TS8. The qualified wheel
reproduced the historical smoke observations with 19 MCP tools, eight
resources, 463 OpenAPI operations and a passing SQLite integrity check.
The pinned-file audit passed for all 5,338 files. Git stores the JUnit
results, server observations and audit. The report retains the original
hash of the unavailable historical wheel alongside the qualified replay.
[KG Health archive](inventory/r5-kg-health-parity-probe-verification.json).

The qualified Lite source passed all 388 standard cases across the five
changed-test groups. A collection replay on the frozen Git commit verified
all 347 retained standard selectors and the installed Delivery opt-in
selector. Git stores the fresh source results and collection. The historical
KG diagnostic and installed Delivery artifacts are checked independently.
The installed Delivery replay passed both browser cases on the qualified
wheel and preserved all four prior evidence records. It used the synthetic
native Delivery fixture from the browser regression run and verified the
fixture digest after replay.

The paired KG Health case passed on pinned Core and qualified Lite. A
controlled graph-metrics deadline suppressed an evaluated digest mismatch
on the historical commit. The same control on the qualified source exposed
the mismatch and cleared it after reconciliation. A separate control
expired the native Global Discovery route and kept digest parity
unevaluated. With a single expiry, the historical source read the
mismatch on a later probe and cleared it after reconciliation. The
original `kg-health-recheck.xml` reference remains in the manifest. The
strict check now validates the fresh paired and controlled evidence.
[Changed test replay](inventory/r5-current-changed-test-verification.json).

The installed declaration review passed all 21 Core and 19 Community
regressions for the 69 reconciled declarations. The replay used the exact
historical wheel digest and the six test files from the recorded Git
commit. The isolated Core harness pointed both edition bindings at the
installed wheel so it initialized the Community tables and triggers.
The proof checks the 1,489 installed members and the recorded import
origins. [Installed declaration replay](inventory/r5-current-declaration-review-reconciliation.json).

The exact tagged and Lite installations replayed all four Requirement
Lint REST routes. The tagged packages refused Review and accepted
Approved. Lite accepted Review and Approved. Each alias returned the
same preflight and replayed the same receipt. The installed Board test
also verified ten gate decisions and validation-cycle projections in
each edition across two restarts. The previous Spec edition's receipt
remained readable, and a submission using its old fence returned 409.
The disposable databases passed SQLite integrity checks.
[REST admission](inventory/r5-requirement-lint-rest-admission.json) ·
[Board and edition replay](inventory/r5-requirement-lint-edition-restart.json).

The controlled KG Analytics replay used the reconstructed historical
Lite wheel with its original digest. Both installed editions matched all
24 controlled responses and six pagination requests. The three archived
JSON files reproduce their original SHA-256 values.
[Analytics evidence](inventory/r5-analytics-transport-replay.json).

The installed Analytics file review now has a fresh capture from the
exact historical wheel. It verified all 11 metrics, the Board and agent
access rules, the UTC boundaries, and matching requirement and Decision
rows for the operator and the assigned agent. The recovered frontend
proof selects the same 20 Analytics and Scope Progress suites and all
114 passing cases from the archived release run. The historical file
guard also rejected all five changes before their reviews were recorded.
[Installed Analytics file review](inventory/r5-analytics-file-review.json).

The installed Knowledge and Q&A replay matched all 72 responses across
the tagged packages and the reconstructed historical Lite wheel. It
covered 15 operations across Ideations, Refinements and Specs. Both
disposable stores passed SQLite integrity checks and returned the same
18 populated reads after restart. The strict check verifies the literal
request paths and the content hashes from each edition. The new synthetic
records have their own response fingerprints, and the historical
fingerprints remain recorded.
[Installed Knowledge and Q&A replay](inventory/r5-stage-rest-knowledge-qa-replay.json).

The installed Stage mutation replay matched 71 responses across the two
editions and repeated 17 reads after restart. After turning off the
legacy same-author setting, the tagged packages refused all three
same-author answers and Lite retained them under R02. Nine focused source
tests passed with the historical Lite wheel. The archive retains the
original evidence references and records the new synthetic fixtures.
[Installed Stage mutation replay](inventory/r5-stage-qa-mutation-history-replay.json).

A diagnostic run examined 81 verification sections and found 50 that
referred to missing files. The Story Intake replay now covers all 70
cases across 15 operations on both historical installations. Each
fixture repeated nine unchanged reads after restart and passed SQLite
integrity checks. Both editions preserved native offset and UUID ordering
with tied timestamps. The replay records the historical dispatcher's
shutdown deadline misses and its subsequent settlement. The 55 Core
tests and 85 Community tests passed against the historical Lite wheel.
[Installed Story Intake replay](inventory/r5-story-intake-rest-replay.json).

The Spec preset correction wheel and the pinned file audit reproduce
their original SHA-256 digests. Comparing both original wheels verified
that the permission declaration and wheel record account for the entire
1,490-member package delta. The installed regression reproduced both
manifest mismatches on the earlier wheel and passed all three cases on
the corrected wheel.
[Historical wheel verification](inventory/evidence/historical-wheels/rebuild.json) ·
[Spec preset manifest evidence](inventory/r5-spec-preset-manifest-verification.json).

The installed REST witness replay passed all 13 selected tests and
recorded the expected response statuses for 25 operations. The 312-case
replay recovered the original suite selections and test observer digest.
One static Code Traceability case needed the pinned CLI source file in
the disposable checkout and passed when repeated with all six inputs.
Both editions matched across 33 Preset cases, including the five reads
after restart and the imported preset timestamp refresh. Both original
Spec Preset wheels returned equivalent responses across all three routes
and identical OpenAPI documents with 463 operations. The source and
installed Spec Preset suites passed 28 and 25 cases, respectively.
[Installed REST witnesses](inventory/r5-rest-regression-and-preset-evidence.json).

Both installed editions reproduced all 55 historical Card and Spec REST
response fingerprints across 17 operations. Eleven responses remained
identical when read again after restart, and both disposable SQLite
stores passed integrity checks. The original 102 installed tests and 12
source tests passed. The six historical scripts retain their original
SHA-256 digests in Git.
[Card and Spec replay](inventory/r5-card-spec-native-rest-replay.json).

Both historical editions reproduced the 50 Agent and Board administration
response fingerprints. The Lite replay verified credential issuance and
rotation with redacted payloads. The cold Board deletion replay matched
the historical regression and preserved the surviving grant and share.
The recovery used two fixture copies. It moved the retry time forward on
one copy to verify deferral and used the original due time on the other
copy to verify completion after explicit initialization and restart.
All 65 installed tests and the source checkout origin test passed. The
seven original runner digests are verified in Git.
[Agent and Board administration replay](inventory/r5-agent-board-admin-rest-replay.json).

The installed wheel replayed Spec completion on two disposable Boards
with the same unfinished criterion and scenario. The Blocking policy
refused completion through REST and MCP after restart. Advisory allowed
completion through MCP. After changing the Blocking Board to Advisory and
restarting, REST completed the previously refused Spec with the same
progress facts. This adds direct evidence for the A16 Spec delivery gate.
[Spec delivery policy replay](inventory/r5-spec-delivery-policy-restart.json).

The predecessor admission case passed separately using the exact
historical Community wheel and a fresh Core 0.4.2 build from the recorded
commit. All 930 Core package members matched the source export. The fresh
build has its own wheel digest.
[Predecessor admission replay](inventory/evidence/gate-reviews/projection/predecessor-admission/replay.json).

The retained test source replay passed all 65 variants across 52
declarations at the recorded commit. The strict source check matched the
collected selectors, test blobs and JUnit results in the archive.
[Retained test source replay](inventory/r5-current-test-blob-recheck.json).

The qualified Lite wheel passed all 213 bound gate cases across 74
selectors and 63 gate contracts. The Core fixtures resolved both
packages from the isolated installation and used disposable databases.
The three Board Settings frontend suites passed 137 cases. Their current
JUnit reports and test inputs are linked in the inventory. A16 remains
partial for the wider persisted policy decisions.
[Gate replay](inventory/r5-gate-test-execution.json) ·
[Board policy coverage](inventory/r5-a16-gate-policy-coverage.json).
[Dialog and Analytics comparison](inventory/r5-retained-dialog-analytics-captures.json).

The installed Metrics opt-in and Board menu panel comparison added four
tagged screenshots for one renderer. Both editions ran the keyboard
dismissal and the settings refresh on desktop and mobile. Consent stayed
Off, and the four visual pairs differed only in the Lite Close focus
outline. The screenshot inventory now binds 129 declarations to 364
tagged captures.
[Installed Metrics panel evidence](inventory/r5-metrics-panel-visual-pair.json).

The qualified Lite wheel also replayed all 58 typed Board Settings paths
across a restart. REST and MCP agreed on the policy effects for all 13
tracked planning components. Partial edits preserved unrelated values
and the control Board. The installed service rejected a stale Flow
Health revision and both invalid setting values. A16 remains partial
across the wider gate set.
[Installed Board policy evidence](inventory/r5-a16-gate-policy-coverage.json).

The [acceptance register](inventory/acceptance-cases.csv) covers the 68
initial requirements and the 24 cases from the
[R5-A1 addendum](PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md).
Each checkpoint identifies the tested behavior and build.

The tagged and Lite expanded Kanban columns matched pixel for pixel in
desktop and mobile runs. The paired Guideline editor captures verify
draft text and keyboard dismissal. Tagged Presets captures document the
R04 menu change. The standalone adapter left Share out of both menus.
The census now binds 118 reviewed UI declarations to 340 tagged captures.
[Standalone editor and menu evidence](inventory/r5-standalone-editor-comparison.json).

The installed comparison added desktop and mobile captures for Spec
cancellation, planning validation and Excalidraw import. The forms opened
and closed without altering the disposable Specs or their validation
records. The census now binds 121 reviewed UI declarations to 346 tagged
captures.
[Installed Spec dialog comparison](inventory/r5-installed-spec-dialogs.json).

The Terms of Use and Board guideline configuration captures cover both
viewports. The Terms scroll gate enabled the acceptance button while the
test sessions stayed unaccepted. Closing the guideline dialog preserved
the adopted revision and binding. The UI inventory now links 123
reviewed declarations to 352 tagged captures.
[Installed Terms and guideline comparison](inventory/r5-terms-guideline-configuration.json).

The expanded Kanban captures now bind the tagged pagination wrapper.
The Global Discovery replay adds four pairs for the node detail dialog
and source lookup, using controlled read responses in the installed
editions. The UI inventory now links 126 declarations to 356 tagged
captures.
[Installed node details](inventory/r5-installed-node-detail-modal.json) ·
[Expanded Kanban](inventory/r5-standalone-editor-comparison.json).

The installed Spec comparison added four pairs for decision verification
and scenario methods. The decision editor matched exactly at both
viewports. Both installations offered the same method options and
preserved the stored Draft Spec. The UI inventory now links 128
declarations to 360 tagged captures.
[Spec verification editor comparison](inventory/r5-spec-verification-editors.json).

The tagged Community and R5 both route a new report for an in-progress
Bug linked to a Spec to the Delivery tab. The human submission form and
the legacy impact, Learning and evidence selection editors have identical
Git blobs in Community `v0.4.3` and R5 `299b8423`. The R5 tests passed
all 23 cases for those four components. The CardModal run passed 92 of 95
cases, and the three failed Spec-context refresh cases all passed in a
serial retest with a 30-second test timeout.

Both installed packages rejected creation of a Task without a Spec with
HTTP 400. Bug creation also requires an origin Task linked to a Spec.
The isolated stores contained no legacy unlinked cards, so the installed
comparison did not reach those editors in the legacy report. The tagged
and Lite fixture stores ran separately and the six source fixture
database hashes stayed unchanged. Existing installed evidence covers
the successful linked report and audit readback.
[Installed human delivery report](inventory/r5-installed-human-delivery-verification.json).

The installed Community and Lite packages retained their Board impact
evidence settings after two restarts. Required mode returned HTTP 409
for a missing declaration and the schema returned 422 for an invalid
path. Both refusals preserved the Card. A valid declaration persisted
with the execution report. Advisory mode admitted the report and wrote
one warning to the activity log. The off-mode control admitted the
report without a warning. Restoring required mode blocked a fresh Card
again. The fixture seeded execution status in isolated databases before
the first restart. All policy changes and observed moves used native REST.
The tagged installation files matched their installed RECORD checksums.
The previous installed comparison checked those same packages against
the tagged wheels before the archives disappeared from the build folder.
[Impact evidence restart comparison](inventory/r5-impact-evidence-paired-restart.json).

The gate matrix records separate closeout contracts for active architecture
findings and unresolved propagation. The five selected Core tests passed
again against the R5 source and a fresh installation of the rebuilt wheel.
The rebuilt wheel in `dist` matched the qualified SHA-256. The cases cover
continued refusal after acknowledgement, successful closeout after a
clean findings run and the unresolved propagation refusal when mandatory
resources are present. The checked-in runner selects the original case
identities and writes new logs and JUnit files to an isolated output path.
[Architecture closeout evidence](inventory/r5-architecture-closeout-gate-verification.json).

The pinned replay matched 21 inventory artifacts, including the full Git
file census and the 77 gate and setting rows. The HTTP inventory now binds
424 OpenAPI operations with their parameters, request bodies and responses.
It also records the eight framework registrations and the 202 readiness
requeue outside OpenAPI. Registered dependency callables are recorded for
all routes. The UI inventory links 20 reviewed declarations to 16 tagged
captures. The CI verifier rejected nine injected inconsistencies in the route
and capture metadata. A02 remains open for the rest of the rendered UI
bindings and the semantic coverage review of domain and gate candidates.
[Baseline inventory replay](inventory/r5-baseline-inventory-replay-verification.json).

The UI inventory now binds 24 pinned declarations to 18 baseline captures.
The new bindings cover the Lineage dialog and its rendered nodes, the Spec
Mockups view and the Resource Gate disclosure. Both retained desktop pairs
were checked against the recorded Community and Lite runs. The Lineage
pair matches pixel for pixel. The mockup pair reproduces the recorded 1,457
changed pixels. A02 remains partial across the remaining UI and semantic
gate inventory.
[Baseline capture bindings](inventory/ui-baseline-captures.json).

The rendered inventory now binds 35 pinned declarations to 24 captures.
The Analytics coverage table and Spec detail capture now point to the
Analytics components that render those views. The Spec editor points to
its Resources capture. The added bindings include the stage tabs, Board
sidebar, Global Default actions, populated Kanban cards, test scenarios,
Bug traceability, attachments and Knowledge Workspace. The Spec editor's
Coverage tab was verified separately on the installed editions.
[Reviewed baseline UI bindings](inventory/ui-baseline-captures.json).

The actual Spec Coverage tab now has its own tagged capture, bringing the
rendered inventory to 36 pinned declarations and 25 directly bound
screenshots. Both installed editions showed planning coverage and the
persisted requirement in the delivery matrix at 1440 × 960 and 390 × 844.
The Lite tab opened with Enter. Both editions reported unavailable graph
details and unconfirmed delivery for this fixture. The Lite capture shows
the reference gate and the keyboard focus indicator. A02 remains partial.
[Paired Spec Coverage evidence](inventory/r5-spec-modal-coverage-verification.json).

The rendered inventory now binds 39 pinned declarations to 27 tagged
screenshots. The added bindings cover Story Mockups and the Ideation
Knowledge modal and tab. All four Community and Lite pairs were compared
without masking at 1365 × 900 and 390 × 844. Story differences are confined
to the bottom 122 desktop pixels and 116 mobile pixels. Ideation shows the
Lite Evaluating action along with differences in the resource ID and queue
state. A02 remains partial.
[Entity detail comparison](inventory/r5-knowledge-resources-verification.json).

The paired Refinement check exercised populated Details, answered Q&A and
Knowledge in the retained Resources panel. It matched all four mobile
screenshot pairs and measured the three desktop pairs without masks.
The two panel bindings bring the tagged UI census to 41 declarations
and 29 directly bound captures. Both editions passed the mobile
keyboard route and the REST readback of the same fixture content.
A02 and A62 remain partial. A59 and A60 remain checkpoints.
[Refinement detail evidence](inventory/r5-refinement-detail-visual-verification.json).

The tagged UI census now binds 48 declarations to 32 screenshots. The
seven added bindings cover the Spec Project Structure panel and its Task
and Code Evidence references, the Refinement research decision ledger, and
the Spec Decisions tab with a visible predecessor and rationale. All six
images in the three installed Community and Lite pairs matched the digests
recorded by the restart and readback check. A02 remains partial.
[Tagged UI bindings](inventory/ui-baseline-captures.json) and
[Brownfield and decision evidence](inventory/r5-brownfield-decision-verification.json).

The pinned Community registry binds 168 models and 168 SQLite tables
to source declarations. The domain inventory now includes the 166
previously omitted declarations and records 2,250 columns, 276 foreign
keys and 87 ORM relationships. The installed wheel matched those
definitions and all 1,043 original SQLite objects in memory. Its 15
additional objects matched the previously qualified storage upgrades.
The evidence covers relational definitions and leaves the broader
domain, gate and UI review open under A02.
[Relational inventory verification](inventory/r5-relational-domain-verification.json).

The gate matrix now records all four pinned Code Traceability phases and
their Board fields, defaults and native validators. The source replay
evaluated 138 status pairs across Refinement, Spec and Card. It identified
two authorized additions to the phase selector. Direct Refinement completion
runs the Evidence gate, and direct Spec start runs the Evidence disposition
gate. The two Card phase selectors and all four native blocker methods
matched the tag. The replay matched the 77 existing gate and setting rows and
generated the four new rows. All 17 native evaluator and 43 selected REST,
MCP and delivery checks passed. A02 and A16 remain partial.
[Code Traceability phase evidence](inventory/r5-code-traceability-phase-inventory.json).

All 54 tagged MCP documentation URIs remained readable in the installed
internal catalog. Forty-one bodies matched the tagged digests, and thirteen
carry changes traced to their source-file matrix rows. Two references now
retain the tagged instructions for external Requirement Lint analysis and
reloading Board policy under the Task validation fence.

The installed public host listed 19 tools and eight guides with zero guide
body reads during listing. All eight native reads matched their
schema-validated `pulse_read` fallback responses, versions, digests and
declared budgets. The public list contains no legacy documentation URI.
Twenty focused MCP and catalog tests passed. These results link evidence
to all 54 documentation exposure rows under M02.
[Installed documentation catalog audit](inventory/r5-mcp-operational-catalog-verification.json).

The [R5-A1 crosswalk](inventory/r5-addendum-crosswalk.csv) ties the 15
addendum entries to pinned symbols, consumers and test targets. The first
pinned run passed 78 Core and 50 Community tests for code traceability,
project structure and decision history. The pinned frontend passed 115
additional cases across architecture, guidelines, Design System and
mockups. The same 50 Community cases passed on Lite after adapting a
source inspection to the moved adapter. A69–A91 have recorded checkpoint
evidence. A92 remains pending until the final candidate audit reconciles all
UI, REST, MCP and storage deltas with the matrix and completes the associated
test runs.
[Code intelligence baseline and test scope](docs/CODE_INTELLIGENCE_PRESERVATION.md).

All 15 R5-A1 matrix entries link directly to 26 reports covering their
recorded checks. CI verifies the pinned file references and rejects missing
addendum entries, missing links and missing reports. Regenerating the
coverage index restores the declared links from the crosswalk.
[R5-A1 crosswalk](inventory/r5-addendum-crosswalk.csv).

The frontend source audit verified all 736 original source paths. It matched
673 identical paths, 63 modifications and 6 additions to the pinned tag and
matrix. The current installed REST registry retains all 425 original
operations, including the internal readiness requeue outside OpenAPI, and
registers 39 classified additions. The installed comparison accounts for
18 changed operation declarations and 18 changes to existing component
schemas. The approved optional Decision fields retain their declared types,
and the Spec-scoped progress response includes the typed completion gate.
The original Guideline export resolves to the same wire schema.
The audit rejected an extra property, a missing proof field, a changed
field type and a missing original route. Both installed Decision coverage
tests passed.
The installed Pulse Lite public MCP endpoint lists exactly 19 tools and
8 resources. All 38 published input and output schemas validate. The A44
preservation crosswalk covers 290 tools from the pinned `v0.4.3` catalog.
Of those baseline tools, 181 have verified REST destinations, 107 map to the
19 public tools and two were authorized for removal. All input binding
follow-ups are recorded. Functional qualification remains open under A92.
[Frontend source audit](inventory/ui-preservation-source.json) ·
[Installed REST diff](inventory/r5-a92-installed-rest-contract.json) ·
[Installed MCP crosswalk](inventory/r5-installed-mcp-crosswalk.json).

A46 passed for the 19 public MCP tools. All 234 errors observed in the
selected runs matched their published output schemas. Across the 15 writer
families, the tests observed 79 identical replays and 29 typed conflicts
when a request ID was reused with a changed payload. The four read tools
added 38 validated errors in 93 calls on the current wheel. The wheel
comparison links the prior writer runs to the current installation.
[Installed MCP error and replay evidence](inventory/r5-mcp-error-and-replay-qualification.json).

A47 passed for all 14 public MCP mutation families that use an expected
revision. The installed client observed 28 pairs of overlapping calls with
distinct request IDs from the same revision. Each pair returned one success
and one retryable typed conflict. All 56 responses matched their published
schemas. The scenario retest verified the one persisted revision and the
absence of a losing receipt. The relation retest verified persisted removal
through REST and replay through MCP.
[Installed optimistic concurrency evidence](inventory/r5-mcp-optimistic-concurrency.json).

The current installed CLI preserved all 1,043 tagged SQLite schema objects
through three copy upgrades from format 408 to 411. It refused direct startup
on the disposable legacy home with `STORE_INCOMPATIBLE`, kept its file list
and database hash, and refused an upgrade over an existing output.

The auto-initialized runtime passed restart and ran again after restoring a
1,681-file snapshot, preserving the Board identities and authenticated access
to REST and MCP. Explicit initialization qualified a second full backup with
937 verified files, including the Board and Global Discovery catalogs and
an upload. The recovered catalogs match the tag's 97 tables and 11 embedding
spaces per Board and 11 tables and four spaces for Global Discovery. The CLI
refused to restore over an existing directory. The focused
installed suite qualified 121 tests, including two that passed in a serial
retest after a subprocess timeout during the initial run.
[Installed storage checks](inventory/r5-a92-installed-storage.json).

The inventory and coverage index contain the same 30,393 classified IDs.
CI regenerates the matrix classifications and checks each disposition,
authority and justification. The REST inventory now agrees with the matrix
on all 433 tagged registrations, including the 39 rows with stale dispositions.
A fresh run from byte-preserving archives of both tags reproduced 27 inventory
and matrix artifacts. The installed audit matched the eight framework handlers
and recorded 464 application registrations.
[Inventory consistency evidence](inventory/r5-inventory-consistency.json).

The file audit compares all 5,338 pinned blobs to their candidate locations.
It verifies byte-identical KEEP files and exact M01 namespace rewrites by
their recorded hashes. The matrix now explicitly covers the consolidated
Core manifest and lock, the Mermaid build commands and the reviewed fixture
changes. Reviewing the 34 test files with additional edits classified 53
file and test rows. The updated file audit verifies all 84 remaining M01
follow-ups against exact Git modes and blobs, assigning more specific plan
authority to 58 of them. The paired embedded frontend audit reverified the
32 generated-file reviews against the installed wheel, the embedded Git
tree and a clean rebuild. It matched 30 superseded chunks to reachable
replacement chunks and verified all 80 Lite package files, including the
distribution manifest. The two local servers returned 157 verified assets
and entry points in total. Chromium rendered the persisted Excalidraw
scene in both editions and the packaged Mermaid preview in Lite. All 60
focused architecture tests passed. A03, A04, A68 and A92 remain open for
the behavioral and cross-surface evidence.
[Pinned file delta audit](inventory/r5-pinned-file-delta.json).

The coverage index now links 11,294 entries to an individual Git
file comparison. The source results contain 4,639 files, including
2,232 identical blobs and 2,407 recorded namespace rewrites.
Every result carries the pinned blob, candidate blob, both Git modes and
the destination path. The matrix generator reproduced all of the links, and
CI compares the committed results to a fresh verification. The inventory
verifier rejected a missing source link, a link on a runtime test declaration
and an incorrect pinned blob. This gives 10,562 entries their first
evidence link. The links establish source preservation. A03, A04 and A68
remain partial, and A92 remains pending for the behavioral evidence.
[Source results](inventory/r5-pinned-source-results.csv) and
[verification scope](inventory/r5-source-preservation-verification.json).
[File review and targeted verification](inventory/r5-m01-file-review.json).
[Current embedded frontend evidence](inventory/r5-current-embedded-frontend-verification.json).

The declaration audit compared 1,277 pinned domain and gate entries inside
files that need more than a whole-file comparison. It matched 1,191
declarations after the recorded namespace rewrite and gave 1,024 entries
their first source evidence. Each record binds the original declaration
line and Git blob to the candidate destination. CI replays the comparison
from the pinned tags.

The matrix now records 13 reviewed deltas for moved Story and context
helpers, Board-scoped Card dependencies, and the graph scan's relocated
package paths. The focused suites passed 65 cases, including Card context
with a foreign dependency. An empty Core scan
returned the blocking source-unavailable diagnostic. The audit leaves
69 differences on KEEP entries for individual review. A03, A04 and A68
remain partial. A92 remains pending.
[Declaration comparison](inventory/r5-pinned-declaration-results.csv) and
[verification scope](inventory/r5-source-preservation-verification.json).

The lifecycle review reconciled 26 more declaration differences with the
approved deltas. It covers native Spec Validation from Review, the frozen
Checklist, lint and Guidelines scope, advisory reviewer separation, and
completion previews. The original readiness test assumed that Review
preceded validation. Its updated cases verify that Review can be ready to
conclude, and that the projection gives the submit action only to authorized
callers. The corrected Core selection passed 263 cases and the Community
selection passed 115. The OpenAPI comparison verified the three affected
schema declarations and preserved their required fields. The declaration
audit still has 43 KEEP differences to review.
[Lifecycle declaration review](inventory/r5-lifecycle-declaration-review.json).

The boundary review reconciled 24 declarations for packaging, ownership,
source scanning and authorization. The import gate had accepted the checkout
root with zero files scanned. It now resolves the Core package from the
checkout, source directory and package path. All three scanned 900 files.
The four added regression cases cover both checkout layouts and empty or
malformed scans. The focused selection passed 251 Pytest cases.

The separate Core wheel test was skipped because R5 builds one Lite
distribution. The installed ownership command passed against the actual
Lite wheel, and the manifest gate verified its 46 required resources
against the wheel RECORD. CI runs the installed ownership command against
its freshly built wheel. The declaration audit still has 19 KEEP
differences to review.
[Boundary and authorization review](inventory/r5-boundary-declaration-review.json).

The resource review reconciled the remaining 19 differences in the pinned
Python domain and gate declarations. The 161 passing cases cover direct and
inherited Knowledge snapshots, scoped graph reads and cache filters,
Decision history, native Card lists, Code Evidence receipts, and legacy and
Mermaid diagram storage. The OpenAPI comparison kept all previously required
fields and lineage relations. It verified the optional derivation and
Decision fields and the added `corrects` relation.

The declaration audit now finds zero changed KEEP entries in its scope.
CI also rejects a changed KEEP declaration when the saved comparison matches
Git. The negative control reproduced that case for `LineagePathStep`.
A04 remains partial pending the wider delta review.
[Resource and graph declaration review](inventory/r5-resource-declaration-review.json).

The frontend comparison matched 740 of 743 named declarations previously
classified KEEP in 28 changed TypeScript files. The three reviewed deltas
concern the Guidelines custom metric link, progress in the Spec coverage
panel, and the validation response status. The matrix now records their
authorized scope. All 68 cases passed across the five focused Vitest files.
The wider A04 acceptance remains partial.
[Frontend declaration review](inventory/r5-ui-declaration-review.json).

CI now runs the named-declaration check on committed frontend files with
the locked TypeScript compiler. It matched all 740 KEEP declarations in
28 changed files. Isolated candidate commits confirmed rejection of a
changed declaration, a missing declaration and a re-export from a changed
source. A comment-only edit passed. The shared symbol extractor replayed
all 3,762 baseline UI rows and the four unchanged test and API inventories.

The CI job now fetches both pinned upstream tags and runs the Git file
audit in strict mode. A clean shallow checkout fetched both tags and passed
the inventory and file checks on the committed candidate. Three isolated
mode changes triggered the expected failures for a KEEP file, an M01 file
and a previously reviewed file. Each run retained its diagnostic report.
[Strict file audit evidence](inventory/r5-pinned-file-delta.json).

The narrow lineage test reproduced a clipped Dependencies button on the
previous wheel. The corrected wheel passed all five installed Chromium
scenarios and 37 focused frontend cases. On the pinned tag, the three
original lineage scenarios passed. The five graph source tables matched
before and after the current browser run. The bundle audit verified all
80 packaged frontend files and their 32 updated file reviews.
[Narrow lineage evidence](inventory/r5-lineage-narrow-verification.json).

On the current wheel, the selected node and stage legend remain separate
at 320, 390 and 430 px in both dialog layouts. The regression also covers
the separate status legend and minimap and the keyboard path to a Spec
detail at 320 × 440 px. All five installed Chromium cases and 37 focused
frontend tests passed. The five persisted graph source tables matched
before and after the browser run.
[Lineage overlay evidence](inventory/r5-lineage-overlays-verification.json).

The frozen Community run at `8971081d` reached pytest shutdown with its file
descriptors exhausted and could not write JUnit. The replacement run uses
fixed sources and a new process per group of whole test files. The broad selection finished all
33 groups with 7,784 passes, 73 failures and three skips in 7,860 cases.
Each of the 73 frozen failures passed its targeted retest on the applicable
corrected tree. The counts above describe the original frozen run.
The selection omits 14 Community e2e or stress cases, six of which passed
separately.

The fourth Community group passed 253 cases and exposed one setup failure.
The Board-erasure fixture now registers the native relational projection
fence used by the runtime. Its isolated retest passed the original check
that guarded assessment, checklist and decision rows are purged before
the Board cascade flushes. The combined relational and physical erasure
regression selection passed all 26 tests. The fifth group hit the nested
five-second Vitest timeout in the SC17 Card header refresh case. An isolated
retest on the same frozen commit passed SC17 with the original command
and timeout. The sixth group passed all 260 cases.
The two seventh-group failures came from a fixture that issued its signed
health probe before finalizing the verification basis. With a real probe
reserved, signed and published after those writes, both cases passed in a
50-case regression selection. Projection debt remained visible while current
proof admitted Test Card closeout. Substantive cognitive debt blocked closeout
without a partial delivery record. The eighth group passed 230 cases and
recorded six failures across Delivery batch, contributions, progress and
readiness authorization. All six reproduced in an 83-case R5 control.
All 83 passed across two subsequent retests. Batch and progress used the
native transaction boundary and the persisted Spec version as the baseline.
The contribution rollup fixture initialized native verification state.
Readiness ran the same 22 or 24 SQL statements after adding 30 Cards.
The ninth group passed 252 cases and recorded five failures in readiness
rejections and delivery selection. All five reproduced in the 30-case R5
control and on the pinned tags. With native verification state initialized,
three scope and selection cases preserved their frozen history and projected
only current credit. The other two cases verified the existing typed
rejection for removed or conflicting scenario bindings. Repeated copies of
one identical result contributed a single fact. All 41 cases in the
combined Community retest passed.
The tenth group passed 252 cases. Both failures passed in a 12-case retest.
The signed rollup fixture published a result for the adopted scope before
selecting its evidence. The ORM census matched the exact metadata digest
of the 168 inherited tables and the complete 172-table Lite metadata
with the four approved additions.
The eleventh group passed 252 cases and recorded four failures and one
skip. All four failures passed in the focused retests. The checks now
locate the graph adapters and lifespan code in the monorepo, pin the
Pulse Lite release label and match the reconstructed closure report.
The twelfth group passed 240 cases. Both failures passed after pinning the
retained v10 manifest. The tag and Lite had identical SQL for all
119 triggers across the 39 inputs. The thirteenth group passed all
258 cases and the fourteenth passed all 251. The fifteenth passed 244 cases.
Its source guard still expected the old package path. The monorepo-aware
guard checks the imported Grafx provider against this checkout. All 42 tests
in the provider's real Grafx active-set module passed in the retest. The
sixteenth group passed all 257 cases.
[Community test run and logs](inventory/r5-community-sharded-qualification.json).

The seventeenth group finished with 235 passes and the same six failures
reproduced in a focused R5 control. The credential audit had reported no findings
from an empty legacy path. It now scans the Lite package and matches
the exact reveal-once callback moved by the CLI initialization split.
The CLI tests use a disposable Lite SQLite path and verify the actual
credential delivery callback. The terms tests pin the isolated Lite home
and check that the legacy home stays untouched. All 20 focused cases passed.
An independent install matched the wheel to its source and repeated the
audit with all 11 governed findings and zero violations. The same package
passed initialization, restart, authenticated reads and full backup recovery
in the disposable Lite home, with 19 tools and eight resources.
[Credential audit and data-home verification](inventory/r5-lite-credential-surface-verification.json).

The eighteenth group passed 252 cases. Its two failures came from static
checks opening the former Community package path. Those checks now inspect
the imported Lite modules and retain the original boundary and lifespan
assertions. The nineteen focused graph-event cases passed from source and
from the installed wheel. The nineteenth group passed 256 cases and skipped
one. Its failure came from the WAL safety scanner opening the former
adapter path. The same assertion passed on the pinned Community tag. The
Lite scanner and close-guard retest recorded seven passes and one skip
from source and from the installed wheel.
The twentieth group passed all 229 cases. The twenty-first group passed
256 cases. Its four failures reproduced in the independent Lite control.
The Grafx measurement driver now resolves the consolidated Lite and Core
source trees. A disposable run wrote and reopened 128 rows in each vector
index and returned ten hits per query. The host check verifies the
Lite-owned public listener.
Two health probe failures also reproduced on the pinned tags. When Windows
returned the same monotonic timestamp twice, subtraction yielded a value
above the 350 ms limit by floating-point rounding. The probe now passes at
most 350 ms to the observation scope. The source selection passed 45 tests,
including the four failures and the fixed-clock regression. The 13 installed
health and host tests passed. The installed audit confirmed 457 REST
registrations and 19 public MCP tools.
The twenty-second group passed 231 cases. Two inherited business-rule
cases lacked a native reservation before issuing the signed report, and
four continuous Draft-to-Done cases used the unconfigured default database
for that reservation. The six reproduced on the pinned tags and passed in
Lite from source and the installed wheel after composing the fixture's
reservation port and publishing proof through the native currentness store.
In group 23, six verification fixtures on the tags and the Lite control
called the native report issuer without a reservation. The corrected
fixtures use the currentness store and passed from source and the wheel.
Mixed reports retained criterion-specific proof, partial telemetry earned
no coverage, and a freshly signed report for the older scenario could
not satisfy the revised scope. Both variants of the graph endpoint
case passed in independent runs of the tags and Lite.
In group 24, the partial-coverage fixture now reserves and publishes native
verification before asserting inherited business-rule coverage, unexecuted
integration scenarios, and REST and native MCP agreement. The fixed source
and isolated wheel passed. The graph clean rebuild passed the original test
on both tags and Lite. The current unified distribution identity test passed
from source and the installed wheel.
The runtime worker audit now resolves the relocated Core processors and
both Lite application entry files. The installed audit scanned all three
locations and detected a controlled forbidden worker import. Seven Core
worker checks and 33 focused Community checks passed, including the
original adapter ownership and guideline resource scenarios. The full
six-case group 28 retest also passed.
The relocated diagnostics wrapper passed SC25 instrumentation and parity,
SC26 overload isolation and SC27 diagnostics on the combined repository.
Three startup and distribution cases passed from source and the installed
wheel. A second serve left the active owner's queue untouched, init
preserved the existing credential handoff before opening the database,
and the wheel exposed the Lite command and omitted the retired recovery command.
The restored offline smoke and projection oracle passed from source and
the isolated wheel. The smoke verifies both the native MCP catalog and
the public Lite catalog of 19 tools and eight resources. The full source
release matrix passed SQLite fresh, repeat, recovery and concurrent startup
and agreed across five projection families. Both group 27 cases passed in
a 148-case source run and a two-case isolated wheel run. Native REST can
issue and publish the authenticated HTTP replay and return the same
acceptance on exact retry. The verified manifest identifies the run for
scenario currentness, and delivery still requires matching source revisions.
Resetting operational scenario status preserves the authored Spec version,
invalidates the former passing result and retains the existing history.
The complete current group 27 rerun passed all 244 cases.
[Community qualification](inventory/r5-community-sharded-qualification.json).

The frozen Core run at `8971081d` finished with 15,483 passes, 306 failures,
five errors, 17 skips and two deselections. Its JUnit classifies the
failure and error cases across 141 modules. The later 66-case gate run
passed all six modules responsible for 32 of those failures.
[Core qualification evidence](inventory/r5-core-and-opt-in-qualification.json).

Fifteen selectors in the frozen failure set no longer collect on R5. The
replacement ledger pairs each with its verified current test, covering
same-author Q&A and audit, the Spec validation gate in Review, and active
Card filtering for scenario coverage. All 78 cases in the four affected
modules passed in source and in the isolated installed wheel.
[Retained test replacements](inventory/r5-retained-test-replacements.json).

The isolated Core retest checked all 296 still-collected selectors from the
frozen failure set on commit `4f40876d`. It recorded 151 passes, 144 failures
and one skip. All 76 additional cases in the modules with changed selectors
passed in the same retest. The retained results identify the original and
current cases by selector and record the later native manifest correction.
The Core suite remains open for release qualification.
[Exact Core retest results](inventory/r5-core-historical-failure-retest.json).

The relocated Core verification passed all 356 cases across 22 modules.
The tests use the paired checkout resolver to locate production source and
retain all 981 assertion expressions. The run passed 28 selectors that
failed in the previous Core retest. The native compaction suite passed 18
of 21 cases after aligning its test expectations with the pinned 290-tool
catalog and two retained lazy document versions. The three remaining
failures reproduce on the tag and on R5. Both ship the same native guide
at 12,276 characters against the existing 11,250-character limit.
[Core source and native compaction evidence](inventory/r5-core-relocated-test-qualification.json).

The later native bootstrap revision passed the existing 11,250-character
limit with 11,116 characters. Its installed MCP initialization used
2,491 tokens, down from 2,744. All 24 referenced resource bodies matched
the preceding wheel when fetched over MCP. The native compaction and
budget tests passed with the pre-flight, security, projection and integrity
checks. [Native bootstrap verification](inventory/r5-native-bootstrap-budget-verification.json).

The native scenario tests passed all eight focused creation and edit cases
with a fixture that grants the corresponding permissions. Five graph
cases passed through the real queue worker after the fixtures supplied
stable Spec child IDs and an empty architecture source and decision
history. A persisted `done` Spec populated the Canonical layer and all
four nonfinal states populated only the Working layer. The pinned tag
and the earlier R5 checkout both reproduced five separate failures in
legacy scenario repair and FastMCP validation error locations.
[Scenario and Canonical layer evidence](inventory/r5-core-scenario-and-canonical-qualification.json).

An explicit valid type now repairs a legacy scenario through the existing
Draft Spec PATCH. Omitting the type still fails validation. When the caller
provides no public snapshot, the Core writer compares the stored collection
under the existing Spec fence. An intervening edit at the same version
returns `scenario_snapshot_conflict`. The published snapshot format and
the installed REST and MCP contracts matched the preceding wheel exactly.
All five previously failing scenario cases passed in the 78-case Core
suite. The seven focused Lite cases also passed in source and from the
installed wheel. Installed F16 passed with all eight budgets at zero.
The installed smoke passed startup, restart and full backup restoration.
[Legacy scenario repair evidence](inventory/r5-legacy-scenario-fence-verification.json).

Separate marked runs passed the three Code Traceability cases, PostgreSQL
repeatable-read isolation on a local disposable server, the complete native
Knowledge Graph pipeline and the Grafx release stress test. The stress run
completed 1,000 iterations across the five required failure modes and kept
all four release counters at zero. The paired Core comparison reproduced
14 failures on the tag and in Lite. Four additional Lite failures came from
the relocated quality resource paths. The Core retest passed all 19 cases
after resolving those paths and composing the required reservation port and
actor attribution in the Evidence V2 fixtures. At that comparison, five
inherited decision identity cases returned `KeyError` for missing native IDs.
[Core and marked-test evidence](inventory/r5-core-and-opt-in-qualification.json).

Both retained native manifest verifiers passed on the pinned Core and
detected stale digests in the previous Lite wheel. The regenerated
manifests preserve all 22 resource entries and 13 tool entries, including
their references and tool schemas. Only the digests changed. Both verifiers
now run against the installed wheel in CI and release qualification.
The focused Core suite passed 48 cases in source and 48 in the installed
wheel, including the existing Amendment coverage confirmation through REST.
[Native manifest and regression evidence](inventory/r5-native-manifest-regeneration.json).

An earlier installed release F16 check rejected two wheels. Spec receipt
replay retained the same 16 historical read permissions through a public
contract. Three Spec authoring cases passed in source and three passed in
the installed wheel. The audit recorded nine import ownership violations,
adapter provenance findings, nonzero transitional budgets and stale README
matrices.
[Installed F16 evidence](inventory/r5-installed-f16-boundary.json).

The subsequent installed release F16 check passed. Core and Lite share
native entity projections and context reads through public Core modules.
F16 classified 9,856 ownership rows, reported zero findings, and verified
the eight transitional budgets at zero. Exact comparisons of the installed
contracts matched the 290 native catalog entries, the public Lite catalog
of 19 tools and eight resources, and 463 REST OpenAPI operations. The
focused suite passed in source and from the installed wheel with 172 Core
and 26 Lite cases per environment. The wheel smoke test passed startup,
restart and full restore in disposable storage.
[Public transport and installed F16 evidence](inventory/r5-f16-public-transport-qualification.json).

The deterministic worker now applies the shared native ID validator while it
indexes decisions for supersedence. All 11 malformed inputs in the installed
comparison returned `spec_child_identity_required`. Four valid projections
had identical complete output, including reordered decisions, a missing
predecessor and a withdrawn link. Focused runs passed 163 Core and 12
Community tests. The original Refinement research-decision list returned the
same three stored entries in one REST offset page and two native MCP keyset
pages. The ledger and status filters matched. Thirty ledger and route tests
passed, and the installed registry verified this REST destination in the
crosswalk. The aggregate A44 and A92 checks remain open.
[Decision identity and ledger verification](inventory/r5-native-decision-identity-verification.json).

The updated wheel passed the external startup, restart and full-restore
probe. Each launch served the packaged UI, kept both Board graphs ready,
and exposed 19 MCP tools and eight resources. The local operator's topic
persisted, and the scratch unmarked store kept its database and file list.
The wheel with the bounded graph observation fix passed the same probe
from a fresh install, through restart and after full restore. An archive
comparison found all 80 bundled frontend files byte-identical to those
from the wheel built for the 3,111-test frontend run.
The two additional marked fixture tests passed path isolation and validation
of the selected Grafx wheel hash before installation.
[Current wheel smoke](inventory/r5-current-installed-wheel-smoke.json) ·
[Marked-test evidence](inventory/r5-core-and-opt-in-qualification.json).

The complete frontend run collected 3,105 tests across 307 files. It passed
3,100 and five reached the five-second test timeout at four workers. The
serial run passed all 210 tests in the four affected files with the same
five-second timeout, including the five previous timeouts. A second complete
run passed all 3,105 tests across 307 files with two workers and a
15-second command-line test timeout. The current wheel source passed all
3,111 tests across 307 files with the same two-worker configuration.
[Current frontend suite evidence](inventory/r5-current-frontend-suite.json).

A69 passed on the installed wheel. A board-assigned agent used the native REST
operations to register a workspace fingerprint and code evidence. The stored
fields, currentness and source-role counts matched the same synthetic Git
fixture authored through the tagged MCP tools. Both Chromium runs opened the
Code Evidence and receipt panels. The focused backend suite passed 51 cases.
[Installed Code Evidence verification](inventory/r5-code-evidence-verification.json).

A70–A74 passed against the code intelligence surfaces inventoried in the tags.
The 32 original metrics and projection cases passed on both Core packages.
The paired runtimes retained the original file reference, brownfield Spec
structure and scoped Task projection across restart. The evidence link
still resolved to the Spec decision and its payload digest. The Refinement
ledger kept both immutable revisions and the derived Spec kept its frozen
decision source. Chromium verified Code Evidence references in the tree
and the decision screens. The architecture classification review suite
passed 20 cases on each checkout.
[Brownfield verification](inventory/r5-brownfield-decision-verification.json).

The current wheel passed the three relocated Core fixture files again
outside the checkout, covering 32 metric and source-context cases. Eight
additional installed tests passed for the Refinement-to-Spec-and-Card
source context, Project Structure persistence and research decision history.
[Current installed code intelligence results](inventory/r5-current-installed-code-intelligence.json).

A76–A80 passed. A rejected mixed report left the guide unchanged, an
identical request replayed its committed result, and a changed payload
under the same ID failed. The restarted wheel returned the same separate
counts, item states and revisions. The scoped validation denominator
counted the shared scenario once. Completion remained blocked on the
empty blocking Spec, and the native transition tests checked orphan and
unrun-scenario reasons. A material scenario change was projected as stale
in the transaction-bound test and its REST read. The installed wheel
also rejected an old cursor after the Spec scope grew.

A51–A53 and A56 passed. Adding a criterion through REST kept the Spec in
progress and advanced its revision. Implementation went from 1 of 2 to
1 of 3 and the completed criterion stayed done. Validation stayed at 1
of 2, with the shared Task and Test scenario counted once. REST and MCP
agreed, and the REST snapshot matched after restart. A rejected mixed
MCP report left the guide intact. A successful report returned the same
guide as a separate read and replayed the same receipt. Nine pytest cases
passed, including rollback when the resulting guide fails validation.
The separate native readiness route reported a retryable projection delay
after amendment and returned `delivery-readiness/v1` on the next read.
[Scope amendment and atomic report evidence](inventory/r5-scope-amendment-verification.json).

A75 passed on the installed wheel. Chromium checked the separate counts and
revisions in the Board, Spec, Task, Test and Bug views. The Board matched the
MCP guide at 2 of 4 completed criteria and 1 of 3 passed scenarios. The Bug
showed 1 of 1 completed criteria and a failed scenario that blocked
completion. The Board, Spec and Bug REST results and the Board MCP guide
matched after restart. The original Delivery readiness endpoint served its
existing contract. Focused suites passed 17 backend and 88 frontend tests.
[Installed verification](inventory/r5-board-scope-progress-verification.json).

A28–A32 passed on the tagged and Lite runtimes. The original Analytics
menu opened the populated overview. Changing the period from 30 to 7 days
reduced the Spec count from three to two. The board title search still
retrieved the older Spec. Spec, Bug and Ideation drilldowns and the
Refinement deep link loaded their native detail. The Spec detail, focused
Coverage view and filtered Delivery Intelligence view survived reload.

The coverage comparison checked obligation counts, unique IDs and the
unavailable denominator. With the added Lite criterion, canonical
coverage found an eligible Card relationship and the Spec detail still
showed that the criterion lacked a linked scenario. Native readiness
reported the missing Spec validations. The Lite rollup showed 2 of 4
implemented criteria and 1 of 3 passed scenarios, and opened the failing
Bug scenario with its blocking reason.

A54, A57 and A58 also passed. The recorded progress panel exposed the
Card without an active criterion. The focused completion test showed the
pending item under advisory policy, rejected Task and Test completion
with a stale scenario and allowed them after a passing result at the new
revision. The orphan criterion blocked Spec completion and the stored
Spec remained in progress.

Both runtimes executed 15 SELECTs in the readiness fact check and 18
statements in the batch check. The tagged tests expected 14 and 17 and
failed in six cases. The Lite tests now count the existing bounded
amendment attribution read and still require a fixed budget as Cards are
added. The focused run passed 89 backend tests and 160 frontend tests.
Two Chromium cases passed on each runtime.
[Paired Analytics verification](inventory/r5-analytics-preservation-verification.json).

A07, A55, A63 and A64 passed. Both shipped frontends created a Task, Test
and Bug in Kanban. Both saved an inline title edit, linked a dependency,
hid and restored the Test with the type filter and deleted a disposable
Task. Stories supported creation, search, inline editing, archive and
restore. The native Story delete route implements archive, including
removal from the active list. After restarting both processes, Chromium
and REST recovered the same Story fields, Card dependency, Test scenario
and Bug origin. Separate installed checks also verified Guidelines,
Knowledge, scope progress and gate policy across restart.

The installed Lite agent added, replayed and removed an explicit
`corrects` relation for the Bug created by Chromium. REST and MCP kept
the original Task in Done throughout, and the native origin reference
still resolved after unlink. Three Chromium cases passed per runtime,
along with 222 frontend and eight backend tests on Lite.
[Paired Kanban and Stories verification](inventory/r5-kanban-preservation-verification.json).

A45 passed against the installed wheel. Streamable MCP advertised 19
tools and eight guides. A board-assigned agent could read the board guide
and received an unknown-tool error for five old Analytics and Guideline
catalog operations. Native REST reads succeeded on that runtime, while
the paired browser evidence confirms the Analytics and Guideline catalog
workflows in the original UI. The five crosswalk entries link to the probe.
[Installed REST and MCP verification](inventory/r5-mcp-rest-boundary-verification.json).

The A05 audit passed for all three entries classified `REMOVE`. An assigned
agent received unknown-tool errors for the two receipt emitters on the
installed public MCP. Optional Code Investigation submission remained
reachable through REST. The retained execution receipt and revocation cases
verified readiness invalidation. Guideline tests verified the removal of
metric authoring and the preservation of legacy definitions and thresholds.
Two backend groups passed 33 tests each and the frontend group passed 92.
The contract generator changed the two receipt diffs and reproduced all 38
public tool schemas. [Removal evidence](inventory/r5-removal-release-verification.json).

The audit records the justification, observed effect and test references for
R01–R08 and the Guideline metrics removal. The live R07
pipeline uses the monorepo for CI and tagged releases. The production
Compose configuration resolves the Lite distribution and its own volume.
The isolated source archive built one wheel containing Core, Lite and
the verified frontend. Its build used the retained release entry point.
The wheel passed the smoke in a fresh environment with hash-verified
dependencies from the lockfile. The probe consumed the key handoff exactly
once, verified the UI and REST health and matched the 19 tools, 38 schemas
and eight resources. The two Core test modules affected by the Spec
permission helper rename passed all 28 cases.

The single-wheel job now checks the archive against the exact build tree,
validates the wheel `RECORD` and compares the installed package bytes and
origins before starting the CLI. The verified archive contained 1,464
runtime files. All 1,468 wheel members that the installer leaves intact
matched the isolated installation. The installed venv had only the Lite
distribution for the product. The focused gate and cold-start run passed
18 tests. This includes four archive rejection cases and a modified
installed file rejection. The native catalog test matched the 290 tools
and 54 resources measured independently on the pinned Core tag.
The combined gate then passed from the same isolated installation.
It verified three starts, including one from the restored full backup,
and compared the legacy SQLite fixture bytes after refusal.

Both workflow files passed `actionlint`. A later checkpoint exercised the
Docker image. The historical paired-runtime E2E still expects two
distributions and retains its original storage and Grafx assertions.
Those installed E2E scenarios still need verification in the single-wheel
layout. The final CI run remains open.

The F16 ownership audit scans the relocated Core and adapter packages. The
pinned tags produced 9,328 ownership rows and zero findings. At `a63ec7d3`,
R5 produced 9,613 rows and 97 findings.

The F14 distribution audit now passes on the R5 source and freshly built
wheel. All 26 direct dependencies agree across the ownership ledger,
project manifest, lock and wheel metadata. Both package trees match their
wheel import inventories. The pinned paired sources also passed the
historical F14 audit. The installed Lite test verified the wheel bytes and
import origins, ran `uv pip check`, used a disposable data directory and
read OpenAPI from the installed app. Fixtures reject both forms of the
Core-to-adapter import and Core imports of the adapter-owned Grafx
dependency, whether introduced in source or in the wheel.
The full F14 distribution suites passed 19 tests. The installed Core
probe imported its modules from the Lite wheel with adapter packages
blocked and edition runtime dependencies absent.

At `04d0d257`, F16 reported 26 blocking findings. Its F14 distribution
section passed. The Core matrix still flagged five declarations in the
combined manifest, and the README projection had two outstanding findings.

The Core conformance matrix now checks the Lite manifest, the Lite lock
entry and the supplied Lite wheel. It accepts the five edition-owned
declarations on all three package surfaces and still rejects those
imports in Core. The source import gate inspected 891 Core files, with
zero boundary violations and zero unclassified layers. Fixtures also
reject a foreign wheel, an adapter dependency imported inside Core,
and an unclassified file. All 40 selected Core regression cases passed,
including the legacy edition import probe and the preserved architecture
documents. Eight Lite packaging and conformance cases passed.

The Lite MCP host and handlers now resolve typed errors through existing
Core application and domain interfaces. The 12 targeted MCP cases
passed. F16 confirmed both the distribution and the Core matrix on the
fresh wheel. Source findings fell from 26 to 15 and adapter provenance
bridges from 34 to 26 at `88216342`. The singleton, AF35-S5 and rebuild
storage checks passed.

F16 now passes on the R5 source and from the installed wheel. It classifies
9,626 ownership rows with zero findings, zero adapter bridges, zero
transitional allowances and an exact README projection. The Lite handlers
use the existing reviewer and storage interfaces and share the Core's
board, Story and completion policy. Spec Card links still use the
native validation in the active write transaction. Knowledge keeps
canonical provenance and the native response budget. The wheel gate in
CI and release now runs the installed F16 command.

The first packaged smoke run hit its 90-second startup limit. The retry
passed in an empty temporary directory with a 240-second startup window,
which CI and release now use. The installed wheel reported 19 MCP tools
and 8 resources. The test verified persistent project and board identity
after restart and after restoring a complete 1,681-file backup to a
separate home. It also verified that an incompatible test database was
rejected and preserved byte for byte. The installed package provenance
matched 1,466 source members and 1,470 installed members.

Eleven focused Lite tests passed across projects, Stories, retirement,
Specs, completion, progress, Knowledge and Resources. The F16, AF21 and
F13 boundary checks passed. Before updating the inherited fixtures, the
native board and reviewer test pair returned the same 43 passes and
12 failures as `88216342`.

The board and reviewer suites passed all 56 cases after reconciliation.
They verify that legacy settings remain readable, approvals and
rejections retain the actor's attribution, and malformed executor
history produces no validation write. The handoff and attribution
suite passed nine cases, including a same-agent approval and rejection
through native MCP. The currentness and Decision review suite passed
20 cases, including policy changes between the initial read and the
validation write and review of a Decision by its author.

The default-template editor now sends the same authorship defaults as
the API. The preserved guides describe the advisory reviewer policy.
All 209 selected frontend tests passed and the compiled frontend
verified against the 80 packaged files. The first broad Community and
Core runs stopped at the inherited AF25 layout assertion and the
structured-requirement fixture, respectively. The four AF25 and all
15 structured-requirement cases passed after updating the stale layout
and local authorization fixtures. The reruns passed those checks before
stopping at the AF33 paired README fixture (336 Community tests passed)
and the AF03 singleton path fixture (179 Core tests passed). A92 and
the full suite remain open.

The AF03 failure exposed that the singleton checker still pointed to the
old namespace and could pass without scanning the relocated Core. The
corrected check scanned 893 Python files with zero singleton findings.
It now fails on empty and incomplete scans, preserves legacy finding keys,
and reports the scanned count in F16. Seventeen focused singleton and
bridge cases and five AF33 Core contract cases passed. F16 on the
installed wheel also examined 893 Core files and returned zero findings
and zero documentation divergences across its 9,626 ownership rows.

The wheel containing the rebuilt frontend passed the installed runtime smoke. It retained its
board and project across restart and restored a 1,681-file test backup to
a separate home. The incompatible test store was preserved byte for byte.

A48 passed. The subject's editor can submit a semantic Guidelines
assessment in both blocking and advisory modes. Native SQLite tests
demonstrate the stored assessor identity, exact subject edition, and
idempotent replay after acceptance at the configured minimum confidence.
Submissions below the minimum leave the assessment, metrics, findings,
and event counts unchanged. The revision fences, metric thresholds and
history tests passed. The focused runs recorded 63 Core tests, 36
storage and history tests, and 50 REST contract and attribution tests
passing.

The wheel rebuilt for this change passed byte provenance and the
installed F16 audit. F16 classified 9,626 ownership rows, scanned 893
Core files for the singleton gate, and returned zero findings and zero
documentation discrepancies.
The installed runtime also passed the restart and backup smoke test. It restored
the 1,681-file backup to a separate test home and preserved the unmarked store.

The four failures in the third Core run reproduced in the relocated
source fixtures and the storage occurrence checker. Forty-one tests
covering those suites and the storage ledger passed after correction.
The checker scanned 30 files and matched all 11 frozen occurrence keys
from the pinned Core on Python 3.11, 3.12, 3.13, and 3.14. Added and
modified filesystem calls still fail the occurrence checks.

A49 passed with native Spec Validation enabled. The public Lite MCP moved a
Draft Spec through Review and Validated to In Progress. A low-confidence attempt
stayed in Review, an identical replay returned the original conclusion, and
a stale validation head was rejected. The same integration verified that REST
and MCP blocked an early start. The 24 REST and native MCP lint cases passed
from Review and Approved. Three REST cases verified that a blocking Guideline
was frozen at entry into Review and required current passing evidence.
The native Spec modal exposed the validation form in both statuses. All
104 frontend validation tests passed and the rebuild synchronized 80
packaged files. The installed wheel for `b8d73243` passed byte provenance,
the F16 audit with 9,634 ownership rows and zero findings, and the
isolated boot, restart, backup and restore smoke tests. It exposed 19
MCP tools and eight MCP resources.

The broader runs before the checkout and preset corrections stopped
with six Core failures after 260 passes and four Community failures after
568 passes. The Core oracles now inspect the relocated package, and the
graph boundary scan rejects missing production sources. The Community
follow-up passed eight cases covering dependency ownership, the concurrent
architecture edit, scenario access and Spec validation history. The
architecture test exposed a preset regression. Built-in role documents now
retain the active Draft-to-evaluation grant when cleaning retired keys.
The focused Core suites passed 24 checkout, generation and query-scope cases
and 38 graph boundary and permission cases. The boundary scan inspected 806
production files and rejected an empty directory. All six built-in presets
resolved with the corrected registry. The full Core and Community reruns
are in progress.

Regenerating the MCP contracts reproduced all 40 published schema artifacts
as JSON, including 19 input schemas, 19 output schemas, the examples and
the baseline diffs for 290 tools. The architecture resource integration
passed Excalidraw and Mermaid authoring, and checked a Mermaid revision,
exact replay and historical source readback.

The follow-up repaired the CoreSettings, scheduler and AF41 auditors for
the relocated packages. AF41 now uses the single-distribution ownership
ledger for the Lite checkout. The paired Core manifest remains covered
by its original ownership rule. The scheduler oracle examined 893
production Python files from each of its default, source-root and
package-root entry points. The AF33 capstone and CoreSettings checks
passed together with the relocated paths. The focused governance run
passed 22 cases, including Card start and evaluation context decisions.
Five authoring checks verified Mermaid and Excalidraw in the schema and
continued to reject unapproved diagram formats.

The wheel for `243e3472` passed F16 with 9,635 ownership rows and no
findings. Its isolated smoke initially timed out at startup while the
broad suites were active. A new test home with a longer startup window
passed provenance, boot, restart and restore. The smoke restored 1,681
files and preserved the bytes of the incompatible test store.
The wheel for `4ce8865e` passed AF41 on the manifest, lock, source,
ownership ledger and installed wheel. It also passed F16 with 9,636
ownership rows and zero findings or documentation discrepancies. Its
isolated smoke verified source and installed bytes, restart, restoration
of 1,681 files and preservation of the unmarked test store.

The wheel for `ce398c2b` passed the same external install, provenance,
startup, restart and 1,681-file restore gates. It passed AF41 and F16 and
refused a second init under a live local lock before creating the ownership
marker or composing storage.
[Installed release verification](inventory/r5-removal-release-verification.json).

The `43e339e2` Linux `local-runtime` image built successfully and passed the
live SPA, REST and authenticated MCP smoke. The build copies the required MCP
contracts into the wheel stage, and the installed image contains 38 packaged
schema files. The cold run reached `healthy` in 197.8 seconds with the image's
240-second startup grace. The release poll allows 300 seconds. The one-time
credential check, liveness probe and crash/log checks passed. Node is absent
from the runtime path.
[Container verification](inventory/r5-docker-runtime-verification.json).

A66 passed on the `ce398c2b` installed wheel. Starting against a disposable copy
of the actual Community format 408 database returned `STORE_INCOMPATIBLE`
with exit code 2. The home still contained only `data/pulse.db` with the
original SHA-256. The explicit 408 → 409 → 410 → 411 upgrades wrote fresh
copies and verified the source bytes, predecessor definitions and every
predecessor table fingerprint at each step. The installed and restored
format 411 files preserve all 1,043 baseline objects exactly and contain
15 additive objects recorded by name and matrix authority.
[Installed SQLite preservation evidence](inventory/r5-installed-sqlite-preservation.json).

A39 passed all 40 SQLite, revision and lock tests. The run exercised write
reservations, rollback and release on cancellation, real SQLite contention,
typed retry responses and exactly-once recovery, HTTP write transaction
boundaries, optimistic board revisions and ownership of the selected local
data home. The data-home tests isolate their configured paths from the
runner so each test exercises the store it names.

The Card pagination follow-up passed 17 checks for active filters, explicit
archived readback and closed input validation. Two failures also reproduced
on the pinned Core with the same expected and observed behavior. The
amendment fixture now supplies a current criterion identity so it reaches
the regression-consumability guard. The worker fixture verifies that graph
durability finishes off the event loop before cancellation is propagated
and while the write lease remains held. Both modules passed all five cases.

The [installed OpenAPI inventory](inventory/r5-installed-openapi-inventory.json)
contains all 424 published baseline operations and two additive scope-progress
reads. The Guidelines export operation is identical after resolving its model
references, including its historical metric payload. The import uses separate
input components for the authorized restriction on authoring custom metrics.
The focused Core suite passed 42 tests for the relocated KG resources,
contextual code evidence guidance and MCP declarations, commit coordination
and consolidation. The native contextual tool family still has the 26 entries
declared in the pinned Core. Its native registry checks and the installed
Lite public MCP smoke cover their respective surfaces.
Six focused tests passed on the Grafx recovery contracts, including a real
checkpoint and cold reopen that preserve rows, a restorable snapshot and
external WAL recovery that leaves the active database untouched. The init
admission test also confirms that an existing live lock rejects another init
before storage composition or creation of a Lite marker.
The installed Grafx catalog comparison matched all 97 board tables, 11
Global Discovery tables and their embedding spaces against the baseline.
The restored home matched the two active board catalogs in the backed-up
home. The Global Discovery fixture from explicit `init` required a
checkpoint on its disposable copy before it could be opened read-only.
[Installed Grafx catalog evidence](inventory/r5-installed-grafx-preservation.json).
The 38 Board configuration and Decision review tests confirm the advisory
fallback and preserved attribution and snapshots. All 93 retired-command
tests passed against the Lite launcher, including the no-write cases. The
standalone version test and 12 native documentation contract tests passed.
The separate offline real-engine init test hit its 120-second subprocess
limit during concurrent suite runs and passed when rerun on its own.
All 30 focused Code Traceability transport parity tests passed. The suite
compares the real sealed Refinement snapshot in the REST and native MCP
projections and verifies writer admission on both mutation transports.
The three Community Code Traceability E2E tests passed, covering graph
rebuild and transport parity. The two Core graph pipeline and destructive
release stress tests passed with temporary stores.
The SK-M PostgreSQL test passed against a disposable PostgreSQL 17
container. It confirmed that `CommunityUnitOfWork.begin_consistent_read`
sets `REPEATABLE READ` before the first query. The test used a loopback
binding and a temporary in-memory volume.
[PostgreSQL isolation test](tests/test_skm_spec_dependency_postgresql.py).
The authored-Learning recovery case passed on its own after an earlier
concurrent run reported `pool_open_failed`. Both signed delivery closeout
cases still fail with `delivery_current_verified_test_and_implementation_required`.
The two failures reproduced with both original `v0.4.3` distributions
installed from the pinned repositories.

A full rerun of the five Learning modules with a shorter temporary root
passed 36 tests. The ten history setup errors cleared, and the same 16
Grafx pool failures reproduced. The authored-Learning debt recovery case
passed by itself and immediately after all 16 history tests. History alone
did not reproduce the combined-run failure.
[Learning isolation evidence](inventory/r5-learning-scope-history-reconciliation.json).

The Grafx connector traced a reader refusal to a WAL that was ahead of the
checkpoint. Lifecycle preparation used a separate reader open from the
foreground path and could leave the generation without a prepared reader.
Both paths now use the same fenced checkpoint recovery for that native
condition. Coverage still uses existing readers only. The lifecycle case
failed before the change and passed afterward with the 79 focused tests.
The five-module Learning rerun passed 36 cases and reproduced all 16 prior
failures. The fenced checkpoint change corrected the focused lifecycle test.
The combined run still reports pool admission failures.
[Grafx reader preparation evidence](inventory/r5-grafx-query-reader-preparation.json).

The instrumented prefix passed 36 cases and stopped at the first previously
failing case. Grafx reported errno 24 while opening read-only index files.
The paired teardown check observed one open participant in each dedicated
query pool after the previous cleanup, and zero in both pools after the fix.
The corrected fixture passed all 52 cases in the five Learning modules,
including the same 16 that failed in both prior runs. All 32 observed
teardowns released both query pool participants.
[Grafx query pool cleanup evidence](inventory/r5-grafx-query-pool-fixture-cleanup.json).

The installed MCP audit reconciled all 290 pinned tool names with the
retained native registry and all 19 published Lite tools with their 38
versioned schemas. The native schema delta consists of three field
descriptions in the Delivery report input. Fifty-nine legacy tools now have
explicit destinations across 71 installed REST operations. The 42
Story, Topic and derivation tests and 152 Quality Assessment and
policy-waiver tests passed. The follow-up passed 116 Spec, scenario and
regression tests and two comparisons of persisted Ideation and Refinement
snapshot fields. Regression preview evidence covers the candidate query
with IDs. The native MCP handler retains the explicit empty-list input.
Structured Spec operations, Analytics and mockup deletion have scoped
destinations for the operations listed in the crosswalk. On the installed
wheel and disposable SQLite, the Spec collection writer rejected a stale
snapshot and a Rejected Card handoff with HTTP 409. It removed the selected
scenario and both of its Card references in one successful write and
kept the other scenario's links. All 22 Agent REST and native profile
tests passed. The REST profile and Board member routes cover the local
operator. The legacy self-profile calls derive the agent from the MCP
credential. The 20 Card tests passed, including comparative readback
of stored Bug conclusions and Card-scoped activity details.

Assigned agents can now read the native Board activity feed through REST.
The SQLite comparison matched the MCP compact and sanitized detail
projections, action and Card filters, first-page offsets and signed cursors.
It covered tied timestamps, cursor reuse across transports and rejection when
the Board or filters change. All 52 retained pagination and summary cases and
the REST parity case passed in separate runs. The installed wheel read two
new Story activity rows and rejected requests with a missing key or Board
assignment. The added OpenAPI operation preserved 369 paths and 790 schemas.
[Board activity evidence](inventory/r5-board-activity-verification.json) and
[installed OpenAPI diff](inventory/r5-board-activity-openapi-diff.json).

The Discovery tool advertises the Board ID and the other required write
arguments at the top level. Its conditional schema preserves all six
create and edit payload variants for Story, Ideation and Refinement.
The guide explains where the Board and Topic IDs belong. The Specification,
Execution and Project Resources guides now match their versioned manifest
entries. Specification and Project Resources have byte limits that cover
their existing instructions. Ten focused tests passed. The installed wheel
matched all 38 published tool schemas, read all eight guides through MCP
and the Board-scoped `pulse_read` fallback, and verified authenticated Topic
lookup, draft Story creation and readback on a disposable store.
[Verification evidence](inventory/r5-discovery-envelope-verification.json).

The Discovery field comparison traces 59 legacy inputs across the six
Story, Ideation and Refinement authoring tools. Refinement creation now
returns the native resource propagation result. Seven focused tests passed.
They verified that a selected KB item was copied with identical content and
that repeating the same request returned the stored result. The built wheel
was verified against its external installation.
[Field mapping](contracts/schema_diff.md#story-ideation-and-refinement-authoring) ·
[Propagation evidence](inventory/r5-discovery-propagation-verification.json).

The Spec authoring comparison traces 26 legacy inputs. Creating a Spec from a
Refinement returns the native effective resource outcome. Six Lite tests and
nine retained Core tests passed. The integration verified directly sourced and
inherited Knowledge snapshots, resource not-applicable results and replay. A
Spec edit returned the same link diagnostic as REST. The restricted editor
received `not_authorized` without findings. The installed registry confirmed
all 290 native names and all 19 public input and output pairs.
[Field mapping](contracts/schema_diff.md#spec-authoring) ·
[Spec evidence](inventory/r5-spec-propagation-verification.json).

All three scenarios in the revised local Story benchmark completed the three
workflow tasks. Lite rendered a smaller initial prompt and used more tokens
across the workflow. It made 22 calls with 18 errors, including 17 attempts to
transition the Story that the benchmark blocked before dispatch.
[Local workflow comparison](EVALUATION.md#revised-story-rubric).

The 18 composed graph tests passed, including ranked canonical decisions
and Decision supersedence through REST on native Grafx. The 165 graph
dispatch, authorization, statement policy, native query and cognitive
action tests passed. The cognitive fixture now writes complete rows
through the existing ledger serializer. The 16 Bug evaluation tests
passed, including the same persisted technical-debt verdict on REST and
native MCP. The existing Knowledge mappings record their scope, including
the REST list projection of tracked readiness items, the human skip and
reopen operations and the read-only query. Every REST/UI-only row now has a route
candidate verified in the installed registry. A44 remains partial while
field-level mappings and equivalence evidence for partly mapped tools are in progress.
[Installed MCP crosswalk evidence](inventory/r5-installed-mcp-crosswalk.json) and
[scenario removal evidence](inventory/r5-scenario-rest-preservation.json).

All 19 Code Traceability transport input comparisons passed on the pinned
tags and in Lite. The check compared closed fields, path identifiers and
server ownership and verified delegation to the same Core use cases.
Seventeen retained REST destinations now carry that evidence in the
crosswalk. Both formal receipt operations still have their optional native
REST paths. The broader Lite selection passed 68 cases. The tagged
comparison passed 28 of 30. Its greenfield REST probe returned HTTP 503
and the investigation start fixture lacked the writer transaction method.
Both passed on Lite. Complete output equivalence for the wider catalog
remains open under A44.
[Code Traceability transport evidence](inventory/r5-code-traceability-transport-crosswalk.json).

The tagged and installed Lite checklist checks matched the live Board
binding, frozen Spec binding, execution and submission results, and the
full immutable receipt. Replays in both transport orders returned the same
IDs. The stale binding returned a typed conflict, and an accessible foreign
Board could not read the receipt. The installed OpenAPI confirms all five
routes. The complete focused Lite REST and persistence selection passed 54
cases.
[Checklist transport evidence](inventory/r5-checklist-transport-parity.json).

The five native amendment revision operations preserve the pinned REST path
parameters, request and response schemas, and closed write models. The
SQLite HTTP test passed from the checkout and the installed wheel. It
verified authenticated draft creation, additive artifact association, the
Path B resolution on list reads, scoped lookup and terminal status replay.
Terminal association returns a typed conflict. The focused native suite
passed 26 cases.
[Amendment revision transport evidence](inventory/r5-amendment-revision-transport-parity.json).

The retained research decision writer appended and superseded a Refinement
entry through REST in the checkout and the installed wheel. An exact retry
returned the original entry and revision, and a stale head returned HTTP 409.
Native MCP listed both stored entries in order. REST resolves the Board and
Refinement version from the Refinement path, as in the tagged contract.
The focused ledger and route regression passed 34 cases.
[Research decision writer evidence](inventory/r5-research-decision-rest-writer.json).

The Lite native resource profile now reads governed architecture and mockup
copies on Cards. SQLite checks verified Card scope, the exact copied Mermaid
payload, sanitized mockup preview hashes and rejection of direct writes. The
REST and MCP effective pages shared the same IDs, cursor and selected fields.
The scoped source run passed 11 cases, and five cases passed against the
installed wheel. The separate native selections passed 116 architecture and
29 mockup cases. The mockup fixture now registers its test Resource Gate
adapter when it seeds the test Board. The combined Core and Lite run then
passed all 40 cases, including the three that had failed because the fixture
depended on the order of test initialization. Twelve tool entries now point
to these checks.
[Architecture and mockup transport evidence](inventory/r5-architecture-resource-transport.json).

The Guideline transport check adopted a REST impact receipt through Lite
MCP and read the new pin from both surfaces. A catalog publication alone
left the original pin intact. The prior context cursor became stale when
the binding changed. Exact revision reads remained available after unlink
and retirement, and a foreign Board could not read the revision. The
three regression groups passed 272 cases. Twenty cases passed against the
installed wheel, including the mixed REST and Lite round trip. Fifteen
crosswalk entries carry this evidence.
[Guideline transport evidence](inventory/r5-guideline-transport-parity.json).

The Design System catalog read now uses the original scoped service through
`pulse_read`. The full result matched REST, summary withheld the payload,
and the same item was unavailable from an unrelated Board. A catalog edit
returned its new structured content at version 2. The Board still reported
pin 1 and marked that pin as older than the catalog version. The native
regression passed 44 cases. The ten Lite wire and project checks passed in
the checkout and against the installed wheel. The comparison covered nine tagged REST
operations and all 38 packaged tool schemas.
[Design System transport evidence](inventory/r5-design-system-transport-parity.json).

Topic merge now confines Story moves to the source Board. The regression covered
active and archived Stories, the source Topic's archival, Story–Ideation links,
and legacy references on other Boards. Agents can edit and delete their own
comments on active Cards through `pulse_message_post`, using the current discussion
revision. Tests exercised authorship, scope, stale revisions, replay and rollback.
The installed regression passed 16 cases, and ten Topic, comment and question
REST operations matched their tagged signatures and referenced schema components.
[Topic and discussion transport evidence](inventory/r5-topic-discussion-transport-parity.json).

The original REST deletes for Cards, Ideations, Refinements, Specs,
planning Knowledge and attachments exercised the stored records and native
cascades. The installed regression checked wrong parents and Boards,
remaining siblings, filesystem bytes, and reversible Lite retirement.
The legacy attachment list maps to the full Card read. The installed MCP
and REST responses agreed on its attachment records before and after deletion.
Nine REST signatures matched the tag.
[Native deletion and attachment evidence](inventory/r5-native-deletion-transport-parity.json).

The public Lite catalog can now read, submit and delete native decomposition
evaluations. The deleting credential must own the record. Tests covered native
REST history, current and previous editions, another Board, the default
full-context gate, stale revisions, rollback and exact replay. Submission
and deletion kept the Spec lifecycle state.
[Spec evaluation transport evidence](inventory/r5-spec-evaluation-transport-parity.json).

The Lite planning context reuses the original Ideation, Refinement and Spec
projections. Wire tests compared the defaults, summary, detail and full
profiles and explicit section filters with the native operations. A Spec
with an unavailable Checklist binding returned a typed readiness diagnostic
and its planning context. Context reads used one snapshot and made no commits.
[Planning context transport evidence](inventory/r5-planning-context-transport-parity.json).

Card contexts now use one snapshot for the original and Lite MCP entry
points. The runtime test committed a concurrent Spec edit between the Card
and Spec queries and observed the edit only in the subsequent context read.
It checked Task, Test and Bug profiles, Board scope, validation visibility
and the bounded gate manifest.
[Card context transport evidence](inventory/r5-card-context-transport-parity.json).

Allowed transition discovery uses the Core registry in Lite MCP for six
entity types. The transport fixture compares status-only and entity-scoped
previews with native MCP and validates the canonical REST response shape.
[Allowed transitions transport evidence](inventory/r5-allowed-transitions-transport-parity.json).

For five Spec collections, the Lite list carries the native requirement and
scenario projections in bounded pages. The transport fixture checks resolved
and unresolved references, inactive entries, scenario filters, whole-Spec
coverage, Board scope, and stale cursors.
[Spec collection transport evidence](inventory/r5-spec-collection-transport-parity.json).

Planning history uses the same row projection on Lite and native MCP.
The fixture covers ordered diffs, exact totals, attribution, permissions
and a concurrent history insert. The installed REST routes return the two
immutable planning snapshot types and their stored Q&A.
[Planning history and snapshot evidence](inventory/r5-planning-history-transport-parity.json).

Lite Card detail and status lists preserve the native compact projections.
The fixtures compare mixed Card subtypes, attachment and discussion data,
status and archive filters, both totals, pagination and Board scope.
[Card detail and list evidence](inventory/r5-card-read-transport-parity.json).

The Board entity list preserves native pages for Specs, Ideations,
Refinements, Stories and Topics. The transport fixture covers exact labels,
pending derivation, required parent scope, links, archive selection, both
totals and cursor identity.
[Board entity list evidence](inventory/r5-board-entity-list-transport-parity.json).

The Board overview runs scoped count queries for all four collections and
loads bounded rows for requested previews. The fixture compares native
scope rules, Design System fallback and version drift, pagination and
concurrent reads.
[Board overview evidence](inventory/r5-board-overview-transport-parity.json).

The MCP Board directory matches the native agent identity and membership
fields. The transport fixtures cover grant revocation, realm isolation,
credential-bound cursors and the read-only SQL page.
[Board directory evidence](inventory/r5-board-directory-transport-parity.json).

The Knowledge detail profile preserves the native body, content hash and
governance for Ideations, Refinements, Specs and Cards. The Card fixtures
compare effective references and snapshots, and verify that unselected
and dropped items are unavailable.
[Knowledge detail evidence](inventory/r5-knowledge-detail-transport-parity.json).

The native Knowledge list retains metadata and MIME filtering across
Ideations, Refinements, Specs and Cards. The Card assignment fixture
compares the four REST operations with legacy MCP, including stale revision
rejection, snapshot refresh and cross-transport replay.
[Knowledge list and assignment evidence](inventory/r5-knowledge-list-and-assignments-transport-parity.json).

Seven Delivery and Decision review operations have verified REST destinations.
The fixtures compare all Delivery evidence views, persisted generation and
cursor behavior, Decision review scope and revision, and idempotent replay
for native evidence, reviews and readiness requeue.
[Delivery and Decision review evidence](inventory/r5-delivery-and-decision-review-transport-parity.json).

The Lite Spec detail matches the native result, including derived Cards,
structured families, archive state and effective coverage policy. The
typed full read covers historical Specs with a null execution contract.
[Spec detail evidence](inventory/r5-spec-detail-transport-parity.json).

The lifecycle integration verifies five Lite MCP moves against persisted
REST state and compares authored Ideation scope scores with the legacy
tool. It covers explicit Card placement, a historical Spec blocked by
the native context gate, request replay after a subsequent REST move and
stale revision rejection. The six REST operations and their referenced
schemas match the pinned contracts except for three Card report field
descriptions that reflect the approved lifecycle change.
[Lifecycle transition evidence](inventory/r5-lifecycle-transition-transport-parity.json).

The optional Spec validation cycle in `pulse_next` preserves paged history,
readiness and the permission-filtered submission fence. The Lite workflow
uses that fence and the planning manifest to submit validation and start
execution. Task validation detail uses the public review projection.
The native REST submission and history routes preserve review attribution,
replay and the stored result.
[Validation transport evidence](inventory/r5-validation-transport-parity.json).

The two Requirement Lint REST writers accept the legacy optional rule
count and retain the derived default. SQLite integration verifies the
stored scale, the unchanged original receipt when the Spec advances
edition, cross-transport replay and stale-head rejection. The human
Ideation exception preserves its edition fence and audit reason. The
edition-mounted local publishing health route matches the redacted
legacy projection. All 73 focused installed tests passed.
[Quality and publish-health evidence](inventory/r5-quality-and-publish-health-transport-parity.json).

The scenario evidence endpoint accepts the legacy inline replay selector
through the native local GET executor. The installed suite verifies the
separate reservation transaction, unchanged scenario state during issuance,
duplicate-key rejection, authored report admission and authenticated status
publication. Bug allocation preview and selected repair share the native
scope fence, rollback and replay. All 73 focused installed tests passed.
[Scenario evidence and Bug repair](inventory/r5-scenario-and-bug-repair-transport-parity.json).

The Board guide can include the native blockers report on request. The
SQLite fixture matches all eight categories, linked references, counts
and selectors across REST, legacy MCP and Lite MCP. The same authorization
projection protects Task Validation details. The ordinary guide and the
installed REST contract retain their existing behavior. All nine focused
installed tests passed.
[Board blocker evidence](inventory/r5-board-blockers-transport-parity.json).

The Card-link mutation covers the parent Spec and all eight Spec child
targets from legacy MCP. The SQLite tests verify persisted backlinks,
saturation, the current validation on locked Specs, permission and
revision fences, exact retries and the four corresponding REST writers.
[Card-link evidence](inventory/r5-task-link-transport-parity.json).

The consolidated SDLC report and all four specialist queries are exposed
through one `pulse_read` projection. Tests compare compact and full artifact
reports against legacy MCP and compare Bug clusters, Spec coverage, Decision
impact and lineage against legacy MCP and REST. The installed REST
contract matches the preceding wheel. All 290 crosswalk rows now have a
destination and a recorded checkpoint or pass. The schema-diff ledger
had 155 field-level mappings or bindings pending at this checkpoint.
[Traceability report evidence](inventory/r5-traceability-report-transport-parity.json).

The authoring and retirement comparison records field mappings and
transport evidence for 13 legacy commands. The restored scope includes
archived descendants of an active planning root. The public Lite registry
continues to serve 19 tools and eight resources. This checkpoint left
142 field-level mappings or bindings pending.
[Authoring and retirement evidence](inventory/r5-authoring-retirement-transport-parity.json).

The Spec child authoring comparison covers eight legacy commands. The
Lite outputs retain native coverage, structured change and scenario
evidence diagnostics and include superseded Decisions in the total.
The installed wheel retains the structured API Contract REST operations
and serves the same public tool and resource count. This checkpoint left
134 field-level mappings or bindings pending.
[Spec child transport evidence](inventory/r5-spec-child-authoring-transport-parity.json).

The conversation comparison covers 14 legacy operations. It verifies
Card comments and polls, planning Q&A and its native answer-state
filters, and direct poll response lookup by comment ID. A saved poll
response carries the revision returned by the subsequent discussion read.
The installed REST contract matches the preceding wheel. This checkpoint
left 120 field-level mappings or bindings pending.
[Conversation transport evidence](inventory/r5-conversation-transport-parity.json).

The previous installed wheel returned a stored question after the original
caller lost thread read access. The corrected handler checks current parent
and thread visibility before returning a receipt. A caller with read access
can recover their earlier response, and a fresh edit still requires write
access. Two edits sharing one expected thread revision produced one saved
edit and one retryable `thread_revision_changed` conflict. Only the saved
edit created a receipt. The candidate returned the original response from
a copy of the previous wheel's disposable store and left its receipt rows
intact. The installed package comparison verified the same published
schema bytes. Six source tests and nine tests on the wheel installed
outside the checkout passed.
[Conversation replay evidence](inventory/r5-message-replay-authority.json).

The wheel at `6ab0d569` passed 35 MCP and completion cases outside the checkout.
Three independent processes imported the installed package and exercised
the native storage fixtures. The retained adapter import-boundary check
also passed on the current source. A46 and A47 remain partial across all
entry points.
[Current installed MCP suite](inventory/r5-current-installed-mcp-suite.json).

On the installed wheel, concurrent identical Knowledge proposals replayed
one receipt. Concurrent proposals with different bodies and the same request
ID committed one proposal and one receipt for the winning body. The competing
call returned a non-retryable `request_id_reused` conflict. A stale source
revision returned a retryable `knowledge_source_changed` conflict, and an
invalid final projection rolled back the proposal and its receipt. The eight
focused cases passed. The installed MCP registration returned 19 tools and
eight resources.
[Knowledge proposal concurrency and receipt evidence](inventory/r5-knowledge-proposal-receipt-verification.json).

The previous wheel returned saved evaluation, validation and archive
results after the test credential lost the corresponding read permission.
The current transition and retirement handlers check that access before
returning the original receipt. In the evaluation and Story archive races,
only the winner committed a result and a receipt. Five source cases and
ten installed cases passed. An evaluation and an archive receipt from the
previous wheel replayed exactly in separate disposable database copies.
[Lifecycle receipt and concurrency evidence](inventory/r5-lifecycle-receipt-authority.json).

The Card and Spec writers verify current access before returning a saved
response, including access to protected diagnostics and recorded sources.
The previous wheel returned both responses after the same author lost entity
read access. In the current wheel, both same-revision races committed one
of two different edits. The losing requests returned typed revision
conflicts and left no receipt. The installed wheel also recovered both
prior responses exactly from disposable SQLite backups.
[Authoring receipt and concurrency evidence](inventory/r5-authoring-receipt-authority.json).

The architecture and mockup comparison covers 16 legacy operations. Lite
retains empty architecture and screen placeholders, direct mockup filters
and HTML selection, and native Design System outcomes and rejection details.
The fixture compares native architecture and screen reads, source writes
and governed Card copies. This checkpoint left 104 field-level mappings
or bindings pending.
[Architecture and mockup field evidence](inventory/r5-architecture-mockup-field-parity.json).

The Guideline comparison covers 26 legacy operations across the catalogue,
immutable revisions, impact and adoption, default templates, and semantic
assessments and waivers. Guideline retirement can derive its ID from the
Board and idempotency key. The waiver REST request requires `expires_at`
and accepts explicit `null`, matching Community 0.4.3. Legacy MCP callers
can omit expiry and replay the same waiver. Both the source and the offline
wheel passed 47 focused tests. A44 remains partial with 78 field-level
mappings or bindings pending.
[Guideline field evidence](inventory/r5-guideline-field-parity.json).
[Waiver contract recheck](inventory/r5-waiver-rest-contract-verification.json).

The Card authoring comparison covers creation, editing and both dependency
writes. The wheel preserves the native Knowledge selection result on creation
and replayed a receipt from a copy of the preceding wheel's fixture while
preserving the source fixture bytes. The 28 installed regression cases cover
saved Card fields through REST, Spec backlinks, prerequisite direction,
rollback and removal in disposable SQLite workspaces. A44 remains partial
with 74 field-level mappings or bindings pending.
[Card authoring evidence](inventory/r5-card-authoring-field-parity.json).

The execution and quality comparison maps seven more legacy calls. It
verifies Spec validation scores, pinpoints and replay, stored Card
conclusions, and fenced scenario removal with its Card cascade. The native
quality cursor is available on the six existing subject list routes. The
regression preview distinguishes discovery from an explicit empty selection.
The 56 source cases and 66 installed cases passed. A44 remains partial with
67 field-level mappings or bindings pending.
[Execution and quality field evidence](inventory/r5-execution-and-quality-field-parity.json).

The previous wheel rejected native Spec Validation receipt recovery after
promotion to Validated. It also described reuse of the native key with
different contents as retryable. The corrected wheel accepts the original
native submission with a new outer request ID and the current transition
revision. It preserves the native assessment history and replays the
stored Lite response after execution starts. A new assessment from
Validated remains blocked. A changed submission with the old validation
key returns a non-retryable conflict, and an outdated validation fence
returns a retryable conflict.

The installed wheel passed 51 focused cases, including representative
operations for all 15 public writers and the existing REST validation
flows. The external smoke verified 19 public tools and eight resources
through startup, restart and full restore. The installed catalog and
464 REST application registrations matched the preceding wheel.
A46 and A47 remain partial. A92 remains pending.
[Spec Validation replay evidence](inventory/r5-native-spec-validation-replay.json).

The installed Lite tools `pulse_next` and `pulse_transition` now return
the same non-retryable `spec_planning_manifest_unavailable` conflict
when SQLite lacks the revision record for the Spec or its Board. Both
cases preserved the three existing assessments, their Current pointer
and the Spec state without creating a receipt. The native REST read and
submission kept their HTTP 503 responses and the native MCP operations
kept their structured unavailable response. All 64 focused tests passed.
The external wheel smoke passed startup, restart and full restore, with
19 public tools and eight resources. The installed contract comparison
matched the preceding wheel's MCP schemas and 464 REST registrations.
A46 and A47 remain partial. A92 remains pending.
[Spec planning revision evidence](inventory/r5-spec-planning-authority-unavailable.json).

The Code Traceability field audit covers 17 Board-scoped REST operations
for investigations, evidence, implementation targets, overlaps and waivers.
It checks every published input against both the pinned and installed REST
declarations. The REST evidence filter is `status`. Evidence writes use a
nested selector and implementation targets use fields on the request body.
All 171 input fields were verified and 73 focused installed tests passed.
A44 remains partial with 50 field-level mappings or bindings pending.
[Code Traceability field evidence](inventory/r5-code-traceability-field-parity.json).

The planning comparison maps ten legacy operations across amendments,
research decisions and Spec derivation. The research ledger supports native
cursor pages and an explicit Refinement version fence. Derivation restores
the native mockup and architecture selectors for both parents. The tests
check persisted selections, typed rejection, exact replay, stale versions
and amendment scope. All 65 input fields were verified and 65 focused tests
passed in the installed wheel. A44 remains partial with 40 field-level
mappings or bindings pending.
[Planning and derivation evidence](inventory/r5-planning-derivation-field-parity.json).

Six more legacy operations now have field-level REST mappings for agent
self-profile, mentions and activity. An active local agent can read and
change its own global profile using its bearer key. Tests verify the native
profile fields, null and empty values, simultaneous changes to separate
fields, isolation between agents and rejection of inactive or invalid keys.
The Board regressions compare native mention responses, seen replay, cursor
ordering and sanitized activity detail. The installed OpenAPI comparison
adds the two self-profile methods. A44 remains partial with 34 operations
awaiting field-level mapping or binding.
[Agent profile, mentions and activity evidence](inventory/r5-agent-activity-field-parity.json).

Eight more legacy operations have field-level mappings for Board Analytics,
Topics, Story conversion, Q&A copy, snapshots and membership. The assigned
agent's Analytics read returns all eleven native projections with the native
UTC date windows. Tests cover isolation between Boards, archive and restore
with a linked Story, and conversion to new and existing Ideations. Same-agent
Q&A tests check persisted selections, both attribution fields and invalid
option rejection under M03/R02. The installed wheel passed 182 cases, including
the public MCP host and its eight guide resources. A44 remains partial with
26 operations awaiting field-level mapping or binding.
[Collaboration and Analytics evidence](inventory/r5-collaboration-analytics-field-parity.json).

Three additional mappings cover structured Spec edits, per-ID removal and
ambiguity assessments. The Project structure test replays a native batch
through REST and a REST reorder through native MCP with the same receipts.
The Board-scoped removal test covers concurrent changes to separate Business
Rules, hard API Contract removal, retained Decision revocation and the Draft
content gate. Ambiguity assessment tests verify that repeated submissions
reuse the original receipt and materialize each question once. All 346
focused tests passed on the installed wheel, including the public MCP host.
A44 remains partial with 23 operations awaiting field-level mapping or binding.
[Structured Spec and assessment evidence](inventory/r5-structured-spec-assessment-field-parity.json).

The default board configuration history carries the native MCP page contract
through `GET /api/v1/default-board-config/versions` when a caller supplies
`offset` or `limit`. Five page requests returned identical native MCP and REST
payloads over 27 versions. The installed wheel kept the original response for
the frontend's unpaged request and returned the same versions and active ID
after an application restart. The OpenAPI comparison covers the added query
parameters and the existing response contract.
[Version history evidence](inventory/r5-default-board-version-pages.json).

Five more default-board configuration operations now have field-level REST
mappings. The paired tests compared the active template, the applied board
diff and typed missing-resource responses. They created templates with the
same settings, immutable Guideline revision and Design System version, then
verified single-active behavior and retained history through activation and
deactivation. Nine Core tests passed on each revision. The related R5 suite
passed 48 tests. The installed OpenAPI matched the pinned operations and
their referenced schemas.
[Default-board administration evidence](inventory/r5-default-board-administration-verification.json).

The Resource Gate summary, N/A mark and N/A clear have field-level REST
mappings. The paired test verified the missing-justification response,
effective marker, warning, exact cleared count, and updated summary. It
read both persisted marks to confirm actor, provenance, justification and
clear reason. Seven Core tests passed on each revision, including the board
share write denial. The installed OpenAPI matched all three pinned operations
and their referenced schemas.
[Resource Gate evidence](inventory/r5-resource-gate-rest-verification.json).

The Spec-to-Card Architecture copy supports the legacy array response and
explicit summary or full projections. Both the pinned and R5 suites passed
41 tests. The paired test compared native copy metadata, full bodies and
validation before mutation. The installed wheel copied a Mermaid design by
its canonical root token and reopened its saved source and provenance after
restart. OpenAPI retained all 370 paths and 792 existing component schemas.
The copy operation was the sole changed path and added four schemas.
[Architecture copy evidence](inventory/r5-architecture-copy-rest-verification.json).

The Board-scoped agent mention routes preserve personal comment and Q&A
mentions, seen history and the unread summary. The SQLite test compared
the native MCP responses and confirmed literal name matching, including
`%` and `_`, Board isolation, and one seen record under concurrent replay.
The 19 Community tests and 35 retained Core activity and agent tests
passed. The installed listener refused a missing key and an unassigned
Board, and persisted the seen state for the granted agent. The three
added OpenAPI operations retained all 357 existing paths and 754
component schemas.
[Agent mention evidence](inventory/r5-agent-mentions-verification.json) and
[installed OpenAPI diff](inventory/r5-agent-mentions-openapi-diff.json).

The seven Board-scoped consolidation operations expose the native workflow for
opening a session, staging nodes and edges, finding similar nodes, proposing
reconciliation, committing and aborting. They fill five gaps in the legacy MCP
crosswalk and add explicit native REST destinations for two tools with existing
Lite mappings. REST and MCP share the graph writer lock through relational
commit or compensation. Board assignment and ownership scope the session, and
the native Code Traceability policy applies to similarity, reconciliation and
commit. The REST test verified a canonical decision and the requested
`depends_on` edge directly in disposable Grafx, detected an unchanged replay and
aborted a separate session. All 11 consolidation tests and 137 writer admission,
durability and rollback checks passed. The installed listener verified
authorization, session opening, candidate staging and abort on a separate
SQLite store. The seven added OpenAPI
operations preserved all 360 existing paths and 758 component schemas. All 12
Learning materialization writer tests passed in a focused rerun. The full Core
and Community suite runs and the A92 audit remain in progress.
[Consolidation evidence](inventory/r5-consolidation-rest-verification.json) and
[installed OpenAPI diff](inventory/r5-consolidation-openapi-diff.json).

The installed follow-up verified all 19 legacy input bindings across the seven
consolidation session routes, along with the six additional Board path bindings.
The real graph and relational test compared native MCP results, persisted the
commit summary and actor with the canonical graph update, applied an explicit
candidate override, and checked abort and unchanged replay. HTTP 422 continues
to report the rejected field and message and omits the submitted value.
Candidate similarity and reconciliation are classified as REST/UI-only in the
crosswalk. All 165 installed Core tests and seven public MCP host and knowledge
tests passed. The installed OpenAPI document and all 38 public tool schemas
match the preceding package. Sixteen A44 mappings still require field-level
verification.
[Consolidation field parity](inventory/r5-consolidation-field-parity.json).

The reflective query and cognitive pending-item update share their native Core
workflows with MCP. The reflective case used the disposable Grafx graph to
compare REST and MCP across a rejected query, corrective retrieval and an
accepted canonical Decision. The Board deadline clamped the request, and an
oversized query stopped before embedding. The update case compared the native
validation error, protected a human-only hold and verified the persisted outcome,
evidence, actor and counts for the one changed item. The 125 native checks and
19 targeted deadline, response-budget and query-policy checks passed in separate
runs. The five-second Grafx adapter fixture timed out on the preceding wheel
and on this candidate. The fixture now allows 25 seconds for the real graph
loop and asserts the applied deadline. All 10 adapter and REST tests passed
with that fixture. The installed wheel exercised both operations on isolated
stores. A one-iteration query stopped at its iteration limit. A cognitive skip
was read back from the ledger with the authenticated agent's attribution. The two
added operations preserved all 367 paths and 778 schemas from the preceding wheel.
[Agent graph workflow evidence](inventory/r5-agent-graph-workflows-verification.json) and
[installed OpenAPI diff](inventory/r5-agent-graph-workflows-openapi-diff.json).

The installed follow-up verified 37 input bindings across five cognitive
operations. Bug evaluation now checks an explicitly supplied Board against
the persisted Bug and accepts null evidence through the native verdict path.
The prior wheel returned HTTP 200 for a mismatched Board. The new wheel
returns the same HTTP 404 error code as for a missing Bug. The tests exercised
generation-scoped skip and reopen, technical debt protection, reflective
retrieval and pending-item outcome persistence. All 100 Core tests, 36
Community tests and seven public MCP tests passed. Three A44 mappings
remained at this checkpoint.
[Cognitive workflow field parity](inventory/r5-kg-cognitive-field-parity.json).

The next installed build verified the remaining 18 input bindings for native
Cypher, global digest search and language search. The three assigned-agent REST
routes preserve the Board policy, native response fields and query limits. The
language query returned the same working-layer node for the source-update
window. Global results matched the assigned Board scope. Cypher kept read-only
execution, embedding sanitization and result hit accounting. Every preexisting
OpenAPI path and component matched the preceding wheel. All 175 targeted
tests passed against the installed package.
[Native query field parity](inventory/r5-kg-native-query-field-parity.json).

JSON-LD export is available to an active agent on an assigned Board. REST and
native MCP produced byte-identical pages on the same disposable Grafx graph.
The tests verified cursor boundaries, edge placement, provenance, and a typed
error for an unreadable graph. The six Core export tests passed on both versions,
and the four R5 REST workflow tests passed. The installed wheel refused missing
credentials and an unassigned agent, then returned the same export bytes
after an application restart. Its OpenAPI added one path and one component
schema while preserving the 370 paths and 796 schemas from the preceding wheel.
[JSON-LD export evidence](inventory/r5-kg-jsonld-export-verification.json).

Related graph context is available to an active agent on an assigned Board.
REST and native MCP returned the same bounded neighborhood and provenance.
The pinned Core cache reused results when the row limit fell or the confidence
threshold rose. R5 honors both filters on a warm cache, with or without other
graph filters. Eight focused Core tests passed on each version, and five REST
workflow tests passed on R5. The installed wheel verified access controls,
filtering, a lower row limit on a warm cache, and the same result after restart.
OpenAPI preserved all 371 existing paths and 797 existing schemas.
[Related context evidence](inventory/r5-kg-related-context-verification.json).

Direct cognitive readiness evaluation is available to an active agent on an
assigned Board. The six REST workflow tests passed. The parity test compared
registered and unregistered references against native MCP, checked explicit
and latest generations, and verified the ledger after the reads. The installed
wheel verified access controls, the canonical Spec reference, and the advisory
Task verdict. Its OpenAPI added one path and one schema while preserving the
372 paths and 799 schemas from the preceding wheel.
[Cognitive readiness evidence](inventory/r5-kg-cognitive-readiness-evaluation.json).

The retained contradiction route now accepts the native row-limit parameter.
The cache uses the effective limit, and the existing REST envelope continues
to serve the UI. Public schema introspection matched native MCP in global and
Board scopes. The combined test group passed 121 cases and found one stale path
in the documentation test fixture. The corrected Core contract suite passed
all seven cases. The installed wheel verified both routes and the response for
the retired internal schema option. Its OpenAPI kept all 373 paths and
800 component schemas and added one optional parameter to the contradiction
operation.
[Contradictions and schema evidence](inventory/r5-kg-contradictions-schema-preservation.json).

The retained Bug routes matched native MCP for source preview, authorized
capture, exact replay and durable history. All 48 capture tests passed against
disposable SQLite and signed scenario evidence. The readiness list retained
the native filters, pagination, alias resolution and enforcement summary.
The focused readiness group passed 14 cases after the empty-generation
binding was aligned with native MCP. An unreadable diagnostic source now
returns the existing typed HTTP 503 response. The installed package checked
route handling on a fresh local home and had identical OpenAPI.
[Learning capture and readiness list evidence](inventory/r5-kg-learning-capture-readiness-list.json).

The native Knowledge Graph health profiles have a REST destination. The
parity test used the same Board observation for both transports and exercised
diagnostic fields, a persisted dead letter, Code Traceability masking, and
the existing readiness response. The 81-case health group passed 80 cases.
Its remaining metadata test also failed on the earlier R5 checkout. The
installed wheel preserved the dashboard response and added one OpenAPI path
while preserving all 373 earlier paths and 800 schemas.
[Health profiles evidence](inventory/r5-kg-health-profiles.json).

The worker deadline now caps the remaining budget at the original 350 ms
after floating-point rounding. The previous worker assertion reproduced on
both source revisions. The patched diagnostic run returned three matching
route observations. All 108 combined Health, import-boundary and documentation
tests passed. The rebuilt wheel matched the preceding OpenAPI and retained
all 83 registered REST mappings.

An assigned agent can read the native cognitive pending page through REST.
The native and REST handlers share generation selection, typed errors and safe
item projection. The dashboard retains generation-wide counts. The qualified
list, update and workflow group passed 106 tests, and the import and contract
boundary group passed 32 tests. The installed wheel verified authorization,
empty pages and typed validation. Its OpenAPI added one route and one schema
while preserving the 374 earlier paths and 800 schemas.
[Cognitive pending page evidence](inventory/r5-kg-cognitive-pending-list.json).

The existing Spec dependency routes now return the same ledger snapshots as
native MCP for additions, removals and paginated history. The six optional
fields appear when the ledger contains them. The tests verified exact
replays, stale-version conflicts, incoming read-only capabilities and
readiness counts. The focused group passed 120 tests, and five additional
legacy-shape and import-boundary checks passed. The installed wheel created,
listed and removed dependencies on a disposable Board. Its OpenAPI changed
only the optional fields in two schemas across 375 paths and 801 schemas.
[Spec dependency evidence](inventory/r5-spec-dependency-rest.json).

The installed Spec-start replay authored three dependent Specs across two
disposable Boards. REST and MCP agreed on the unfinished prerequisite.
Both mutation paths refused the start and preserved the Spec version and
edition. The same blocked decisions survived the first server restart.

In the previous wheel, removing a dependency advanced the Spec to version
7 and left its semantic policy head at version 6. The transition preview
returned HTTP 409. The corrected writer records the new semantic revision
with the existing editor attribution in the dependency transaction.

The replay removed the two prerequisites on the edited Board through REST.
After the second restart, one Spec started through REST and one through
`pulse_transition`. The control Board's Spec stayed in Review. A read-only
SQLite check confirmed the two started editions, both removal receipts and
one successful MCP transition receipt. All 129 focused tests passed.
A16 remains partial across the other gates.
[Installed Spec-start dependency replay](inventory/r5-installed-spec-dependency-gate-verification.json).

The installed wheel returned HTTP 409 with `test_scenario_identity_conflict`
when a Spec creation repeated an ID in the submitted list, another Spec in
the same Board already owned the ID, or a bulk update attempted to claim that
ID. `pulse_spec_save` returned a non-retryable `CONFLICT` with the same
reason in all three cases. Creation accepted the same ID on another Board.

A corrected MCP submission reused the rejected request ID, and an exact retry
replayed its response. After restart, a read-only SQLite check found two
Specs on the first Board, one on the second and one committed MCP receipt.
All 41 focused tests passed across separate Core and Lite runs. Two Core
status tests lost their configured authentication provider in the mixed run
and passed in isolation on both wheels.
[Installed scenario identity verification](inventory/r5-spec-scenario-identity-conflict-verification.json).

Board-assigned agents can read Card prerequisites, dependents and advance
readiness together through the native projection. The installed wheel
verified Board assignment, blocker titles, inaccessible subjects and the two
existing operator reads. OpenAPI added that route and its three referenced
schemas, bringing the totals to 376 paths and 804 schemas. The same 41 Card
cases passed after composing the REST principal and Resource Gate fixtures and
linking the report fixture to a requirement. This recovered the five previously
failing cases, including native delivery selection and its persisted manifest.
[Card dependency read evidence](inventory/r5-card-dependency-read-rest.json).

The latest installed registry check found all 290 retained native tool names,
19 public Lite tools, and registered REST destinations for 94 verified mappings.
The Ideation and Refinement detail checks matched common fields, ancestry and
QA and Spec references across native MCP, REST and public Lite MCP. They also
verified that a foreign Board lookup with an assigned agent reveals no record.
The individual preservation reports record the handler and persistence checks.
[Installed registry evidence](inventory/r5-installed-mcp-crosswalk.json).

Four retained Spec operations have field-level REST mappings for architecture
candidates, classification reads and writes, and requirement verification.
The tests verified digest-bound detail, state filters with global counts,
typed conflicts, replay without an extra write, and pagination of the paths
for a selected requirement. The focused suites passed 52 cases on the pinned
tags and 53 on R5. The four final paired read cases also passed. The installed
wheel registered all four routes.
[Architecture and requirement contract evidence](inventory/r5-architecture-contract-preservation.json).

The four Board-scoped Knowledge Graph reads preserve decision history,
recorded alternatives, constraint context and Bug-derived Learnings.
REST and native MCP returned identical payloads on the same disposable
Grafx graph, including the provenance of a recorded constraint association.
The native cache now distinguishes row limits, confidence and similarity.
The 98 adapter, authorization and dispatch tests and 35 Core query tests
passed. The installed wheel exercised the four routes on an active
disposable Board, including empty results and unknown Board and Constraint
IDs. Four OpenAPI operations were added. All 351 existing paths and 743
component schemas matched the prior wheel.
[Knowledge Graph query evidence](inventory/r5-knowledge-query-verification.json) and
[installed OpenAPI diff](inventory/r5-knowledge-query-openapi-diff.json).

The Board audit exposes the native takedown timeline by deletion event ID
or delivery key. Both selectors resolve against the requested Board and
return the original states and fail-closed parity assessment. The grounding
route accepts JSON arrays and returns the same deterministic entity verdict
as native MCP, including normalization and implicit entity extraction.
The 20 adapter and 111 Core tests passed. The installed wheel verified
the grounding response, HTTP 404 for an unknown timeline and HTTP 422
for a missing selector. Its OpenAPI added two operations and retained
all 355 existing paths and 751 component schemas.
[Knowledge Graph audit and grounding evidence](inventory/r5-knowledge-audit-grounding-verification.json) and
[installed OpenAPI diff](inventory/r5-knowledge-audit-grounding-openapi-diff.json).

The installed follow-up bound 29 input fields across eight Knowledge Graph
operations. The same Grafx root ID resolved to different histories for
`Decision` and `Learning`, each matching native MCP. Similarity preserved
canonical ranking with `top_k=51` and with an explicit empty topic. Leaving
the topic out still returns HTTP 400. The four knowledge reads, two takedown
selectors and grounding modes matched the native responses.
All 117 Community tests, 70 Core tests and seven public MCP tests passed.
The installed OpenAPI changes affect only similarity and supersedence.
Eight A44 mappings still require field-level verification.
[Knowledge Graph query field parity](inventory/r5-knowledge-query-field-parity.json).

The Board-scoped architecture schema route returns the same authoring
contract as native MCP, including Mermaid, Excalidraw and the semantic
registry. All 55 architecture tests passed, including equal JSON and 404
for missing and inaccessible Boards. The installed wheel returned the
exact schema through live REST and returned 404 for an unknown Board.
The installed OpenAPI comparison found one added operation. All 350
previous paths and 742 existing component schemas matched.
[Architecture schema evidence](inventory/r5-architecture-schema-verification.json) and
[installed OpenAPI diff](inventory/r5-architecture-schema-openapi-diff.json).

The separate legacy scenario-type run passed 71 tests and failed five.
Four failures came from snapshot serialization of a stored invalid
scenario type. One came from the native FastMCP invalid-field diagnostic.
All five reproduced in the prior Lite commit and the tagged Core test tree.
The 19 current Lite MCP and completion tests passed, including typed
rejections, versioned writes and idempotent replay on the tested entry
points.

In both installed wheels, two resource writes using one expected revision
produced one committed edit and one `resource_revision_changed` conflict.
The current wheel also returns the exact committed result when the original
request is replayed after native REST removal. Reusing that request ID with
different contents returns `request_id_reused`. A new edit returns `NOT_FOUND`,
and native REST continues to report the resource as absent. The previous
wheel returned `NOT_FOUND` for the exact replay. Nine focused tests passed.
The installed REST and MCP contract audits returned the same declarations
as the previous wheel. A46 and A47 remain partial across all entry points.
[Resource retry and concurrency evidence](inventory/r5-resource-replay-verification.json).

The previous installed wheel returned `POLICY_BLOCKED/progress_spec_required`
on exact retries of a committed progress report after native REST detached
its Card. The corrected wheel returned the stored response after detach
and after relinking the Card to another Spec on the same Board. Replay
still required access to the original Spec. A changed request body with the
same ID returned `CONFLICT/request_id_reused`. A copy of a disposable store
written by the previous wheel preserved its schema, Cards, results and
receipts after the replay. Each of the source and installed suites passed
eight cases, including the concurrent scenario-result conflict. The installed
smoke test verified startup and restart, full backup and restore, and the
live catalog of 19 tools and eight resources.
[Progress replay evidence](inventory/r5-progress-relink-replay.json).

The current 21-case MCP suite passed before the relation-specific audit.
The added controls reproduced two accepted request ID collisions between
the Card and Spec writers and between native Spec add and remove. The
correction checks their existing receipts in the write transaction. A
concurrent Card and Spec request with the same new ID committed one
write and returned `request_id_reused` for the other. Exact retries of both
historical receipts remained recoverable in a store with a prior collision.
The 26-case source regression and the installed relation cases passed.
[Relation retry and concurrency evidence](inventory/r5-mcp-relation-idempotency-verification.json).

The focused archive control reproduced five unexpected `NOT_FOUND`
responses when retrying committed MCP requests. Progress, corrective
relations, structured Spec children and resources now return those receipts
under the current Board, target and operation permissions. The 22-case
regression passed, including the native Spec archive cascade, a denied retry
after permission revocation, and conflicts for reused IDs and stale
revisions. Fresh writes still return `NOT_FOUND` for archived targets.
The installed wheel matched its source and passed initialization, restart
and full backup restoration, with the packaged UI, 19 tools and eight
resources. The installed registry check covered 290 baseline MCP names and
457 REST registrations. It uses FastAPI's effective route contexts for
included routers. The same 35 selected structured authoring cases passed on the
tagged and retained Core. The crosswalk records this and the Lite regression
for eight legacy requirement, scenario and decision operations. Full
field-level equivalence remains open under A44.
[Archive receipt regression](inventory/r5-mcp-archive-receipt-verification.json).

Path B coverage now uses the existing Amendment tab and the native
confirmation service. The local operator selects the governing
revision's declared Test Card and pending scenario. The service verifies
binding, current evidence and gate consumability, and the preview derives
`path_b_ready` from the persisted confirmation. The 77 Bug regression,
amendment, namespace and resource contract tests passed, along with 107
Card Modal and Path B frontend tests. The frontend build and its 80
packaged files were verified. The installed OpenAPI
comparison shows one added operation. All 346 previous paths and 733
previous component schemas matched the prior wheel. On disposable
SQLite, the installed listener returned 409 for an unbound scenario and
422 for a caller-supplied validator. The bound request persisted the
confirmation, and the preview advanced from `coverage_pending` to
`path_b_ready`.
[Installed amendment coverage OpenAPI diff](inventory/r5-amendment-coverage-openapi-diff.json) and
[installed Path B verification](inventory/r5-amendment-coverage-verification.json).

The installed resource actions persist source annotations and copy
Spec mockups and answered Q&A to a Card in the same Board. The 48
resource and gate tests passed, including inherited mockups and all
four source entity types. A disposable SQLite run verified attribution,
rejection of invalid selections, duplicate snapshot prevention, the
read-only Card snapshot and one comment from answered Q&A. The OpenAPI
comparison found three added operations and retained all 347 existing
paths and 737 component schemas.
[Resource action evidence](inventory/r5-resource-actions-verification.json) and
[installed OpenAPI diff](inventory/r5-resource-actions-openapi-diff.json).
The Linux image at `4e83bcdf` reached Docker `healthy` in 155.0 seconds on
disposable tmpfs with the image's default startup grace. The live smoke
verified UI, REST, reveal-once handoff, authenticated MCP with 19 tools and
eight resources, and registration of the three resource operations plus
Path B coverage confirmation in the installed OpenAPI.
[Linux runtime evidence](inventory/r5-docker-runtime-verification.json).

The 94 Spec CRUD and structured entity tests passed. Collection updates
hard-remove Business Rules and API Contracts. The versioned Decision
operation retains the revoked record after impact acknowledgement.
[Collection tests](upstream/core/tests/test_r01a_spec_crud_uow.py) and
[Decision tests](upstream/core/tests/test_spec_structured_entities.py).
The cross-surface A92 audit remains open.

Two clusters from the broad run were retested against the current tree.
The 21 native agent instruction checks passed. The retained evidence
fixture in the pinned Community tag omitted the reservation that the
tagged issuer already requires. The updated fixture supplies that typed
context. All 35 recovery and verification-currentness tests passed,
including byte continuity and rejection of tampered retained evidence.
[Evidence recovery tests](tests/test_evidence_recovery.py) and
[verification-currentness tests](tests/test_verification_currentness_integration.py).

The nine authored Learning recovery tests passed on the current tree.
All 18 data home identity tests passed in a targeted rerun.
The 52 native Delivery authority and Board isolation cases passed after their
fixtures adopted the edition's write transaction and current batch envelope.
The focused suites compare authorization across REST and MCP and verify that
refused requests leave the ledger unchanged.
[Delivery authority](tests/test_native_delivery_authority.py) and
[Board isolation](tests/test_native_delivery_board_isolation.py).
All 10 governed Spec takedown cases passed with requirement identities
produced by the same canonicalizer as the production authoring path. The
fixture now uses the same stored IDs for SQL and graph materialization.
[Spec takedown scenarios](upstream/core/tests/test_spec_takedown_ts1_ts8.py).
The 11 release contract tests also passed after updating their fixtures
to exercise the single-wheel version guard, the embedded Core version,
and the packaged Lite About and Help surfaces.
[Release guard tests](tests/test_distribution_compatibility.py) and
[packaged frontend tests](tests/test_frontend_release_version.py).
The package manifest gate now resolves the root `pyproject.toml`, verifies
individual files in force-included directories, and audits the two package
roots in the single Lite wheel. All 51 boundary tests passed. The installed
`RECORD` contained 1,479 files and all 46 required resources. A copied
`RECORD` with the entry for the migration schema comparison removed was
blocked by the gate.
[Boundary tests](upstream/core/tests/test_boundary_audit_12.py) and
[installed manifest evidence](inventory/r5-knowledge-audit-grounding-verification.json).

The Knowledge search and proposal handlers now use the Core application's
typed graph accessors. The adapter import audit found two fewer private
registry accesses, and the provenance audit found four fewer bridges.
The 22 selected AF21 tests passed, including a rogue import fixture in
the Lite tree. Both focused Knowledge tests passed, covering the typed
unavailable error and live SQLite and Grafx search and citations. The
Core checkout and boundary suite went from 47 to 49 passes compared with
`832dc0ed`. The two fixed cases classify relocated Core paths. The same
12 packaging and import gate cases failed on both revisions. The full-tree adapter audit still found violations in that checkout.
[Removal and release verification](inventory/r5-removal-release-verification.json).

Five retained import audit tests failed on the detached regression checkout.
Its audit found 14 violations, including one private import of the session
guard. The Core facade now exposes the existing scoped check, and the
manifest declares the individual graph contracts used by REST. The audit
classified all 1,513 imports as public with a private reach-in budget of zero.
The focused runs passed 83 Community, 93 Core and
11 consolidation tests. OpenAPI was identical across installed wheels.
The installed session flow preserved access denials, node staging and abort.
[Retained REST boundary evidence](inventory/r5-retained-rest-boundary-verification.json).

The frozen Core regression exposed three groups of qualification failures.
The pinned tag reproduced 24 cognitive failures from sparse records and
missing Task requirements. Using native fixture serialization and valid Task
links restored the checks. All 65 cognitive cases passed, including REST and
MCP parity and the completion safeguards.

Three Code Traceability source guards still resolved the old checkout layout.
They now inspect the resolved package. The pinned tag also reproduced the
outdated 63-event expectation. The retained registry has 64 unique names and
its source matches the pinned tag after namespace relocation. All 91 Code
Traceability cases passed.

Both controls rejected the obsolete `started` status in three public Card
move tests. The fixtures now exercise `in_progress` for the position and
anchor cases. Low-level tests still verify ordering of historical `started`
rows. All 17 resequencing cases passed.
[Core qualification evidence](inventory/r5-retained-core-qualification-reconciliation.json).

A15 passed. The installed OpenAPI retains all 58 fields across Board Settings,
Code Traceability, Analytics and Flow Health. Both TypeScript settings
interfaces match the pinned declarations. The form retained all 32 remaining
settings rows in order. M03/R02 removed the self-answering control, and the
approved self-answering and reviewer defaults account for the schema delta.
The Board Settings, default configuration and Header suites passed all 115
tests on a serial rerun after one test timed out in the concurrent run.
The corresponding native settings, reviewer attribution and Board template
suite also passed all 30 tests.
[Installed settings evidence](inventory/r5-installed-board-settings-preservation.json).

A08 passed. The retained REST routers exercised the four CRUD operations for
Ideation, Refinement, Spec and Task with disposable SQLite databases. The
native Task create cases covered both approved and in-progress Specs, with
implicit or explicit planning status. The authoring and retirement checks
also exercised the Lite MCP transport. The two runs passed 59 and 4 tests.
[CRUD verification](inventory/r5-a08-crud-verification.json).

A81–A83 passed on the installed wheel. REST and MCP rejected Ideation and
Refinement completion with the Resource Gate reason, and the Spec start with
the configured validation reason. Chromium verified those diagnostics in the
original modals. Matching Task, Test and Bug scopes were blocked under
Blocking and could move to Done under Advisory. The policy was changed using
Board Config. Its values, revisions and decisions matched after restarting
the same wheel. The Bug preview accepted the previously recorded passing
regression scenario and identified the actual remaining implementation blocker.
This also verifies A17 and A50. The Delivery Evidence Gate is one of the
installed controls verified under A16.
Focused suites passed 121 backend, 169 frontend and two installed Chromium tests.
[Installed gate verification](inventory/r5-gate-policy-verification.json).

Chromium also enabled both ambiguity gates from Board Config. With a limit of
3, the existing assessments scored 4 and blocked the Ideation and Refinement
with HTTP 400. After restart, both controls and both stored assessments retained
their values and the transitions were still blocked. Raising both limits to 4
allowed both subjects to reach Done in their current editions. The Refinement
recorded its assessment and completed directly from Review. The installed
exercise used REST for assessment records and transitions. Focused runs passed
63 backend, 30 Core gate and 99 frontend tests. A16 remains partial across the
full setting inventory. Two Board activation requests returned HTTP 503
after settings edits in the first Chromium run. Other activation calls,
the gate edits and the transition checks succeeded.
[Ambiguity gate verification](inventory/r5-ambiguity-gate-settings-verification.json).

Board Config saved all five native Spec Validation thresholds on the
installed wheel. REST confirmed each edit, and a fresh Chromium session
displayed the same values for the same Board after restarting the server.
In the native REST fixture, the stricter settings rejected the same five
scores from Review and Approved. Setting the bounds to the submitted scores
allowed each Spec to become Validated in its existing edition. The two
history entries retained their own thresholds and decision reasons. The
Approved case also passed on both pinned tags. The Lite selection passed 69
source cases and two isolated wheel cases. Both launches recorded a
separate 422 response for the fresh Board's unconfigured checklist binding.

Fresh v0.4.3 and Lite runs also changed each of the five bounds individually.
Each strict Board reported exactly one violation after restart. The
inclusive control accepted the same scores. Restoring equality and
restarting again moved all five previously rejected Specs per edition
to Validated without changing their validation edition or previous scores.
The prior records changed only in the fields that identify the current
assessment. The Specs followed the native Review or Approved lifecycle,
including decomposition and Requirement Lint on disposable stores.
[Spec Validation threshold evidence](inventory/r5-spec-validation-thresholds-verification.json).

Board Config saved the three Task Validation thresholds from Chromium on
the installed wheel. A fresh process and browser reopened the same Board
with all three values. Identical validation scores failed all three limits
on one Board and reached Done on the Board with inclusive bounds after
the native criterion, scenario, progress and resource checks were met.
Without scope results and resources, the inclusive Board returned both
completion blockers after accepting the scores. The REST history retained
the resolved limits and decision for each Task. Aggregate A16 remains partial.
[Task Validation threshold evidence](inventory/r5-task-validation-thresholds-verification.json).

On the installed wheel, Board Config saved Advisory and Blocking for the
Design System Gate. The native mockup route saved an unchecked mockup in
Off and returned a warning while saving in Advisory. Blocking returned
HTTP 422 with `design_system_required` and preserved the Spec version.
After reopening the same disposable home, Chromium still showed Blocking
and the same request left the same two mockups in that Spec. The first
server exceeded its graceful shutdown window. Both phases also recorded
Board activation HTTP 503 and a checklist binding HTTP 422. Aggregate A16
remains partial.
[Design System gate verification](inventory/r5-design-system-gate-settings-verification.json).

The installed follow-up reproduced the seeded Board's unconfigured checklist
response. The original panel offered policy setup and saved Blocking from the
keyboard. The REST binding and gate returned HTTP 200 on both launches. The
same Draft Spec remained blocked with `checklist_receipt_required`, and the
same policy digest and screenshot persisted after restart. Board graph
activation returned HTTP 200 and `ready` before and after restart. The
native checklist regression suite passed 57 cases.
[Installed Checklist and Board graph evidence](inventory/r5-checklist-gate-board-settings-verification.json).

Board Config now displays the persisted Missing reference closeout, Bug
Learning closeout and Graph query timeout. Chromium opened the same
disposable Board after restart and displayed both Blocking policies and
24,000 ms. Editing the reference policy and timeout saved Advisory and
27,000 ms while Bug Learning stayed Blocking. The wheel passed startup,
restart and full backup restoration. A separate two-Board probe confirmed
that direct requirement-link policy survived restart. The enforced Board
blocked the unlinked Task on REST and MCP with the same diagnostic shown
in the previews. The configured override allowed the matching Task to
start. The focused runs passed 116 frontend and 62 backend cases.
[Board settings readback and two-Board gate evidence](inventory/r5-board-policy-controls-verification.json).

The installed wheel also exercised Missing reference closeout with the same
Task and dangling test reference under both modes. Each mode was saved and
read back through the Board REST route. In Blocking mode, the REST preview
and `pulse_next` reported `missing_links_open`. The move returned HTTP 409
and left the Task in progress with its reference intact. In Advisory mode,
the preview and `pulse_next` allowed the Done edge, and the move closed the
same Task. Two focused tests passed. A16 remains partial across the full set
of gate decisions.
[Installed Missing reference closeout evidence](inventory/r5-missing-reference-closeout-verification.json).

The installed MCP wheel now returns the origin and typed configuration of
the gates in `pulse_next`, `pulse_report_progress` and `pulse_transition`.
The SDLC transition data matched the native REST preview. On the same Task,
blocking references required criterion links, advisory policy kept the scope
gate visible as skipped, and requiring Task Validation enabled only the
scenario requirement. The three output schemas accept earlier receipt
shapes and reject incomplete or mismatched metadata. Eight installed cases
passed.
[Public gate metadata verification](inventory/r5-public-gate-metadata-verification.json).

The existing scope progress route now publishes the same gate as `pulse_next`.
The recorded progress panel shows the enabled state, result, reason and
effective requirements, including the skipped state for advisory policies.
Eight tests on the rebuilt wheel checked the REST and MCP behavior. The 124
frontend tests include blocked, passed and skipped presentation. The installed
MCP exposes 19 tools and eight resources. A16 remains partial across the other
gate sources and their UI presentation.
[Scope progress gate verification](inventory/r5-visible-scope-progress-gate-verification.json).

The native missing-reference gate remains visible on the Spec and Card when
there are zero findings or blocking is disabled. Chromium reopened one Spec
after a Board settings change and showed the skipped and passed results.
Eight installed cases checked REST and MCP, including blocking references and
denial of saved gate access after permission was revoked. Three output schemas
accept both prior receipts and the new typed origin. The frontend suite passed
117 cases. The browser logged HTTP 503 during Board runtime activation and
rendered the Spec from its available REST detail.
[Relational reference gate evidence](inventory/r5-relational-reference-gate-verification.json).

The current Lite wheel and the pinned Core and Community pair activated fresh
disposable Boards and served their graphs. With the same native writer lock
held, both returned HTTP 503 with `board_runtime_busy` and `Retry-After: 1`.
Releasing the lock restored activation and graph reads in both editions. The
Board from the reference-gate capture also activated on a subsequent run with
default embedding settings and returned its stored node and edge. The original
browser capture retained the HTTP status, so its precise cause is unconfirmed.
The focused suites passed 64 backend and 25 frontend cases.
[Board runtime activation evidence](inventory/r5-board-runtime-activation-verification.json).

Chromium turned off resource-to-Task coverage from the original Board Config.
The same Spec retained its mockup obligation and the coverage decision became
allowed. A fresh installed process and browser reopened the same Board with
the disabled control and decision. Turning the gate back on blocked the same
uncovered mockup. Enabling auto-derivation then covered it through the existing
Task and satisfied the enabled gate. The control Board stayed blocked.
The resource-type selection saved KB and Mockup, then returned to Mockup
when the focused KB button received Space. The 70 installed backend and 121
frontend tests passed, including 16 REST and MCP resource-promotion cases.
Board activation returned HTTP 200 on both launches. The test Boards used
the unconfigured checklist state, which returned its usual HTTP 422.
Aggregate A16 remains partial across the other policies.

Current Lite and v0.4.3 Community repeated native validation using four
disposable Boards each. After restarting, enabling resource derivation
for Architecture or selecting Architecture refused validation with the
native missing architecture error. Requiring resource allocation separately
refused the same uncovered mockup. The control Spec validated. The three
refusals preserved the original Specs and wrote no assessments. Restoring
each setting and restarting admitted those same Specs with their mockups
intact. Lite also returned the Board policy reason when a check was Off.
[Board resource coverage verification](inventory/r5-resource-coverage-board-verification.json).

The installed Board Config saved each of its seven coverage overrides
independently. The second process reopened the Board with all seven choices
saved. Restoring business rule coverage preserved the other six overrides.
REST readback confirmed the expected values on the edited Board and the
control Board at every recorded step. The controls and their typed schemas
matched the pinned baseline.

The installed Community run passed 29 tests. The new cases drove the same
Spec through successive blockers for scenario, business, technical,
contract, integration and observability coverage. The allowed-transitions
preview and the direct move returned the same diagnostics. The quality
validation path also tested uncovered acceptance criteria and retained the
requirement to submit a validation after the coverage checks cleared. A
rejected operation left the Spec and its history intact, and restoring the
last gate made it block again. The installed Core run passed 130 tests,
including Code Evidence Matrix coverage and projection-integrity checks.
One original test still expects Review to be ineligible for `ready_to_conclude`
under the earlier approval lifecycle. The R5 lifecycle authorizes validation
from Review while preserving the current-edition and action checks.
A16 remains partial and A92 remains pending.
[Board coverage override verification](inventory/r5-board-coverage-override-verification.json).

The installed Board Config preserved the scenario evidence override and its
warning banner. The banner followed the selected Board and persisted after
restart. Its link reopened Board Config, where restoring the evidence
requirement hid the banner and blocked the next evidence-free status change.
The control Board returned HTTP 422 throughout. The status operation, request
schemas, switch and banner matched the pinned baseline.

On the Board with the override enabled, the scoped status route accepted
`passed`, `automated` and `failed` without evidence. Each action recorded the
human actor and the `bypassed` verdict. The Spec stayed at zero of five
validated scenarios, and the two Specs had zero verification acceptances.
A scenario with a declared verification method still required an authenticated
result. The route also rejected an invalid receipt payload and preserved the
other scenarios. The focused runs passed 72 installed Core tests, eight
installed Community tests and 126 frontend tests. A16 remains partial and A92
remains pending.
[Scenario evidence override verification](inventory/r5-board-scenario-evidence-verification.json).

The previous installed candidate previewed a Bug regression blocker in
three threshold cases, then moved the same Bug into execution. The status
writer converted the persisted severity enum into its qualified name, which
the threshold predicate interpreted as `minor`. The preview, transition and
completion checks now use the persisted severity value. Seven installed
REST cases covered all three severities, enabled and disabled policy, and
matching and below-threshold outcomes. Rejected moves returned the native
`missing_regression_test_task` code and left the Bug in `not_started`.
The threshold remains configurable through the original Board API.
The new wheel passed startup, restart and startup after a full backup
restore. It exposed 19 public MCP tools, eight MCP resources and 464
application REST registrations. Three Core test failures reproduced on
both wheels. One fixture omits Bug origin metadata and two expect the
former `Started` entry state. A16 remains partial and A92 remains pending.
[Bug regression severity verification](inventory/r5-bug-regression-severity-verification.json).

The installed Board Config cognitive closeout switch and its typed setting
matched the pinned baseline. The Task closeout preview and mutation blocked
with `cognitive_consolidation_pending` on both Boards. The preview repeats
the reason-code prefix in its diagnostic. Enabling the override
in Chromium cleared the preview blocker and let the selected Task finish.
The control Board continued to block its Task. The choice persisted across a
fresh process and Chromium session. Restoring enforcement blocked the second
Task on the edited Board. Rejected transitions preserved the Card state.

The installed Cognitive Action Center returned the same two pending items
before the override, after the Task completed and after enforcement was
restored. The fixture seeded only the starting execution statuses in a
stopped disposable database. Board edits and closeout operations used their
public surfaces. The focused runs passed 71 installed Core tests, 27
installed Community tests and 121 frontend tests. Separate Bug Learning
cases retained their configured capture requirement with the cognitive
override enabled. A16 remains partial and A92 remains pending.
[Board cognitive closeout verification](inventory/r5-cognitive-closeout-board-verification.json).

The installed Board Config lowered the Test Card scenario limit from three
to one and retained the selection across restart. An existing two-scenario
Card kept its links, accepted a title edit and reopened with the same state.
A new one-scenario Card was accepted. New Cards and scenario edits above the
limit returned HTTP 409 on the edited Board. The control Board accepted two
scenarios at its saved limit of three. Restoring three on the edited Board
allowed the previously rejected edit.

The direct scenario-link operation also returned HTTP 409 at the lower
limit. Restoring the limit let it persist the Card reference and the Spec
backlink. Public `pulse_card_save` rejected both above-limit operations and
preserved the Card, the Spec links and the mutation receipt ledger. The
selector and typed setting matched the pinned baseline. The focused runs
passed 206 tests across Core, Community, public MCP and frontend suites.
Both browser sessions logged the known HTTP 422 for the unconfigured
checklist binding.
A16 remains partial and A92 remains pending.
[Board scenario limit verification](inventory/r5-scenario-limit-board-verification.json).

The pinned Community build and the installed Lite wheel saved Portuguese
and German from the original Board Config selector. The selected languages
reopened after a server restart, and deselecting Portuguese left German
saved. The control Board stayed at the empty default. Both REST adapters
deduplicated repeated codes in input order and returned HTTP 422 for an
unsupported code.

The two Requirement Lint preflight routes returned the same edition,
anchors, ruleset digest and submission fence across all selections in
both builds. The pinned preflight contract omits the language selection.
Both builds returned the same typed HTTP 422 for an unconfigured
checklist. The native UI handles that reason as the initial setup state.
The tagged browser also logged HTTP 503 while activating the control Board
before opening My Board.
The focused runs passed 144 frontend and installed backend cases.
A16 remains partial and A92 remains pending.
[Board lint language verification](inventory/r5-lint-language-board-verification.json).

The installed server saved all 58 paths declared by the pinned Board Settings
schema through the normal Board and Flow Health REST routes. After a restart,
every value matched the saved configuration and the control Board retained its
own settings. An older Flow Health revision returned HTTP 409. An invalid
impact mode and a preflight freshness value below the allowed range returned
HTTP 422. The coverage index links all 58 settings to this run and preserves
the existing evidence for individual gate decisions. The installed suites
passed 65 Core cases and 31 delivery, decision review and public MCP cases.
A16 remains partial across the full set of effective gate decisions.
[Board Settings runtime evidence](inventory/r5-board-settings-runtime-verification.json).

The current installed wheel replayed all 58 saved settings after restart.
The REST and public MCP planning decisions matched the prior run after
aligning the generated fixture IDs and timestamps. The replay restored the
Task allocation gate, then satisfied it with a persisted requirement link.
It also verified the Architecture decision after a recorded
`not_applicable` declaration. The form comparison retained 32 tagged
rows, confirmed the authorized self-answering removal and verified both
Bug regression controls. Five injected contract or control changes were
rejected, and all 114 focused frontend cases passed. A16 remains partial.
[Current Board Settings replay](inventory/r5-board-settings-runtime-verification.json).

Chromium saved Require for the execution report impact policy and reopened
the same selection after a fresh server start. A report without impact
returned HTTP 409 with `impact_evidence_required` and preserved the Card.
The Board in Off accepted the same report. On the Require Board, an
invalid repository value returned HTTP 422 and a valid impact section
allowed the same Card to enter Validation. The stored evidence retained
the authored file entry. Advisory allowed the report and recorded one
`impact_evidence_missing` activity event. Off allowed it without that event.
The mode controls and typed setting matched the pinned baseline.
The focused source suites passed 59 Core and 37 Community cases.
[Impact evidence policy verification](inventory/r5-impact-evidence-board-verification.json).

When the Board requires full context and the server cannot resolve it,
`pulse_transition` returns `POLICY_BLOCKED/full_context_unavailable`.
The Spec keeps its status and the database retains one sanitized denial audit.
After the resolver recovers, the same request ID and revision can succeed.
The successful decision records a full-context fingerprint, and its exact
replay returns the original result. The focused suites cover denied Spec moves
and Spec evaluations, as well as the retained validation transport.
[Critical-context denial verification](inventory/r5-lite-critical-context-denial-verification.json).

Board Config and Global Default now use the existing keyboard tab behavior.
Arrow keys move focus, Enter and Space select the focused tab, and Escape
returns focus to the Header menu. Global Default reads its active template
only after selection. The installed Community tag and the rebuilt Lite
wheel each passed the 20-case visual preservation run. The two tab-strip
captures are byte-identical on desktop and mobile.
The retained 25-case fixture run reproduced the three imported historical
view failures in both editions. The separate Lite readiness retest passed all
100 warm openings with a maximum of 344.7 ms. Its case timeout covered the
complete loop, with the one-second target measured on every opening.
[Board tab verification](inventory/r5-board-tab-navigation-verification.json).

Global Default wraps its template actions on narrow screens. On the
installed tag and preceding Lite wheel, Save as new version overflowed
at 390 px, with Discard also overflowing at 320 px. Chromium measured
all existing controls inside the candidate panel at both widths. At
320 px, Enter created a new active template with the edited validation
gate. Reopening the panel read back the saved value. The action-strip
captures match the pinned baseline at 768 and 1440 px.
[Global Default responsive verification](inventory/r5-global-default-responsive-verification.json).

The complete frontend run for the Board tabs revision passed 3,111 of
3,112 tests across 307 files. The Kanban test reproduced its sole failure
in a focused run. Its assertion expected the older hook signature. The
updated test checks that read authorization stays active and modal
suspension moves through false, true and false. All 13 cases in the
Kanban file passed after the correction.
The complete frontend rerun passed all 3,112 tests in 307 files after the
Kanban test correction. The recorded source and embedded frontend trees
match this release candidate.
[Frontend run and Kanban reconciliation](inventory/r5-current-frontend-suite.json).

The Spec transition preview and the Lite MCP write now use the same native
decomposition reason. A Draft Spec cannot start execution. With qualitative
evaluation enabled and technical validation disabled, a Spec in Review
with no current approval receives `spec_evaluation_required` once the other
start checks pass. The rejected write keeps its status and revision. The
same authorized author can submit the required evaluations and start the
Spec. The retained ambiguity
override still enforces its edition fence, and the operator's REST decision
records the actor and reason. These cases supply direct evidence for the
qualitative evaluation, state transition and human-control rows.
[Native gate outcomes verification](inventory/r5-native-gate-outcomes-verification.json).

The public Lite MCP preview, progress guide and transition denial identify
the available operation for a blocked Spec. The qualitative flow uses the
evaluation revision from pulse_read. The technical flow uses the transition
revision and planning fence from pulse_next. Four tests passed on the
source and on the installed wheel, including the author completing both
paths and the native REST preview returning its existing diagnostic. The
installed contract comparison verified 19 public Lite tools, eight resources
and 463 REST operations.
[Public Spec gate remediation verification](inventory/r5-public-gate-remediation-verification.json).

The gate matrix now includes all ten checks declared by the pinned Spec
planning registry. The installed wheel retains the same registry and nine
matching predicate definitions after namespace relocation. The scenario
coverage predicate has the classified R5 change for active same-board Task,
Test and Bug links. The installed suites passed 41 selected cases covering
planning, coverage overrides, scenario links and Decision verification.
[Spec planning structural gate verification](inventory/r5-spec-planning-structural-gate-verification.json).

Discovery and relation receipts now check current read access before
returning their stored results. Two different edits at one Ideation revision
produced a single committed edit and a retryable conflict. REST confirmed
one version increment, and the authorized retry returned the stored result.
Five source tests and eight installed tests passed on the affected and
adjacent paths. The installed public contract still contains 19 Lite tools
and eight resources.
[Discovery and relation receipt authority](inventory/r5-discovery-and-relation-receipt-authority.json).

The installed MCP regression passed all 35 selected cases. The protocol
case passed on retry after the harness received the committed schema fixtures. The tests exercise all 15 public writer families and the preserved
read behavior. The write coverage report links each writer to its
published revision requirements and selected passing cases.
[Installed write contract coverage](inventory/r5-mcp-write-contract-coverage.json).

The installed reference-gate wheel passed 21 distinct cases and three
targeted reruns. Every public writer returned a stored result on replay
and rejected reuse of the same request ID with a changed body. Competing
edits to the six Requirement kinds and Decision supersession each
persisted one receipt and one Spec revision increment. The MCP listener
also rejected stale removals of Card and Spec predecessors. Of the 196
failed writer calls in these fixtures, 14 returned a framework error
without the public envelope.

The common MCP adapter now returns a typed `VALIDATION_ERROR` when a
response fails schema validation. The installed 21-case regression resolved
13 of the 14 failures. A separate Spec save retest on the following wheel
confirmed that an invalid validation summary reaches the same check. The
latest result for each selected case includes 452 writer calls and 196
errors. Every observed error validated against the published schema. The
rollback fixtures confirmed that failed writes left no new mutation
receipt and could be submitted again after the projection was restored.
The final wheel publishes 19 tools and eight resources. Its 464 application
REST registrations and full OpenAPI document match the reference-gate
wheel. A46 and A47 remain partial across other paths.
[Installed writer regression](inventory/r5-mcp-write-contract-coverage.json).

The new wheel passed 47 Code Evidence policy tests. The 36 planning cases
cross the Board and Spec skip settings with the quality gate, projection
availability, and retained REST and native MCP execution. Both skip scopes
turned off coverage enforcement when the projection was complete. An
incomplete or unavailable projection blocked validation and preserved the
stored Spec. The remaining cases cover the published settings contract and
SQLite persistence of the Board and default template configuration. These
results qualify the tested Code Evidence policy paths under A16.
[Code Evidence policy regression](inventory/r5-board-coverage-override-verification.json).

The installed Board REST route saved Code Traceability Blocking and Advisory.
Fresh SQLite sessions and REST reads returned the saved mode. On the same
Task, the native start gate kept the missing-target reason visible in both
modes. Blocking raised the typed rejection. Advisory allowed the transition
at this gate and retained the diagnostic. The route returned HTTP 422 for an attempt to
author Off and preserved the Advisory setting. Both selected installed
cases and 79 Board Settings frontend cases passed. Aggregate A16 remains partial.
[Installed Code Traceability mode evidence](inventory/r5-board-traceability-mode-verification.json).

Board Settings now has verified coverage of receipt resolution, freshness
and minimum trust. The installed fixture saves each policy through REST and
reads it back from a fresh SQLite session before evaluating the same Task and
receipt. A five-minute policy marks the receipt expired. Requiring a current
receipt blocks the Card-start gate. Requiring a resolved target preserves the
expiry diagnostic and permits the Task at that gate. Requiring corroboration
blocks the same single attestation with the typed trust diagnostic. The API
returns HTTP 422 for a 59-second value and retains the saved policy. Both
installed cases and 34 form tests passed. Aggregate A16 remains partial.
[Receipt policy evidence](inventory/r5-board-traceability-mode-verification.json).

The Card Move route now returns the same typed HTTP 409 envelope as Spec
transitions. After the Board policy changed, the same Task returned
`code_investigation_receipt_expired` under the freshness policy and
`code_investigation_trust_insufficient` under the corroboration policy.
Fresh SQLite sessions found the Task in `not_started` after each rejection.
The resolved-target policy permitted the move with the expired receipt and
persisted `in_progress`. The 31 selected cases passed in source and on the
installed wheel. The two wheels published identical OpenAPI and route
registrations. Aggregate A16 remains partial.
[Installed Card Move evidence](inventory/r5-board-traceability-mode-verification.json#native_card_move_verification).

The public Lite guide was checked against the REST transition preview for
four saved Board policies applied to the same Task and technical receipt.
The guide reported the matching start gate result and the current policy
revision in each case. Both transports rejected the start with the same
typed reason when the policy required a fresh or corroborated receipt and
the existing receipt fell short. A fresh SQLite session confirmed both
rejections left the Task in `not_started`. The resolved-target policy
permitted the start, and REST persisted `in_progress`. The first combined
run found that a mocked adapter resolver survived fixture teardown through
a deferred module import. The fixture now registers its adapter in the
test runtime registry. The ordered follow-up passed both the public guide
case and the REST/MCP completion case. The subsequent run passed 120 cases
across the nine affected modules. Aggregate A16 remains partial.
[Public guide and Card-start evidence](inventory/r5-board-traceability-mode-verification.json#public_receipt_gate_transport_verification).

Fresh installed runs reproduced the three receipt-admission decisions,
both Refinement attestation outcomes, both Task-start policy changes and
four receipt-content write outcomes after restart. The two three-case
source suites passed. The rebuilt startup wheel matched its original
archive digest.
[Traceability policy restart evidence](inventory/r5-board-traceability-mode-verification.json).

Five further Code Traceability selectors match the tagged JSX and typed
fields. The form tests change the attestor policy, evidence receipt
requirement, overlap handling, source state and receipt content, verify
that each change preserves the other values, and render the returned policy
when it is passed back as saved settings.
The 39 form tests and 64 existing Core and Delivery evidence tests passed.
Installed Board Settings persistence after restart is verified separately.
Aggregate A16 remains partial.
[Additional Code Traceability controls](inventory/r5-board-traceability-mode-verification.json#advanced_policy_controls_verification).

The observed-state policy has a separate runtime check with one
technical receipt for a dirty worktree. The Board allowed the same Task
under `allow_dirty_attestation` and blocked it under
`require_committed_attestation`. Native evaluation reported
`committed_attestation_required`, and REST and public MCP both rejected the
start with `code_investigation_unavailable`. The Task stayed in
`not_started`. Restoring the permissive policy allowed REST to persist
`in_progress`. Both receipt variants and six retained graph cases passed.
Aggregate A16 remains partial.
[Observed workspace state policy evidence](inventory/r5-board-traceability-mode-verification.json#observed_state_gate_verification).

The installed Community and Lite replay verified the saved workspace
policy across two restarts per edition. After the first restart, the
strict Board rejected a Task with a dirty workspace receipt and kept it
in Not Started. The permissive Board accepted the same kind of receipt.
A third Board under the strict policy accepted a committed receipt.
Restoring the permissive policy and restarting again admitted the
original Task. Each Task wrote one transition to In Progress, and all
receipt rows remained unchanged.
The fresh installations repeated the same REST decisions and verified
the recorded receipt rows across two restarts per edition. On Lite,
the public MCP preview matched the native refusal.
[Installed workspace policy replay](inventory/r5-card-observed-state-restart.json).

The Board overlap policy was checked with two Cards targeting the same
file. `off` and `warn` allowed the second Card to start. With
`block_parallel` saved, native evaluation identified both targets, the
public guide and REST preview gave the same reason, and both mutation
transports returned `implementation_overlap_blocking`. SQLite retained
`not_started`. After the fixture set the first Card to Done, REST and
MCP reported the start was available under the same saved policy, and
`pulse_transition` persisted `in_progress`. The focused source case
and 14 overlap persistence cases passed. An initial combined run also
hit a graph health deadline in a retained projection case. The original
case passed in isolation. The final combined run passed all 20 selected
runtime, persistence and graph cases. Aggregate A16 remains partial.
[Overlap policy runtime evidence](inventory/r5-board-traceability-mode-verification.json#overlap_policy_gate_verification).

The Board receipt-content policy was checked through the native REST
investigation and evidence routes. `safe_excerpt` required the capability
and persisted the submitted excerpt and digest. After saving `metadata_only`,
the same excerpt was refused on replay, creation and supersession with
`excerpt_forbidden_by_receipt_content`. Metadata-only writes succeeded
using the existing receipt and a reduced-capability receipt at a new
declared revision of the same source. Both writes stored null excerpt
fields and the original evidence remained readable with its excerpt.
The retained Core treats a changed capability declaration for the same
revision and selector scope as a conflict. Both policy services match
the tagged Core after namespace relocation. All 44 REST and transport
cases and 32 retained Core cases passed. Aggregate A16 remains partial.
[Receipt-content policy evidence](inventory/r5-board-traceability-mode-verification.json#receipt_content_policy_verification).

Refinement completion now returns HTTP 409 with the native Code Traceability
reason when REST rejects the transition. The source reproduction returned
HTTP 400 with only the human-readable message. Saving the Board policy as
`none` or `preferred` made missing evidence advisory. With `required`, the
REST preview and MCP guide agreed on the blocker and both mutation paths
rejected completion without changing the Refinement or creating a snapshot.
Uncited evidence also blocked completion. Citing current technical evidence
satisfied the same policy and froze the successful transition with provenance.
The generated 16-path router OpenAPI matched before and after. All 47 REST and
MCP cases, 49 retained Core cases and 52 frontend consumer cases passed.
Aggregate A16 remains partial.
[Refinement evidence admission](inventory/r5-board-traceability-mode-verification.json#refinement_evidence_attestation_verification).

The wheel built from `3dfccf45` passed both policy regressions outside the
checkout and five public MCP contract and resource tests. It exposes exactly
19 tools and eight guides. The 290 names in the crosswalk come from the
pinned Core catalog. The installed registry kept all 425 baseline REST
registrations and recorded 39 classified additions. Its measured OpenAPI
and tool contracts match the previous installed audit. The pinned frontend
source comparison found 673 identical paths, 63 modified paths, six
additions and zero removals. The in-memory SQLite check preserved 1,043
baseline objects and matched the 15 authorized additions. A92 remains pending
for the complete render, runtime and test evidence.
[Current wheel evidence](inventory/r5-board-traceability-mode-verification.json#installed_wheel_verification).

The Card execution gate consumed the saved Code Traceability policy in
both completion paths. A missing execution record was advisory under
advisory mode and blocked under blocking mode. After the native REST
submission recorded a current target result, the corroborated trust policy
still blocked that single-attestor receipt. REST preview and the public MCP
guide agreed on each reason. Both rejected writes left the Card in Progress.
The original single-attestation threshold then allowed REST and MCP to
complete the Card on separate fixtures, with the execution record preserved.
All 49 combined transport cases, 17 retained Core evaluator cases and both
installed-wheel completion cases passed. Aggregate A16 remains partial.
[Card execution policy evidence](inventory/r5-board-traceability-mode-verification.json#card_execution_policy_verification).

Both installed editions passed 20 Chromium cases in dark mode at 1440 ×
1000 and 390 × 844. The suite covers the five primary stage views, the
header and its retained dialogs, and the keyboard theme switch across
reload. The two Knowledge Graph views returned the loaded empty state on
each server. 19 of 42 screenshot pairs match pixel for pixel.
The report records the differences and the four Lite accessibility
captures. The Lite visual run used a disposable home prepared with init.
Its first cold launch reached the 240-second readiness timeout. In both
mobile Analytics captures, the end-date input extends beyond the visible
right edge. Three captures have different loading states. Populated
detail and canvas states outside the suite remain
part of the broader visual acceptance.
[Dark theme comparison](inventory/r5-dark-theme-pair-verification.json).

On the previous installed source, the open Knowledge Graph controls left
part of the empty guidance and Help outside the viewport at 320 and 390
px. The controls now stack above the original canvas on narrow screens.
Both themes fit the measured controls. Keyboard collapse and expand
transfer focus and preserve the saved preference. The measured control
positions at 768 and 1440 px match the previous wheel. The packaged Sigma
renderer kept an open node detail panel visible after resizing to 390 px.
The mobile node preview and its Show more action passed along with the
desktop ForceAtlas2 test and 28 focused frontend cases.
Both light desktop and tablet captures match pixel for pixel. The dark
captures differ inside the sidebar where the Lite images show node count badges.
[Mobile Knowledge Graph verification](inventory/r5-mobile-knowledge-controls-verification.json).

The comparison was repeated after the empty global Guidelines catalog and
the seeded Local Agent records loaded. All 16 Chromium cases passed across
the two installed editions, both themes and both viewport sizes. The four
Guidelines screenshot pairs match pixel for pixel. The loaded Agents
captures show the enrolled agent and its board assignment in both
editions. The comparison records the R04 preset and override differences.
At 390 px the Guidelines search field is clipped in both editions.
[Settled Guidelines and Agents comparison](inventory/r5-settled-guidelines-agents-verification.json).

At 320 and 390 px the Guidelines navigation and content now share a
vertical scroll area. The heading and original actions wrap inside the
modal. The installed Chromium cases verified the search field, all three
views and keyboard access in both themes. The dialog captures at 768 and
1440 px match the previous package pixel for pixel. The 87 focused
Guidelines and Waivers tests passed.
[Responsive Guidelines verification](inventory/r5-guidelines-layout-verification.json).

The previous package clipped the Analytics date range and export at 320
and 390 px in both themes. The updated toolbar wraps the original controls
and names both date inputs. Chromium verified the overview at 320, 390,
768 and 1440 px and included Bug clusters in the 390 px Board view.
At 320 px the date controls and CSV export were reachable with Tab. The
native endpoint downloaded a CSV for the edited range. The desktop
control strip matches pixel for pixel in both themes.
[Installed Analytics date controls](inventory/r5-analytics-date-layout-verification.json).

Canonical Board coverage now returns the Decision verification status and
proof references supplied by Core. Both the pinned Community model and the
previous Lite model rejected these fields. In the installed candidate, an
inspection moved the same Decision from `inspection_pending` to `verified`.
JSON and CSV reported the same inspection reference, and the functional
requirement row kept its original shape. The Board's legacy skip setting
still changes the historical Discovery flag. Current Analytics continues to
require verification evidence for coverage. The focused native REST and
transport suite passed 36 cases.
[Decision coverage runtime and OpenAPI verification](inventory/r5-decision-coverage-transport-verification.json).

The full Vitest run against the Analytics layout source passed 3,107
cases across 307 files. Five cases reached the 15-second limit. The same
five cases all passed when selected and rerun on that source with one
worker. The report retains both executions and the exact source tree.
[Analytics frontend suite and serial retest](inventory/r5-current-frontend-suite.json).

The full Guidelines revision Vitest run passed all 3,112 cases in 307
files. The evidence binds that run to the precise source and embedded
frontend trees.
[Guidelines frontend suite](inventory/r5-current-frontend-suite.json).

The full frontend suite for the mobile Knowledge Graph revision ran 3,112
cases in 307 files. The run passed 3,110 cases and recorded two 15-second
timeouts in `ArchitectureTab`. A one-worker rerun on the same frontend tree
passed all 31 cases in that file, including both timeouts. Every case from the
full run has a passing result across the two runs.
[Mobile Knowledge Graph frontend suite and serial retest](inventory/r5-current-frontend-suite.json).

On the installed wheel, simultaneous Board title and policy edits used the
same revision and distinct request IDs. One edit produced a new revision and
one stored receipt. The competing edit returned a retryable
project_revision_changed conflict. The current MCP read and persisted
Board row matched the winning edit, and its retry returned the saved result.
[Installed Board concurrency test](inventory/r5-current-installed-mcp-suite.json).

The original Header disclosure now exposes its name and expanded state.
Board, About and Knowledge Graph receive dialog focus and return focus to
the opener. Help returns focus to the menu or the contextual Checklist
link that opened it. The 84 focused tests passed. On the installed wheel,
Chromium opened the menu and Board by keyboard, wrapped Tab in both
directions and returned focus with Escape at 1440 by 1000. At 390 by 844,
the menu opened by keyboard and About announced its dialog, focused Close
and returned focus on Escape. The existing visual suite passed all 20
cases on each runtime and produced 40 screenshot pairs. This is a scoped
A62 verification. The aggregate visual and accessibility checks remain open.
[Header keyboard and paired visual evidence](inventory/r5-header-keyboard-verification.json).

At 390 by 320, the previous installed About dialog started 116.5 pixels
above the viewport. The rebuilt dialog fits inside that viewport. Its
Close control stays visible while the licensing content scrolls. In
Chromium, Tab focused the reading region, End reached the source and
contact links, Home returned to the product heading and Escape restored
the Header menu focus. The licensing source matched after normalizing
indentation. The installed visual suite passed all 20 cases, and 52
focused frontend tests passed.
[Short-viewport About verification](inventory/r5-about-scroll-verification.json).

The pinned Core passed 53 of 65 cases across six retained gate, readiness and
Q&A test modules. The prior R5 checkout passed 33, with 12 failures common
to both controls. The updated R5 passed all 66 cases, including all 12 shared
failures and a new active Bug case. The tests exercise rejection handlers on
the relocated MCP server, same-actor Q&A attribution and audit, Board
isolation, and Spec readiness with active linked Tasks, Tests and Bugs.
The shared failures came from fixtures with incomplete cognitive ledger rows.
With the native serializer, the tests verified that MCP refuses agent skip
actions without changing ledger status, humans can apply and remove skips
with an audit, and active skips leave canonical debt and DLQ blockers visible.
[Retained gate test verification](inventory/r5-gate-test-authority-verification.json).

In a second paired run, the pinned Core passed 50 of 77 cases and R5 passed
58. All nine Spec takedown and six graph-layer cases that failed in the
earlier frozen Core run passed in the R5 comparison. The Card start tests
now use the native `in_progress` transition. The Spec validation test pins
the reviewed gate with Review and Approved as its source states and the
same native promotion to Validated. The focused regression selection passed
all 76 cases. The projection fixture now supplies a complete empty
architecture population for the same Spec. The 56-case retest passed,
including all three shared projection failures.
[Card start and Spec validation evidence](inventory/r5-core-start-validation-reconciliation.json).

All seven inherited scenario status failures passed with authenticated native
results. The retained REST writer resolves the human actor's reservation.
Native completion now reads the accepted operational result for the current
Spec edition. The Test Card and Board projections both changed from zero
of one to one of one, and the linked Card revision advanced before the Test
Card closed against its Done Spec. The regression also covers newer declared
results and stale declarations after a change to the scenario's semantics.
The focused Core and Community selections passed 104 and 112 cases.
The final Core run included the compact outcome read. The installed wheel
from runtime commit `4afcee81` matched its source and passed explicit
initialization, restart and full backup and restore. The authenticated
listener exposed 19 MCP tools and eight resources. A disposable unmarked
store kept its original files.
[Native scenario progress and completion](inventory/r5-native-scenario-scope-progress-verification.json).

The Bug regression gate now reads the same current outcome as the progress
projection. An eligible signed result counts when its observation occurred
after the Bug was created. A report filed later for an observation taken
before the Bug fails that timing rule. Publication advances the revision of
the active Bug linked through `corrects`. The Board and Spec projections show
invalidated history as stale across a semantic edit, a reversal and a new
edition. An inconclusive report remains blocking. The focused tests passed
116 Core cases and 121 Community cases. The final invalidation module
passed all 33 cases after adding the inconclusive report assertion.
The rebuilt wheel matched the source and verified initialization, restart
and full backup restoration from an isolated installation.
[Bug regression and invalidation evidence](inventory/r5-native-scenario-scope-progress-verification.json).

An older Lite declaration had resumed counting when a scenario's original
text was restored. The stored report now binds to the Spec edition and
native verification generation. MCP and both REST scope projections
kept the earlier result stale after restoration. A cosmetic edit kept
the result current. The corrective gate accepted the stale scenario as
pending work and refused the same scenario while its result was current.
The original MCP receipt still replayed its stored response. Focused
selections passed 46 Community cases and 116 Core cases.
The broader Community selection passed all 124 cases with the native
verification triggers registered in its fixture. The independently
installed wheel agreed across Card, Spec and Board in a read-only probe of
the persisted scenario data and passed startup, restart and full restore.
[Declared scenario verification](inventory/r5-lite-declared-scenario-authority.json).

A23 and A84 passed on the pinned baseline and the installed Lite wheel.
The native Ideation, Refinement and Spec routes confirmed Knowledge creation,
listing, preview, deletion and provenance. Chromium created and removed
Spec Knowledge and uploaded, downloaded and deleted Card attachments. It
reopened the retained Knowledge and attachment after restart on both runtimes.
The same fixture verified separate reference and snapshot assignments, exact
request replay, stale revision rejection and board isolation. On the installed
Lite wheel, MCP listing matched REST and a Knowledge content edit remained
searchable at the same source after restart. Fifteen routes and 27 referenced
schemas matched the pinned OpenAPI. Focused runs passed 28 baseline backend,
36 Lite backend and 53 frontend tests.

The multipart upload now has a field-level mapping from the native MCP
attachment operation. Inline Base64 and a native ingestion reference yielded
the same file bytes, media type and filename as multipart REST. The installed
wheel round-tripped a file above the Lite MCP limit and preserved the native
Board and deletion boundaries. All 21 focused attachment and resource tests
passed.
[Paired Knowledge and Resources verification](inventory/r5-knowledge-resources-verification.json).

The native Knowledge creation routes for Ideation, Refinement and Spec now
have verified field mappings. REST, native MCP and Lite preserved the content,
governance metadata and identity-bound digest. The installed Lite tool returned
all 17 native field issues for the rejected fixture and left the parent records
intact. The focused suite passed 58 tests and the import boundary passed four.
All 38 public MCP schemas and the installed OpenAPI matched the prior version.

A26 passed with paired desktop and mobile captures of the Ideation Knowledge
preview and the Story Mockups tab, together with verified Refinement, Spec and
Card resource details from the earlier paired runs. The marked Ideation
lifecycle change adds Evaluating above the preserved Resources tabs.
[Entity resource evidence](inventory/r5-knowledge-resources-verification.json).

A27 passed on the installed wheel. The browser followed Story through Ideation,
Refinement, the derived Spec and its Task, opened both directions of a Spec
dependency, and followed breadcrumbs and references back to the Story. The
installed v0.4.3 and the earlier R5 wheel both reproduced the covered lineage
dialog. The matrix records the layering and focus correction required to make
the existing links reachable. The four installed browser tests passed, and the
five graph source tables stayed unchanged through those tests.
[Cross-reference evidence](inventory/r5-cross-reference-verification.json).

A18, A19 and A89 passed. The paired Chromium runs created global and
inline Guidelines, set a default for new boards and published a revision.
Explicit adoption advanced one board to version 1.0.1, with its inline
rule still first. The new board retained the default at version 1.0.0.
Both runtimes retained exact revision content and the catalog retirement
record after restart. The pinned release returned HTTP 409 on removal of
an inherited binding and displayed a success notice. Lite returned HTTP
204 and appended an unlink revision with the original pin and template
provenance. The panel now reports a failed request as an error.

An assigned Lite agent read the effective context in binding order with
one item per page. Each resolved content digest matched REST. An
unassigned agent could not read the board context. The context and binding
history matched after restart. Focused suites passed 74 pinned backend,
78 Lite backend and 85 frontend tests. Two Chromium cases passed on each
runtime.
[Paired Guidelines verification](inventory/r5-guidelines-parity-verification.json).

The A1-13 revision checkpoint keeps legacy guideline metric definitions
available for inspection and omits authoring controls from the editor.
The closed REST patch accepts title, content and tags. Attempts to write
metric definitions return HTTP 400. The native SQLite test covers a
rejected patch, title-only publication, unchanged metrics and original
revision after reconnection, and exact idempotent replay. The focused
suites passed 59 backend and 26 frontend tests. The installed wheel served
the rebuilt SPA, advertised the closed schema and passed the REST
rejection, revision creation and replay probes.
[Guideline revision evidence](inventory/r5-a1-guideline-revision-verification.json).

The v3 import checkpoint rejects packages with custom metric definitions
before the unit of work opens. Exports retain the original schema.
Context-only imports preserve local definitions on a same-ID update and
retain the original immutable revision. The SQLite test verifies mixed
package rejection, dry-run, append and readback after reconnection. The
focused suites passed 61 backend and 42 frontend tests. The installed wheel
served the SPA and verified the split schemas, rejection of a legacy
package, an effect-free dry-run and text import.
[Guideline import evidence](inventory/r5-a1-guideline-import-verification.json).

The A1-13 board checkpoint makes effective legacy thresholds read-only.
The preview inherits overrides for keys in the target revision, and
adoption rejects an unconsumed receipt that would change those values.
Committed historical receipts still replay exactly after SQLite
reconnection. The focused suites passed 118 backend and 83 frontend
tests, including native assessment and binding persistence. The browser
comparison verified the two affected dialogs against the pinned
Community release. In Lite, an operator published a text
revision, previewed and adopted it, and retained a legacy limit of 76
while changing the native confidence setting to 81. The installed wheel
rejected explicit threshold maps and returned the same definitions in
the old and new revisions. A90 passed at this checkpoint.
[Guideline board adoption evidence](inventory/r5-a1-guideline-overrides-verification.json).

The A1-10 architecture checkpoint adds Mermaid source authoring to REST,
Lite MCP and the native Resources tab. The installed wheel started without
Node on PATH. The browser created a diagram, rendered the source in a
sandboxed frame, saved an edited revision and displayed a syntax error on a
later draft. A malformed save returned HTTP 422 while both saved sources and
the current content hash remained available. The native design snapshot
retains exact source for new Mermaid revisions. REST also deleted a
disposable Mermaid resource and reloaded an Excalidraw scene. The focused
suites passed 42 backend and 60 frontend tests. A24, A85 and A86 passed at
this checkpoint.
[Architecture Mermaid evidence](inventory/r5-a1-mermaid-verification.json).
[Installed REST and MCP schema diff](inventory/r5-mermaid-schema-diff.json).

The installed regression suite caught a stale checksum in the updated
`project-resources` guide. The corrected wheel returns version 4 within the
original 768-byte budget. All eight packaged guides passed their manifest
checks. The four operational-resource tests and the guide fallback
regression passed.

The A1-11 lineage checkpoint passed A09–A14 and A87 on the tagged
Community UI and the installed Lite wheel. Three browser cases on each
runtime exercised both graph modes, all 14 expected arrows in the overlay,
dependency order, linked Bug details, source paths, minimap, status, zoom,
pan, fullscreen, keyboard focus and the typed cycle warning. The browser
sent no mutation requests from graph opening through the linked Bug detail.
The five graph source tables were unchanged. The focused backend suites
passed 54 cases on the tag and 59 in R5. The 29 focused Lite frontend tests
also passed. The R5 backend suite includes native
`pulse_relation_save` persistence and the reciprocal-write cycle guard.
The mobile fullscreen header overlap is visible in both builds.
[Native lineage evidence](inventory/r5-a1-lineage-verification.json).

The A1-09 and A1-14 checkpoint exercised the native Design System catalog
and HTML mockup flow on the tagged server and the installed wheel. Both
retained the pinned v1 after the catalog advanced to v2. Relinking adopted
v2. The blocking gate rejected a v1 mockup without advancing the Spec.
The v2 mockup kept its design reference through editing and effective
resource lookup. Its mobile and desktop previews displayed the authored
token color. The tested script and event-handler markup was removed from
the preview and from the native REST edit.

The installed wheel corrected the inherited editor behavior for a record
with both prose and structured tokens. The revised payload survived a full
REST readback. An assigned agent's `pulse_read` context matched the active
v2 pin and gate. Three tagged backend tests, four Lite backend tests and
39 focused Lite frontend tests passed. The paired REST probe also
verified Story and Ideation associations. A20, A21, A25 and A91 passed.
[Design System and mockup evidence](inventory/r5-a1-design-resources-verification.json).

The A88 follow-up found an upstream loss of mockup ancestry on collection
edits. Adding a mockup in Refinement discarded lineage metadata on the
existing copy. The corrected wheel retained the original root through
native Ideation, Refinement, Spec and Card operations. The Card remained
read-only in the UI and rejected both direct patch routes with HTTP 409.
Its snapshot stayed unchanged after editing the Spec collection. Both
storage observations used read-only connections to disposable SQLite
files. The upstream characterization and all three installed browser
cases passed their respective expectations. Twenty focused backend
tests passed. A88 passed in the corrected wheel.
[Mockup ancestry evidence](inventory/r5-a1-mockup-ancestry-verification.json).

The corrected distribution passed A33–A38, A40–A43, A65 and A67. The offline
install used one wheel in an external virtual environment. One CLI process
served the SPA, REST and MCP with Node absent from PATH. Startup, restart
and startup from a restored copy retained both board identifiers and the
same public contract. The CLI refused the incompatible fixture without
changing it. The full backup verified 1,681 files and included the upload
fixture. The live catalog advertised exactly nineteen tools and eight
resources. All advertised tool schemas matched the repository, and
Draft 2020-12 validation passed all 39 schema files. All 19 valid
inputs and 19 error outputs were accepted. All 19 invalid inputs were
rejected. The focused resource and transport suite passed nine tests.
[Installed wheel and contract evidence](inventory/lite-ancestry-wheel-verification.json).

The installed Lite listener passed the read probe with a key carrying a
legacy board-read denial. Both listeners used their default loopback binds on
initial startup, restart and startup from a restored copy. The HTTP regression
covers missing credentials, missing board assignments and cross-realm
requests. The focused run passed 28 cases. Its project fixture resolved the
human's test permissions through the inherited agent lookup, then passed
along with the discovery workflow after binding the test owner to the board.
[Installed MCP checkpoint](inventory/lite-local-mcp-access-verification.json).

The local operator now gets board authority from the edition identity and
board membership. The updated wheel created and recovered a Story Topic
after seeding agent permissions that denied topic creation. The existing
capability response schema continues to serve the UI. The project and
board-access regressions passed alongside 79 targeted frontend tests. The
broader run passed 99 cases. Eight SQL query-count assertions reproduced with
the same observed counts at the previous R5 commit and in the pinned v0.4.3
Python baseline. The baseline control used a fresh store and verified the
Python source and test blobs against the tags. These eight assertions remain
failing in the validation environment. The paired browser run observed HTTP
503 on board graph activation in both versions before the Lite fixes below.
[Local access evidence](inventory/lite-local-operator-verification.json).
[Readiness control](inventory/lite-readiness-baseline-control.json).

A fresh Lite installation now initializes the starter Board's native
graph. The wheel verifies HTTP 200 for activation and the graph read
after the first serve, restart and restoration of a full backup. An
injected failure before the graph bootstrap leaves one Board, one agent
and a pending initialization record. The next serve initializes that
same Board and clears the record. Twenty Playwright cases passed in the
installed candidate, including the graph's rendered empty state on
desktop and mobile. This verifies the starter Board path. Native reads
and recovery for the remaining graph cases require further evidence.
[Starter graph evidence](inventory/lite-starter-graph-verification.json).

Projects created through `pulse_project_save` now initialize a native Board
graph before returning success. An injected transient failure left one
project and one replay receipt. After restarting the installed wheel,
resubmitting the same request initialized that project's graph, preserved
the receipt, and cleared the pending record. The full installed smoke
activated and read both Board graphs through REST on the initial launch,
restart, and launch from a restored backup. Thirty-three focused native
tests passed, including rollback and concurrent replay.
[Project graph evidence](inventory/lite-project-graph-verification.json).

| Scope | Evidence | Result |
|---|---|---|
| A01 | Both tag objects, commit IDs and tree hashes resolved from the upstream repositories | Pass |
| A02–A05 | Git file census, runtime MCP and REST inventories, TypeScript AST census, board settings and gate contract census, change matrix and crosswalk | Partial. Complete behavioral inventory and evidence of the applied delta remain pending. |
| A06–A32 | Build, upstream suites, [paired visual verification](inventory/visual-comparison.json), REST lineage and knowledge checks | Core navigation and selected behaviors verified. Remaining views and entity workflows require coverage. |
| A33–A40 | [Installed wheel and recovery](inventory/lite-ancestry-wheel-verification.json), [offline recovery checkpoint](inventory/offline-backup-wheel-smoke.json), [SQLite writer transactions](tests/test_relational_schema_transaction.py), [contention and recovery](tests/test_mcp_sqlite_contention_outcome.py) | All eight passed. The CLI initialized, restarted and restored outside the checkout. A39 passed the isolated 40-case SQLite, revision and lock run. |
| A41–A47 | [Installed listener](inventory/lite-ancestry-wheel-verification.json), 19 inputs and outputs, [Lite protocol tests](tests/test_lite_mcp_host.py), [Spec dependency persistence](tests/test_skm_spec_dependency_persistence.py), [Spec authoring](tests/test_lite_mcp_specs.py), [Spec child authoring](tests/test_lite_mcp_spec_children.py), [discovery authoring](tests/test_lite_mcp_discovery.py), [native conversations](tests/test_lite_mcp_messages.py), [Card authoring](tests/test_lite_mcp_cards.py), [Knowledge search and proposals](tests/test_lite_mcp_knowledge.py), [retirement](tests/test_lite_mcp_retire.py), [project administration](tests/test_lite_mcp_projects.py), [resource authoring](tests/test_lite_mcp_resources.py), crosswalk and schema diffs | A41–A43 passed. The smoke checked the advertised schemas and authenticated a native project read on all three launches. Field-level preservation coverage remains in progress. |
| A48–A58 | Reviewer and Q&A policy, REST Ideation, Refinement and Spec reopen paths, [progress](tests/test_lite_mcp_progress.py), [corrective Bugs](tests/test_lite_mcp_corrections.py) and [native completion](tests/test_lite_completion.py) | The isolated host verifies atomic report and guide, shared scenarios and corrective Bugs. REST verifies scope extension in the active Spec edition and completion from current results. The tests include advisory and blocking boards, stale results and unassigned criteria. Final release acceptance remains pending. |
| A59–A65 | [Desktop and mobile Playwright comparison](UI_PRESERVATION_REPORT.md), restart and external wheel evidence | Twenty paired cases passed on each server. Full visual and interaction coverage remains pending. |
| A66 | [Installed SQLite refusal and verified copy chain](inventory/r5-installed-sqlite-preservation.json) | Pass. The disposable baseline database and its home stayed byte-for-byte and structurally unchanged. |
| A67–A68 | [External wheel installation](inventory/lite-ancestry-wheel-verification.json), test evidence and preservation coverage | A67 passed. Release-wide test coverage remains pending under A68. |

A06 passed. The stage router and five main panels match the pinned source.
The installed comparison opens each panel on desktop and mobile, and the
populated CRUD and Kanban tests exercise the retained controls and records.
A22 passed. Both layouts expose the same 24 Help topics, and About retains the
original name, attribution, source link and license notices.
[Paired installed evidence](inventory/r5-help-about-stage-parity.json).

The Knowledge Graph visual runs now require a successful graph response and
the loaded empty state on both installations. The tagged `init` command
prepared the disposable Board graph before `serve`. The Lite `serve` command
performed first-boot preparation. The focused activation, REST adapter and
frontend suites passed 119 cases. Cold Graph readiness and the observed 503
are recorded with separate latency and status evidence.
[Installed Graph verification](inventory/r5-kg-cold-visual-verification.json).

The source change matrix and coverage file track DEFAULT KEEP. A row with
empty evidence records a pending verification. The stock baseline Vitest run
reported 3 failures and 3,102 passes. At the R5 collection checkpoint, Pytest
discovered 15,674 Core and 7,752 Community tests. Collection does not establish
passing behavior across those suites.

The complete R5 Vitest run passed 3,101 cases and failed the frontend credential
gate on a vendored Lodash literal in the generated Mermaid preview. The
focused rerun passed three cases after matching the exact vendor literal only
in that bundle. The gate still flags standalone matching values in the same
file. The complete rerun passed 3,103 tests across the same 307 files.
[Frontend reconciliation evidence](inventory/r5-frontend-vitest-reconciliation.json).

A new paired Vitest run used Node 24.15.0, the same locked dependencies,
two workers per run and a 15-second test timeout. The pinned Community
tag passed all 3,105 tests across 305 files. R5 passed all 3,111 tests
across 307 files, including each of the 305 files exercised on the tag.
The three earlier tag failures did not recur. The case-name comparison
records 3,068 shared names, 37 tag-only records and 43 Lite-only records.
The 37 tag-only records occur in 12 test files classified MODIFY.
[Paired Vitest results by file](inventory/r5-frontend-v043-paired-results.json).

A paired Chromium run exercised 25 browser cases per edition from 11 pinned
files. The tag passed 12 and R5 passed 18. The seven canvas cases and the
responsive KG Health flow passed on both. The R5 lineage case and five
persisted-readiness cases passed with their previously updated fixtures.

Three onboarding assertions failed in both editions. The repaired test
checks the accessible heading and announcement separately, reaches slide
four before activating Get started, and waits for initial focus before
pressing Escape. All seven onboarding cases passed on the R5 tree and on
the pinned frontend with only that test file overlaid.

The three remaining nonpassing files in this pair cover the mocked
Kanban readiness indicator and two imported historical views. The tag
exhibited the same four failing cases. The separate native Delivery
canvas attempt also failed its two browser assertions. The inventory now
links evidence for 313 of 330 pinned frontend test files.
[Browser outcomes, source identities and remaining files](inventory/r5-paired-playwright-results.json).

The repaired Delivery browser scenario uses the persisted Board and Card
projections and the native evidence navigation. Three controls on the tag
reproduced invalid metric markup, keyboard-inaccessible overflow and lost
focus after Escape. In R5 the Task panel passed the scoped axe scans, the
requirement matrix scrolled with ArrowRight, and closing the modal restored
focus to the Kanban shortcut. The test also verified that Board projection
reads paused while the Card modal was open, with independent metrics for
the Task, Spec and Test Card.

The scenario passed against the built wheel and the source. All 98 focused
frontend unit cases passed. A62 remains partial.
[Delivery accessibility and release evidence](inventory/r5-delivery-accessibility-verification.json).

The native Delivery canvas passed two Chromium scenarios against the installed
Lite wheel's HTTP backend and the Community frontend served by Vite. REST
and native MCP returned the same persisted readiness projection before and
after the Card association. The native Card route appended one signed proof
record and returned the same record on replay. The Card history showed the
association. The projection advanced from revision 26 to 27. At both
revisions, 3 of 7 applicable obligations were verified and the Spec gate
was blocked. All 37
supporting transport, readiness and verification tests passed in the installed
backend environment.
[Native Delivery canvas verification](inventory/r5-native-delivery-canvas-verification.json).

The same Delivery contract passed in Chromium against the complete SPA
served by the single installed Lite wheel. The served JavaScript entry point
matched the wheel byte for byte. Coverage exposed separate implementation and
verification progress to Chromium's accessibility tree, each at 42% with
3 of 7 applicable obligations. A native REST association appended one
record under the local operator and replay returned the same record. The
Test Card history showed the proof after reload. The persisted projection
advanced from revision 27 to 28, with four verification gaps and a blocked
Spec gate. Four earlier records and the source fixture hash were preserved.
The SQLite-only fixture lacked a provisioned Board graph. Five package
artifact controls also passed.
[Installed native Delivery browser verification](inventory/r5-installed-native-delivery-browser-verification.json).

The paired Chromium run against the exact Community and Core tags and the
installed Lite wheel archived and restored a Spec and its linked Card in
one operation each. The Spec advanced from revision 2 to 3 on archive and
4 on restore. The native history endpoints returned the original entries
while both entities were archived. Activity displayed the retained field
changes after restore. Both SQLite copies retained the original revision
and authorship after shutdown. All 32 supporting storage and retired
graph event tests passed.

The dedicated imported Archives and Historical context views are
`NOT_IN_BASELINE`. The checked executable sources, served OpenAPI
descriptions and SQLite schemas agree with the three earlier browser
failures. Four requests covering both expected route families returned
404 in each edition. The imported test files and documentation remain
in the inventory and have evidence for this baseline diagnosis.
[Native Activity and historical fixture evidence](inventory/r5-native-activity-preservation.json).

The shipped Board graph passed seven Chromium scenarios on each of the
exact upstream tag pair and the installed Lite wheel. The native empty
Board returned HTTP 200 with zero nodes and edges in each disposable home.
Controlled responses at the graph read endpoint exercised relevance and
edge filters, retry after a failed fetch, node-limit refetch and append
with cursor overlap and deduplication. The two architecture visual
registry cases passed against the original light and dark snapshots in
each edition. The paired source suites passed the same 305 component
and live event hook cases per edition.
[Board graph and visual registry evidence](inventory/r5-graph-browser-and-registry-verification.json).

The packaged Sigma canvas passed seven more browser cases in each edition.
Real pointer input exercised selection, neighbor dimming, a click on the
canvas background, the full detail panel, delayed hover and inline preview.
The native event consumer processed a controlled commit frame and refetched
the graph within the two-second assertion. Apply returned the sync
indicator to Live. The light and dark WebGL captures each passed against
new references captured on the pinned Community build. The comparison
used the original 1% limit and a fixed number of real layout iterations.
[Sigma interactions and visual evidence](inventory/r5-sigma-interactions-and-snapshots.json).

The three root frontend test files passed six Chromium cases in both editions.
The cases cover the five Board stages, graph menu and Escape navigation,
English Help and alignment, and a persisted Spec and Card projected by the
native consolidation worker. The graph REST response preserved both source
references and the Card-to-Spec `belongs_to` edge. The browser displayed the
same entities in the native accessible node list. The old historical
consolidation start, cancel and progress routes are recorded as
`NOT_IN_BASELINE` using the pinned source, OpenAPI and a progress request.
The inventory links functional evidence to 328 of 330 pinned frontend test
files and a baseline diagnosis to the other two. A92 remains open.
[Paired root frontend evidence](inventory/r5-root-frontend-verification.json).

The broad Core run on the earlier R5 worktree reported 15,082 passes, 500
failures, 76 errors, 19 skips and two deselections. It used `not e2e and not
stress`. The summary includes retained tests that still targeted the old
checkout layout. The Core and Community suites still require verification
against the final candidate.
[Broad Core result](inventory/r5-core-broad-regression.json).

The broad Community run on the earlier R5 worktree reported 7,438 passes,
266 failures, 117 errors, three skips and 14 deselections. It used the same
marker filter. Sixty installed launcher cases ran without a console script,
and several graph-backed Learning cases could not import a relocated test
helper. The branch advanced during the run. The results identify failures for
retesting on a fixed candidate.
The focused rerun passed all 93 retired CLI tests, including 60 invocations
of the launcher installed from the current wheel. Two graph-backed Learning
tests also passed with the relocated Core helper in the current layout.
[Broad Community result](inventory/r5-community-broad-regression.json).

The frozen Core run and all 33 Community groups contributed 23,671
JUnit records. The index verified the recorded digests and matched
23,475 records to 14,651 pinned declarations by module, class and test
name. It retains failure, error and skip counts. Each linked declaration
has only passing records in its selected run and the same Git test-file
blob at the R5 comparison commit `d45a0e66`.

| Frozen suite | Pinned declarations | Declarations observed | Evidence linked |
|---|---:|---:|---:|
| Core | 10,196 | 10,177 | 9,427 |
| Community | 4,567 | 4,474 | 4,073 |

The index adds evidence to 12,874 previously unlinked matrix rows.
The 196 unmatched JUnit records remain in the run totals. The covered
records establish execution on the checkpoint commits and marker
selections recorded in the index. A03 and A68 remain partial. A92
remains pending.
[Run provenance](inventory/r5-retained-pytest-execution.json),
[declaration results](inventory/r5-retained-pytest-results.csv) and
[index generator](scripts/index_retained_pytest_results.py).

### Current source recheck for retained Python tests

The recheck passed 180 Core and 119 Community parameter variants across
183 pinned declarations in 16 files. Four startup selectors already had
authorized M12 replacements. The first Community collection reported
those selectors as absent. All four replacement tests passed separately.

Across the two retained Pytest indexes, 13,204 declarations now have a
passing observation on the current Git test file, up from 13,021.
Another 1,169 have passing observations only on older test files, 290
have observations without an all-passing result, and 100 have no
observation in these indexes. Frozen standard, opt-in, standalone and
runtime qualification have their own evidence.

Replaying the test-file comparison moved 18 older rechecks to historical
references. The verifier checks the recorded comparison commits and the
current Git blobs. A03 and A68 remain partial, and A92 remains pending.
[Recheck results and provenance](inventory/r5-retained-pytest-rechecks.json).
[Current test-source census](inventory/r5-current-inventory-consistency.json).

The next four recheck groups covered graph recovery and health, workflow
queues, code traceability, Core transport boundaries, and Community
projection and read paths. All 630 variants passed across 499 declarations
in 18 files. The current-source count rose from 13,204 to 13,703.

The first transport run failed because another test had created a more
recent Spec on the shared Board. The assertion treated that row as the
fixture Spec. The test now requires the fixture ID and checks its fields
and edition. The same 193 transport variants passed on replay. The
original failed run remains recorded with its JUnit and log hashes.
[Grouped source recheck and replay](inventory/r5-retained-pytest-rechecks.json).

The remaining Core recheck passed 907 variants across 632 pinned
declarations. It covered 631 selectors with passing observations only on
older source, plus one additional declaration in the edited port test file.
The subprocess isolation test now derives the import root from the relocated
Core module and keeps the original forbidden-import assertions. The Windows
runner was guarded against re-execution in spawned children, and the scheduler
test passed with the Lite distribution metadata available. Superseded
observations retain their original run attribution and JUnit totals.

The Core index now has 9,927 declarations with an all-passing observation
on the current test-file blob. Its one remaining historical-only selector
has an authorized M03/R02 replacement for Spec Q&A with the stored allow
flag. That replacement passed a separate source recheck.
[Core recheck, superseded observations and replacement](inventory/r5-retained-pytest-rechecks.json).

The remaining Community recheck passed all 105 variants across 38 pinned
declarations. The first run passed 100 variants and recorded five setup
errors that required an explicit Grafx wheel. The installed replay supplied
the wheel pinned by `uv.lock`, verified its hash and the fresh Lite
installation, and passed all seven selected variants over the installed
runtime and its release harness. The recovery check verified the 19 public
MCP tools and their schemas, and the separate resource check verified all
eight resources against the frozen manifest. The index retains the setup
errors and all 18 older Community recheck observations.

The two retained Pytest indexes now contain all-passing observations on
the current test files for 14,373 declarations. One historical-only
selector has the authorized Spec Q&A replacement described above. Another
289 declarations lack an all-passing observation in these two indexes and
100 have no observation here. Other qualification reports have separate
evidence. A03 and A68 remain partial, and A92 remains pending.
[Community recheck and installed provenance](inventory/r5-retained-pytest-rechecks.json).
[Current test-source census](inventory/r5-current-inventory-consistency.json).

Three source rechecks passed all 377 collected cases across 247 previously
unlinked declarations. They exercised Spec dependencies and coverage, scenario
lifecycle, checklist and decision persistence, delivery readiness, and native
Spec and Ideation writes. The Core write recheck used a valid planning manifest
and idempotency key in the cross-board rejection fixture. The two checklist
projection cases granted the native read permission, and the omission case
verified the projection with that permission absent. The index matched each
collected parameter variant to its JUnit record and verified the executed test
source against Git. This checkpoint left 519 test declarations without an
evidence link.
[Recheck provenance](inventory/r5-retained-pytest-rechecks.json) and
[declaration results](inventory/r5-retained-pytest-rechecks.csv).

Three further rechecks passed 245 cases across 177 declarations. They covered
cognitive readiness, Core lifecycle and Bug evaluation, Grafx projection
reconciliation, semantic Guidelines persistence, delivery evidence and
currentness, batch delivery, and MCP hosting and transport. The R02
semantic assessment replacement passed all four combinations of assessor
identity and confidence. At the configured minimum, both identities retain
attribution and idempotent replay. Below the minimum, both were refused
without a persisted assessment, metric, finding or event. The inventory
now has 341 test declarations without an evidence link. A03 and A68 remain
partial, and A92 remains pending.
[Recheck results](inventory/r5-retained-pytest-rechecks.csv) and
[authorized replacement](inventory/r5-retained-test-replacements.json).

The recovery and projection recheck passed 59 Community cases. The Core
graph and writer recheck passed 19 cases. Five additional Core cases carry
the pinned skip for filesystem behavior delegated to the Community
WriteLockPort. The corresponding Community adapter suite passed all
12 cases, including the manifest, stale-primary CAS, recovery lock
serialization, manual intervention and concurrent recovery checks.
This adds evidence to 60 pinned declarations and leaves 279 without
an evidence link.
[Recheck results](inventory/r5-retained-pytest-rechecks.csv) and
[filesystem adapter verification](inventory/r5-retained-writer-adapter-verification.json).

The transition and persistence selections passed all 49 cases across 38
pinned declarations. The initial Core selection exposed seven stale
fixture assumptions. The corrected fixtures preserve the pinned Spec
validation inputs, Card entry state and scenario permissions. All 54
cases in the touched Core suites passed, as did six current publication
and evidence integration cases. The two A1-10 architecture format
regressions passed with the authoring schema for Mermaid and Excalidraw.

The rechecks add evidence for 40 pinned tests. The inventory now has 239
test declarations without an evidence link.
[Recheck results](inventory/r5-retained-pytest-rechecks.csv) and
[pinned contract and format evidence](inventory/r5-retained-test-replacements.json).

The adapter and recovery selection passed 30 cases and linked 25 pinned
declarations. All 46 cases for advisory reviewer separation passed. The
reviewer evidence binds five revised scenarios to the R02 contract for
attribution, conflict notices and invalid-history rejection.

The monorepo runner executed 37 pinned source acceptance methods
with isolated native and frontend subprocesses. 35 passed. Each passing
method links to the child commands and reports it used. The runner
enumerates 58 source methods and one opt-in installed journey. The inventory
now has 174 pinned test declarations without a passing evidence link.
[Recheck results](inventory/r5-retained-pytest-rechecks.csv),
[reviewer evidence](inventory/r5-retained-test-replacements.json) and
[pinned acceptance execution](inventory/r5-pinned-acceptance-execution.json).

The first delivery authority replay could not collect the retired
Community-only dependency test. Its registered M01/R07 replacement and
both subsequent worker upgrade and restart cases passed in a separate
selection. The runner now records the explicit single-distribution
selector and retains the rest of the scenario. The combined Community
planning census reached 96 cases before its 300-second process timeout.
The runner allows 600 seconds for that same selection. Full scenario
results are linked in the execution report. On the bounded retries, delivery authority passed and planning census passed.
The delivery replay selected the existing M01/R07 dependency test and ran
both worker upgrade and restart cases. The planning replay used the full
original selection with the documented 600-second process limit.

The latest delivery, relational ownership, worker and credential
handoff selection passed 37 cases. The retained Q&A recheck passed four
cases. Together the selections added direct evidence for 35 pinned
declarations. The inventory has 137 pinned test declarations without
passing evidence.
[Execution results](inventory/r5-pinned-acceptance-execution.json) and
[direct recheck results](inventory/r5-retained-pytest-rechecks.csv).

The inventory verifier now replays scenario selections and requires a
passing run for every corresponding coverage link. Five negative
controls rejected a missing outcome, an inflated count, a link without
its passing run and two attempts to treat the installed opt-in method as
source acceptance.

The Board policy tests verified same-actor Q&A on the four native entity
surfaces and on the public MCP path. REST retained Board isolation. The
reviewer tests retained the historical setting and actor attribution
while applying advisory conflict notices. All 24 Core governance cases,
two public authoring cases and 46 reviewer cases passed. The two Board
settings link to these effects and to the saved-value restart evidence.
Aggregate A16 remains partial.
[Board Q&A and reviewer policy evidence](inventory/r5-board-qa-policy-verification.json).

The three retained adapter-readiness cases passed. They verify the
inventory's adapter-key reconciliation, the marker paths to the retained
sources and the inventory module's separation from concrete adapters.
The test inventory now has 134 declarations without passing evidence.
[Adapter readiness recheck](inventory/r5-retained-pytest-rechecks.json).

The Community rebuild-boundary recheck passed 65 cases and linked ten
pinned declarations. The checks covered retired public surfaces and
preservation of existing rebuild data and active erasure behavior.
[Community recheck results](inventory/r5-retained-pytest-rechecks.json).

The protocol, verification authority, coverage and requirement verification
batches exercised the remaining 21 pinned source methods. Twenty passed.
The verified-copy and format-admission scenario reached its 300-second
process limit during the native storage selection. The runner allows 600
seconds for that complete selection. So far, 57 of 58 pinned source methods
have passing evidence at that checkpoint. The bounded retry then passed all
70 storage and schema-admission cases. All 58 pinned source methods now
have passing evidence. The installed My Board journey remains separate.
The existing operator fixture refers to the November 7 Community runtime.
That process has ended and its run directory already exists.
[Pinned acceptance execution](inventory/r5-pinned-acceptance-execution.json).

The unified 0.4.3 wheel installed in a fresh Windows environment from 122
hash-pinned runtime wheels with the index and cache disabled. The audit
accepted the built metadata and rejected the copy that declared asyncpg.
The Core import check fenced the Lite runtime. The installed console and
server exercised initialization, UI, REST, 19 MCP tools, eight MCP
resources, restart and backup restoration. The pinned Community fixture
already excluded the retired reset command. The M01/R07 matrix records
all eight artifact replays. The inventory has 96 pinned test declarations
without passing evidence.
[Offline installation and artifact qualification](inventory/r5-unified-offline-install-verification.json).

The follow-up Community run passed 47 cases after restoring the default
cleanup policy in its disposable fixture. The Core selection passed four
cases and reported the pinned skip for corrupt global storage. The
inherited Q&A assertion also failed on the two exact tags. Both runtimes
copy the open question and the two answered questions. The corrected
characterization checks all three rows and distinguishes the two answer
timestamps from the pending row. The five cases in that module passed on
both editions. The product propagation is unchanged and its Git module
matches the pinned source after namespace relocation. The inventory has
80 pinned test declarations without passing evidence.
[Native test results](inventory/r5-retained-pytest-rechecks.json) and
[paired Q&A characterization](inventory/r5-retained-test-replacements.json).

The Community release and configuration recheck passed 13 cases for the
bundled About version, the negative scenario type and Help, packaging
identity and its provider override, CORS and CLI help. It linked eight
additional pinned declarations. The inventory has 72 test declarations
without passing evidence.
[Release and configuration recheck](inventory/r5-retained-pytest-rechecks.json).

The paired Flow Health verification used the original Board settings
editor on both installed editions. The same pending Card inherited the
24-hour threshold when only Backlog had an override. A 3-hour Pending
override changed the native result to stale at the same observation time.
An outdated policy revision returned HTTP 409. The saved settings and
result survived restart. Restoring the default policy returned the same
Card to healthy. The SQLite readback confirmed the nested Board policy.
All 30 selected native cases passed on the tags and on Lite.

The five desktop and mobile screenshot pairs match pixel for pixel.
Four additional declarations are bound to the tagged editor capture.
The source audit on the tested Lite tree classified all 63 modifications
and six additions across the retained 736 original frontend paths.
[Flow Health policy evidence](inventory/r5-flow-health-policy-verification.json).

The pinned source comparison records a digest for each of the 740 KEEP
declarations in 28 changed frontend modules. It adds the first evidence
link for 739 entries. CI replays the comparison against the pinned and
candidate Git blobs and checks the links against the inventory. This
evidence covers declaration syntax, export sources and binding kinds.
The desktop and mobile comparisons and functional scenarios continue to
provide rendered and behavioral evidence.
[UI declaration proof](inventory/r5-ui-declaration-source-evidence.json).

The Community architecture adoption and knowledge propagation selection
passed 20 cases across eight pinned declarations. It verified the saved
selection for classification, coverage and Card context, exact exclusion
of unknown selections, reference and snapshot timing, explicit drop and
unavailable-source behavior. The inventory now has 64 pinned test
declarations without passing evidence.
[Architecture and knowledge recheck](inventory/r5-retained-pytest-rechecks.json).

The installed framework replay exercised the eight GET and HEAD methods
for Swagger UI, its OAuth redirect, ReDoc and OpenAPI in both editions.
The replay used the FastAPI, Starlette and HTTPX versions pinned in both
locks. Each method returned HTTP 200. HEAD preserved the response metadata
and returned an empty body. OpenAPI and the documentation targets matched
the assembled application in each edition. The inventory now links
evidence to every registered REST method. Across all inventories, 707
entries still lack an evidence link.
[Installed REST contract](inventory/r5-a92-installed-rest-contract.json).

The packaged diagram audit followed the JavaScript import graph from the
HTML entrypoint in both editions. All 27 inventoried diagram modules
were reachable. Five matched byte for byte, and the other 22 matched
after substituting only their regenerated import paths. Each installed
ASGI app served the expected frontend payload for every entry in its
manifest, 78 on the tagged Community release and 79 on Lite.
[Packaged diagram evidence](inventory/r5-packaged-diagram-resources.json).

The paired reviewer-currentness suites each passed six cases. The retained
race fixture reloads a policy committed after the initial Board read and
uses it for the persisted decision. The tagged fixture enforces reviewer
separation. The authorized Lite replay persists the advisory warning
and rejection together. Stale subject versions and required Task validation
still have passing cases in both editions. The inventory has 63
pinned test declarations and 683 total entries awaiting evidence links.
[Paired reviewer replay](inventory/r5-retained-test-replacements.json).

The Community lifecycle and projection recheck passed all 16 variants
under the six retained declarations. The run covered decision projection,
rebuild ownership, Spec execution, partial failures and authenticated
verification. The inventory has 57 pinned test declarations and 677
total entries awaiting evidence links.
[Lifecycle and projection recheck](inventory/r5-retained-pytest-rechecks.json).

The pinned Core and Lite each passed 11 paired admission checks. Lite accepts
Refinement ambiguity and external Spec Requirement Lint in Review and
Approved. Draft, Done, missing write authority and an invalid lint origin
still receive typed denials. The 31 lifecycle and transport variants passed,
including Spec promotion with and without the configured quality gate.

The legacy `~/.okto-pulse` graph default now resolves under the selected data
home. The offline wheel installation verified that rule alongside an explicit
graph directory, the 22 native documentation digests, and the public catalog
of 19 tools and eight resources. The package probe used the locked test
environment for dependencies and ran outside the source checkout.

Six retained declarations passed their direct rechecks, including the F16
closure, offline Community preservation, Graph settings, resource digest
integrity and Grafx source resolution. The Grafx test used the local source
checkout with an explicit path. The inventory has 52 pinned test declarations
and 662 total entries awaiting evidence links.
[Review, validation and settings evidence](inventory/r5-review-validation-and-settings-verification.json).

The recovery deadline test reproduced on the tagged Community release.
Windows returned the same clock value at two consecutive reads, so the
representable request interval was fractionally greater than 0.05 seconds.
Both recovery cases passed when the assertion used the request's absolute
deadline. All 12 materialization guard variants passed.

Guideline import and export still require authority before accessing
persistence. A caller with write authority receives a typed denial for
custom metric definitions. Five focused Guideline cases passed, including
preservation of stored definitions when importing text under the same
identity. The opt-in PostgreSQL case verified repeatable read before the
first query against a temporary server, which was removed afterward.

The installed catalog replay read all 54 internal resources in each edition
and bound 52 resource bodies to their Git files. Eleven of those bindings
fill previously open resource inventory rows. The Lite public host listed
19 tools and eight guides and served each guide through both read paths.
Seven retained test rechecks and the per-axis Core conformance case passed.
The inventory has 46 pinned test declarations and 639 total entries
awaiting evidence links.
[Recovery, policy and catalog evidence](inventory/r5-retained-recovery-policy-and-catalog.json).

The installed Card comparison adds ten desktop and mobile screenshot pairs.
Both editions saved a comment, question and answer, exposed the linked Card
and Activity through REST, and supported keyboard tab selection and dismissal
on mobile. Four capture pairs match pixel for pixel. The Lite Tasks guide in
this package still describes a separate reviewer as mandatory, although the
Lite review policy allows the execution author to review under the Board rules.
[Card collaboration evidence](inventory/r5-card-collaboration-visual-verification.json).

The rebuilt Tasks guide explains that the operator can review their own work
under the Board policy. All 31 focused guided-help tests passed. The offline
wheel served all 79 frontend entries, including the corrected copy. The
source comparison preserved the three registry declarations outside the tour
configuration, and all 27 packaged diagram modules passed the asset comparison.
[Tasks guide and installed bundle evidence](inventory/r5-guided-help-policy-correction.json).

All five retained Evidence V2 integration tests passed with the native
reservation, receipt and currentness store. The rich Refinement creation
recheck also passed. A current failed result blocks Test Card completion in
blocking delivery mode. Advisory delivery permits completion after resource
checks and keeps the failure pending, with zero passed scenarios on the Card
and Spec. The Community test of scope completion over REST and MCP passed.
The inventory now has 43 pinned test declarations and 632 total entries
awaiting evidence links. The acceptance count remains 82 of 92.
[Evidence V2 and delivery policy](inventory/r5-evidence-v2-currentness-verification.json).





On the current candidate, collection selected 7,945 Community cases and
15,819 Core cases under the CI marker filter. The CI command now invokes
pytest as a Python module so packaging tests can import the repository's
scripts. Collection also used the locked versions of `psutil` and `tiktoken`
from the existing development extra.
[Candidate collection evidence](inventory/r5-retained-pytest-execution.json).

The first current Community run passed 287 cases before the fail-fast stop.
The failing assertion compared the architecture documentation with the
executable import audit. The documentation now records 1,613 public
Community-to-Core imports and zero private reach-ins. All 27 selected
documentation and boundary cases passed after the correction. The full
Community run was restarted from the corrected checkout. A68 remains partial.
[Community execution and retest evidence](inventory/r5-retained-pytest-execution.json).

The second Community run passed the corrected boundary assertion and
reached 320 passes before a recovery child missed the 20-second event
deadline. Its marker was present 27.522 seconds after the primary lock
was written. A separate probe measured 10.454 seconds to enter the child
target and 4 milliseconds from entry to the marker. The native recovery
then cleared the marker under the kernel mutex. The same test and two
adjacent mutex cases passed in a focused run with the original deadlines.
[Recovery timing and focused results](inventory/r5-retained-pytest-execution.json).

The first Core run on the detached candidate stopped during collection when
the adapter readiness test inferred the paired checkout from the original
package depth. Resolving the actual roots exposed the same layout assumption
in the deferred provider marker scan. The scan now finds the relocated Core
package and reports the original canonical marker paths. All 11 retained
adapter readiness cases passed, including provider coverage, ledger
self-exclusion and import isolation. The rebuilt wheel changed one runtime
module. All 1,486 installed members matched the archive. The installed gate
matched both explicit source layouts and refused approval for a missing
source path. The corrected detached Core run collected 15,819 selected cases
without collection errors and entered test execution.
[Core collection and focused results](inventory/r5-retained-pytest-execution.json).

The structured scenario fixture supplied old permission labels to the
internal Core handler. Both the tagged handler and the transplanted handler
check `spec.tests.create` before validating a scenario. The retest with that
permission passed all 12 structured cases and 20 scenario type cases through
the existing handler, with the original assertions.
[Structured scenario fixture evidence](inventory/r5-retained-pytest-execution.json).

The retained REST/MCP link fixture now supplies `card.link_to.scenario`,
the permission required by the original and transplanted internal handler.
The parity file passed all eight cases. Its assertions cover bidirectional
persistence and non-mutating errors for missing cards, missing scenarios,
wrong boards and saturated links.
[Scenario link transport evidence](inventory/r5-retained-pytest-execution.json).

The internal MCP architecture copy test now supplies the original
`card.copy_from_spec.architecture` permission. It reached the propagation
gate and verified the canonical rejection code and finding keys. All 11
cases in the retained propagation enforcement file passed.
[Propagation enforcement retest](inventory/r5-retained-pytest-execution.json).

The merged dependency audit now reads wheel metadata through the retained
validator. The MCP ownership gate reports the same blocking diagnostic and
source descriptor as the other consumers when metadata is ambiguous. The
corrected group passed 29 cases, skipped two and reported one wheel build
setup error. The F14 case passed on the isolated retry and produced the same
wheel hash as the direct build. The gate accepted that archive, its extracted
metadata file and the metadata directory. The separate checkout activation
case passed on an unchanged retest.
[Wheel boundary and checkout results](inventory/r5-retained-pytest-execution.json).

The four retained card Knowledge cases and the cognitive inventory case
passed in isolation on the same detached source as the broad run. Its
three card Knowledge failures and cognitive inventory failure remain
recorded for reconciliation with the complete run.
[Unchanged focused retests](inventory/r5-retained-pytest-execution.json).

The per-axis conformance suite now resolves sources from the Core package.
The original composition scan produced no findings or owner, the lifecycle,
Global Discovery and settings scans missed their sources, and the source-read
scan reported 27 adapter occurrences as Core findings. The corrected gates
use the relocated package and retain the tagged diagnostic paths. All 54
selected conformance, lifecycle and board source-reader cases passed. The
installed suite reported zero blocking axes and retained 25 deferred KG
findings under the original composition owner. The Global Discovery and
source-read scans each checked 900 Core files.
[Conformance source layout and focused results](inventory/r5-retained-pytest-execution.json).

The retained Decision fixture now exercises the verification rule implemented
in the tagged Core. Both editions blocked the plan while it was missing,
including with the legacy skip flags set, and accepted the same valid
requirement reference. The Bug and Knowledge fixtures now use the current
execution edges. The Bug guard blocked a Validation move with no regression
coverage. The Knowledge tests retained their commit-first and missing-refetch
assertions. All 15 selected Core cases passed.
[Decision, Bug and Knowledge retest evidence](inventory/r5-retained-pytest-execution.json).

Forty Core architecture and packaging cases passed after the tests and the
persistence gate were bound to the actual package layout. The gate checked
311 files in the offline wheel installation and blocked an explicit missing
source tree. The wheel verifier matched all 1,486 installed members and the
worker processor's resource. The Core MCP scan found 213 calls to the public
unit-of-work factory. The installed public MCP host listed 19 tools and
eight resources without opening a database.

The admission, worker and inbound groups passed 109 cases. The Card
execution tests exercise the direct start and keep the existing resume and
reopen checks. The collaboration test verifies both same-author and
independent replies on a completed Spec. The worker fixture preserves the
tagged Sprint membership distinction and blocks graph publishing when a
claim is lost after projection. The native Spec validation fixture verifies
the existing missing-Spec error with the required planning inputs. The
broad Core run and aggregate A68 qualification remain open.
[Core packaging, admission and installed wheel evidence](inventory/r5-retained-pytest-execution.json).

The tagged Core and installed Lite worker emitted the same three authored
Decision references and contents, including the revoked Decision. Adding a
Markdown section did not change the set, and Markdown alone emitted zero
Decisions. The retained projection tests now check these authored
references. All 11 projection and explicit supersedence tests passed.
The separate graph commit reproductions yielded the same durable replay
conflict and connectivity rejection on the pinned Core and the candidate.
[Paired Decision projection evidence](inventory/r5-retained-pytest-execution.json).

The retained graph commit tests now use the native SQLite ledger and pass
the deterministic worker's authored relationship sets to the graph. The
ledger and graph kept both Decision generations and their original contents.
Reprocessing the Spec kept the original child counts and emitted no
duplicates. All 16 cases in the deduplication and supersedence modules passed.
The derived-draft queue cases exercise the edition adapter and record an
explicit architecture scope and stable criterion ID. The Global Discovery
guide test reads the packaged resource. Seven cases passed in the draft
module and selected guide test.
[Graph commit and workflow retest evidence](inventory/r5-retained-pytest-execution.json).

The graph memory pressure reproduction put three 92.5% footprint samples
and the commit failure on the same clock tick. The correlator found zero
preceding samples. The corrected fixture records them three, two and one
seconds before the failure and confirms pressure through the production
proxy and recorder.

The five inbound digest failures matched between tagged Core and relocated
R5. Four stubs expected the former query. Fixtures with unlinked digests also
omitted their zero-count rows. The duplicate-key fixture hit the tagged
refusal for ambiguous primary keys.
The corrected cases verify cross-board edge rejection, repair and replay
for distinct digest keys with the same source, link repairs, and refusal
before replacement when physical rows share a key. All 80 selected Core
cases passed across reconciliation, edge inventory and pressure.
[Inbound digest and pressure evidence](inventory/r5-retained-pytest-execution.json#kg_inbound_digest_inventory_retest).

The same post-commit replay test failed on tagged Core and relocated R5
because the seeded Spec lacked persisted child IDs. After the IDs were
supplied, the test seam lacked the structured store's architecture query.
The corrected test uses the edition adapter and an explicit adoption scope.
The real worker processed and deleted the queue entry and closed the
canonical debt. All four replay cases passed, including hash-drift refusal
and preservation of the pending cognitive hold.
[Post-commit replay evidence](inventory/r5-retained-pytest-execution.json#kg_post_commit_debt_replay_retest).

The tagged Knowledge Graph router registered 18 operations. The installed
Lite router retained all 18 with the same methods, paths, handlers, schema
visibility, status codes and dependency trees. Its six additional
registrations match the declared REST destinations. The Core guide test
now follows the bootstrap link and checks all five named pre-flight
sections and the audit-trail rule in the retained workflow document.

On both versions, the four unseeded Bug cases reached the independent
regression gate before cognitive closeout. The corrected fixture selects
the existing Board policy for the cognitive cases and verifies the
canonical Delivery read for the same Board and Spec. The adjacent
regression-required case still refuses completion and leaves the Bug in
Validation. All 20 targeted cases passed.
[Router, pre-flight and cognitive closeout evidence](inventory/r5-retained-pytest-execution.json#kg_registration_preflight_and_closeout_retest).

Four focused composition and project metadata checks passed. Both
composition gates passed on the current tree before the metadata fixture
changed. The metadata checks now resolve the single Lite project. Its
wheel matches the source URLs, keeps the development tools and persistence
dependencies, and declares no separate Pulse distribution.
[Composition and package evidence](inventory/r5-retained-pytest-execution.json#project_metadata_and_lifespan_gate_retest).

The next Community run selected 7,947 cases from a detached checkout at
`daa4ec84`. The early documentation failure compared the previously recorded
1,613 imports with the current 1,614 public contracts and zero private
reach-ins. The architecture document now records the measured counts.
All 27 documentation and import-boundary cases passed on retest. The
frozen Community run continues.
[Community execution and boundary retest](inventory/r5-retained-pytest-execution.json#third_current_community_execution).

A separate 50-case traceability and context probe passed on tagged Core
and reproduced six failures on R5. The relocated tests now use the same
granular permissions as the tagged handlers and exercise the real
context projection. All 59 Core cases passed, including the four
Task-link cases, the two resolved Architecture designs and the shared
Missing Link observation. All six selected transport cases passed on
the installed wheel. They cover the planning context read, Task links,
the consolidated SDLC report and its native REST queries.
[Traceability and context retest](inventory/r5-retained-pytest-execution.json#current_traceability_regression_reproductions).

The previous Lite wheel reported a passing credential-usage audit while
its default path pointed outside the installed Core package. The corrected
wheel scanned 900 Python files and found seven allowlisted references
with zero violations. It rejected a forbidden reference in both source
layouts and refused a missing Core root. The wheel comparison verified
all 1,486 installed members and identified only the credential audit
module as changed.

The ownership and ORM tests now resolve the relocated Core sources. The
startup test checks that both composition roots configure the Community
graph before seeding the Board and completing its graph. The focused
architecture and ownership retest completed with 24 passing cases.
[Credential gate and ownership retest](inventory/r5-retained-pytest-execution.json#credential_gate_layout_and_ownership_retest).

The UnitOfWork boundary previously reported a pass with zero files scanned.
Running its analyzer on the relocated sources found 11 parameters without
the required port annotation. The corrected wheel scans all 86 application
use-case files with zero findings. It blocks missing sources and detected a
session reference in all four tested package layouts, including checkouts
named `core`. The five affected use-case files match the previous wheel's
syntax trees after normalizing the 11 annotations and the port imports.
All 99 focused source tests passed, including SQLite rebuild ownership,
scheduler ownership, startup settings and the affected use cases.
[UnitOfWork boundary and package evidence](inventory/r5-retained-pytest-execution.json#uow_session_layout_retest).

The paired v0.4.3 tags and R5 each reproduced six cognitive-control failures
from fixtures that stored incomplete ledger items. Three retained test
fixtures now serialize native items. All 31 focused tests passed, including
human skip and clear audit, MCP refusal, open-debt blockers and six
controls confirming that the reader refuses incomplete persisted items.
[Cognitive-control retest](inventory/r5-retained-pytest-execution.json#cognitive_control_native_ledger_retest).

Five lineage and resource coverage cases failed during the frozen Core suite.
Their three modules passed all 28 cases in isolation at both the frozen and
current revisions. The ordered reproduction below identifies the interaction.
[Lineage and resource coverage countercheck](inventory/r5-retained-pytest-execution.json#resource_lineage_isolated_countercheck).

The distribution README now lists 19 public MCP tools and eight resources.
A protocol listing from the installed wheel verified both counts and
measured 290 internal Core commands. The document guard checks the full map
of 263 edition adapter modules. The authentication import checks read the
relocated source, and the SaaS test double rejects three unsupported
operations through the existing port. Seventeen Core tests and four
Community documentation tests passed.
[MCP catalog and architecture evidence](inventory/r5-retained-pytest-execution.json#readme_public_mcp_and_saas_boundary_retest).

The frozen Core run recorded 15,649 passes, 151 failures, one error and
18 skips. Its launcher exited after the child identified by the checkout
test was stopped. The retest now reads the large result before joining that
child and passed all 17 selected checkout and boundary cases.

A Card REST case left its Resource Gate adapter registered for later tests.
Running it before the lineage group reproduced all five full-suite
failures. Resetting the test adapter around each case yielded 29 passes
in the same order and 109 passes in the expanded group.
[Frozen Core and harness retests](inventory/r5-retained-pytest-execution.json#frozen_core_full_suite_and_harness_retests).

The paired v0.4.3 releases passed 33 Spec creation and requirement authoring
cases. Thirteen failed in the initial R5 comparison because a fixture supplied
an object to the permission checker. Explicit creation and editing grants
restored all 33 cases. Twelve additional structured scenario checks passed.
Three public Lite transport cases passed for Spec snapshots, typed requirement
persistence, replay and Decision lineage.
[Spec creation and authoring evidence](inventory/r5-retained-pytest-execution.json#spec_creation_and_requirement_authoring_retest).

The 56 native task-link and REST/MCP parity cases also passed on this
candidate, covering the nine failures recorded in the frozen Core run.
[Native task-link retest](inventory/r5-retained-pytest-execution.json#native_task_link_parity_retest).

A Windows restart interrupted the Community suite. Its partial log is retained.
A new full run uses the frozen R5 commit `07ab7c11`.
[Community restart evidence](inventory/r5-retained-pytest-execution.json#community_full_suite_windows_restart).

The visual report's 77 screenshot links now resolve to 432 versioned PNGs.
The inventory verifier checks every image's digest and dimensions. The
updated frontend source comparison retains all 736 original paths.
[Screenshot index](inventory/ui-screenshot-artifacts.json) and
[frontend source audit](inventory/ui-preservation-source.json).

The focused F14 run passed 13 dependency and wheel cases. The separate
clean environment ran the skipped smoke body against that same wheel.
All packaged Core modules imported with the edition packages absent and
the Lite adapter import forbidden.
[Distribution and clean Core evidence](inventory/r5-retained-pytest-execution.json#distribution_dependency_and_clean_core_retest).

The current-source rerun reproduced three failures from the detached
Community suite. F14 stopped at invalid synthetic wheel metadata. With the
required metadata version supplied, both import boundary cases and the
remaining seven F14 tests passed. The suite included a clean offline wheel
install and app composition. F16 passed its boundary audit and failed the
README comparison. Regenerating the README projection recorded 8,232 Core
import rows and 1,615 Community-to-Core import rows. The F16 test then passed
with exact README verification and all eight budgets at zero.
[F14 and F16 reconciliation](inventory/r5-retained-pytest-execution.json#current_f14_f16_candidate_reconciliation).

The frozen Community suite at `07ab7c11` finished with 7,936 passes, eight
failures, three skips and 14 deselections. All eight failed cases passed in
focused rechecks on `abba9f9e`. Those rechecks cover the two waiver REST
assertions, F14 and F16, Grafx dependency resolution, Graph settings and the
recovery deadline. The Grafx driver used an explicit source checkout. The
Graph settings recheck used the cleanup default. The full-suite totals refer
to the frozen revision.
[Community suite and current rechecks](inventory/r5-retained-pytest-execution.json#community_frozen_full_suite).

Contract regeneration now reproduces all 40 versioned migration files. It
preserves gate origins and typed configuration in the three workflow output
schemas. The resource schema now uses the generator's definition order, with
identical JSON content. The installed wheel matched all 40 files and passed
the same read-only check used by CI. The check rejected an altered gate
response schema, and three scoped REST and MCP runtime tests passed.
[Schema regeneration evidence](inventory/r5-schema-regeneration-verification.json).

The manual Knowledge Graph tick command now uses the Lite database, graph
registry and serving lock. All 32 targeted source tests passed, including
the previously skipped live-lock test and the native recovery coordination
suite. The command ran from outside the checkout against the installed
runtime, recorded one tick for one board and released the lock. A live
installed server retained its lock and tick history after a second command
was refused. An unowned SQLite fixture kept its bytes and directory contents.
The recheck linked six pinned declarations and closed one evidence gap.
The remaining gaps cover 631 surfaces, including 42 pinned declarations.
[Manual tick verification](inventory/r5-manual-kg-tick-verification.json).

The installed Global Discovery run on the preceding wheel exhausted the
600-second attempt budget during the 1,500-board cutover. A readback of a
copied candidate found 1,261 durable boards before the deadline. The revised
Grafx candidate materializes Board summaries in bounded transactions and
still verifies the published projection. The direct 1,500-board run published
and read back all rows in 80.6 seconds. The focused recovery and provider suite
passed all 35 cases. The rebuilt wheel published all 1,500 boards with
197.1 seconds of active work against the 600-second attempt budget. The
injected writer-lease loss produced the expected partial outcome. Its
successor completed in 125.4 seconds of active work, and the full installed
recovery and DLQ refusal scenario passed. The full installed run passed
seven of eight variants. Both invalid worker-input variants terminalized
as expected. The hard-kill case reached and read back the durable
generation pointer. Its ownership assertion rejected the supplied test
directory before the server kill, so installed adoption is still open.
The exact recheck links six pinned declarations. The ledger contains
618 entries without evidence, including 29 pinned test declarations.
Two retained Code Traceability rebuild cases passed on the preceding source
and are indexed for their unchanged test file.
[Board batching evidence](inventory/r5-grafx-board-recovery-batching-verification.json).

The isolated hard-kill retry crossed the installed cutover and fenced the
old token for heartbeat and completion. The native result and journal
reached success in the same epoch. The retry failed the final ownership
check because the dispatch count reached three instead of two. The test
held the adopting claim for 12.915 seconds before submitting the worker.
Its 15-second lease had 2.085 seconds remaining at release.

The suite with the warmed probe passed all eight installed cases. It
verified rejection of both stale calls and unchanged durable state. The
adopting worker finished the same epoch with two claims in total and a
completed native journal.
The lease had 13.017 seconds remaining at release.
The installed probe also verified isolated Core imports, the retained
semantic manifests and rejection of tampered dependency metadata.

The retained Core replay passed all 24 cases across 23 pinned declarations.
The F05 and resource lineage tests scan the actual Core package. Spec reads
include the missing-link context in their consistent snapshot. The real
lineage worker preserved unrelated edges, and the takedown race converged
after the stale publication. These test changes use the same package bytes
as the board-batching wheel. The ledger has 624 entries without evidence,
including 35 pinned test declarations.
[Core boundary and projection evidence](inventory/r5-core-boundary-projection-rechecks.json).

The five retained Core declarations passed all eight variants, including
the configured reviewer warnings, the Bug regression gate and the
canonical Spec validation precheck. The Linux replay passed all seven
local signing-key cases on a native POSIX filesystem, including existing
file permissions. The rechecks use the same production package source
as the installed board-batching wheel.
The evidence ledger has 612 remaining gaps, including 23 pinned test declarations.
[Native gate and POSIX evidence](inventory/r5-native-gate-and-posix-rechecks.json).

The retained Core permission catalog passed all eleven variants across
nine pinned declarations. The independent allowlist now includes the
six authorized Ideation, Refinement and Spec transitions.
The ledger has 611 evidence gaps, including 22 pinned test declarations.
[Permission catalog recheck](inventory/r5-retained-pytest-rechecks.json).

The native digest replay passed the three pinned acceptance entry points
and all 35 underlying cases. All 50 events reached durable acknowledgement.
The 16 fault cases, eight commit-fence cases and nine operational-log
cases passed within the aggregate 1,800-second budget.
[Native digest acceptance](inventory/r5-digest-native-acceptance-verification.json).

The seven retained guideline modules passed all 119 cases. Five renamed
policy and authoring checks passed all eleven variants under their matrix
authorities. Three exact MCP and human-control cases passed. The Reporter
preset passed its recheck against the pinned English description. The
pinned filename helper is disabled for collection and its Windows
portability regression passed again. The pinned SC17 run passed the
rejected Card transition, toast and refresh checks.
The ledger has 590 remaining gaps, including 8 pinned test declarations.
[Retained resource and policy checks](inventory/r5-retained-resource-policy-test-verification.json).

The native pipeline passed after committing and draining a Board, its
Spec and Cards and checking all five KG layers. The destructive release
probe completed 1,000 iterations across all five modes. All four release
error counters stayed at zero. Two separate DLQ reprocessing cases failed
while preparing Spec projections and remain open in this execution.
The ledger has 588 evidence gaps, including 6 pinned test declarations.
[KG pipeline and release stress evidence](inventory/r5-kg-pipeline-release-verification.json).

Both retained DLQ replays now pass through the real worker. It drains
the selected event with one queue row, clears connectivity findings and
retains the existing cognitive Alternative. Both malformed legacy WAL
fixtures survive repeated route initialization attempts with their bytes
unchanged and no new Grafx graph or binding.

The Guideline frontend replay passed all 79 cases and its TypeScript
check. It covers read-only historical scores, fenced Board adoption,
revision authority, versioned transfer and the retained policy API.
The evidence ledger has 559 gaps, including 3 pinned test declarations.
[Guideline frontend verification](inventory/r5-guideline-frontend-contract-verification.json).

The lineage and boundary replay passed all 69 cases. It covers SQL and
graph projections, Board authorization, REST and MCP transport, query
limits and adapter inventory checks.
The ledger has 550 evidence gaps, including 2 pinned test declarations.
[Lineage and boundary verification](inventory/r5-retained-lineage-boundary-verification.json).

The current wheel passed startup, restart and restored startup with 19
MCP tools and eight guides. The backup contained 1,681 files. The installed
provenance check matched 1,486 wheel members to their installed bytes.
The frontend source audit accounted for all 736 pinned paths and checked
743 retained declarations in changed modules. It found zero removed paths.
[Current wheel and frontend source checks](inventory/r5-current-installed-wheel-smoke.json).

The pinned installed release gate passed on a fresh Python 3.12 environment
with the single Lite wheel. It checked wheel and installed bytes, Grafx
provenance, the native manifests, SQLite startup and recovery, and KG parity
across five logical families. The installed service passed the exact public
catalog comparison for 19 MCP tools, 38 schemas and eight guides, and
successfully restarted from its restored backup. The preservation ledger
has 549 evidence gaps, including one pinned test declaration.
[Installed release result](inventory/r5-current-installed-wheel-smoke.json).

The six remaining cases in the release gate test file passed on the same
test source. They include the historical paired contract and the refusal of
unproved installed bytes. The preservation ledger has 548 evidence gaps.

The installed two-basis replay read four implemented obligations at the Spec
and at each assigned Card. A later failure on the authorization basis removed
verification credit for its two obligations. The two payment obligations
remained verified. Chromium showed both states with the original requirement
titles. In a third disposable home, a native REST reset moved the scenario
to Ready and removed both credits in a new coherent projection generation.
All obligation hashes and implementation states stayed the same. A browser
progress submission on the reset copy returned HTTP 201. Its persisted
content and remaining work matched the Card projection.

A subsequent installed run used two immutable synthetic Git sources registered
with the native runner. It passed eleven REST checkpoints, with six signed
accepted results and five exact associations. It preserved the independent
basis during a failure, withheld credit from fresh unassociated results,
and restored both bases after the reset. All preexisting ledger records
matched their original hashes. Chromium reopened both restored matrices.
A separate installed Lite home exercised the human delivery form in
Chromium with a current technical assessment already recorded. The browser
received HTTP 201 and moved the Card from In Progress to Validation. The
native ledger linked one human receipt to the new report and preserved the
historical assessment and its selected proof. After restart, the same exact
intent returned HTTP 200 with the original receipt and stable Card and ledger
reads. The pinned operator fixture remains pending. Its original Card is
already Done, and the archived run qualified the paired distributions.
[Installed two-basis readback](inventory/r5-installed-two-basis-readback.json).

The fast release gate now runs the full catalog comparison against the
public Lite host. It verifies the 19 tool names, their 38 schemas and the
eight guide bodies before the installed recovery replay. Six release-gate
unit cases passed, and the pinned catalog case passed again on the exact
checked-in test. The historical paired-runtime assertions remain covered
by their own tests.
[Pinned release-catalog recheck](inventory/r5-retained-pytest-rechecks.json).

Seventeen pinned cases still carried KEEP after their assertions were
replaced for authorized changes. The matrix now records the corresponding
MODIFY rows and links each to its existing successor tests. These
cover the single-wheel contract, storage home, the retained amendment
confirmation, historical Guideline metrics and Spec Validation from Review.
Fifty focused cases and two isolated wheel probes passed. The initial Core
wheel build inherited `PYTHONHOME` from the Windows launcher. The probe
passed after clearing that variable from the child environment.
[Test replacement evidence](inventory/r5-retained-test-replacements.json).

A detached R5 checkout reproduced 29 verification storage setup errors.
The fixture only copied its source to schema 408. It now follows the verified
copy chain through schema 411 and checks admission before opening sessions.
All 42 migration tests passed, including retained receipt checks and 16
REST and native MCP replay or denial cases. The fixed checkout also passed
67 native Delivery and evidence recovery tests.

The SQLite-only audit now scans the relocated Community package. It covered
all 377 R5 runtime Python files, compared with 347 in the pinned Community
package. Both runs examined the two project metadata files and found no
server database activation. All 21 SQLite boundary, policy projection and
composition checks passed on both versions.
Five Card status normalization and outbox scenarios also passed with Core
and Community resolved from the same detached R5 checkout.
An external wheel installation reproduced the SQLite source audit and opened
CLI help. The packaged auditor matched the committed module.
[Fixed Community reconciliation](inventory/r5-community-fixed-reconciliation.json).

The pinned Community run failed 16 of 37 native Delivery cases. The detached
R5 control failed 12 of the same cases. The retained fixtures now compose
the native verification store and publish signed runs through its write
authority. The revised tests verify that superseded runs lose current
credit while the ledger retains their signed outcomes. All 37 paired cases
and three additional native ledger cases passed on the fixed R5 checkout.
[Native Delivery currentness evidence](inventory/r5-native-delivery-currentness-reconciliation.json).

The five-module Learning control passed 26 cases, failed 16 and recorded ten
setup errors. The scoped history fixture selected the Community module with
the same name as its Core source fixture. It now resolves the relocated Core
test tree. All 16 scoped history cases passed. Three sampled graph cases that
had reported pool-open failures passed on a shorter temporary path.
The full rerun on the shorter path passed 36 of 52 cases and cleared all ten
setup errors. After correcting the shared query-pool fixture, the same set
of 52 cases passed, including every previously failing Grafx case.
[Learning history and Grafx evidence](inventory/r5-learning-scope-history-reconciliation.json).

The earlier Core log recorded 25 Readiness scenario failures at checkout
selection and nine Card status failures at the old source path assertion.
The retained scenarios now use the monorepo-aware checkout resolver. The
Card status runner verifies the loaded model's origin in its isolated child
process. All nine Card status scenarios and ten checkout resolution cases
passed. The complete Readiness run passed 25 of 27 scenarios. Both remaining
scenarios passed targeted retests after their migration fixtures were repaired.
SC23 exercised 101 scopes and three restarts on disposable databases through
schema 411. SC24 paired the previous Community and Core 0.4.2 wheels and verified
that the previous binary refused the upgraded copy and left its bytes intact.
The five independent Readiness browser cases passed after the fixture added the
existing Delivery Summary response and the tests opened Details.
[Scenario evidence](inventory/r5-readiness-scenario-verification.json).

The retained native MCP source checks ran against the relocated Core and
reported 280 passes and one failure. The pinned 0.4.3 wheels and R5 both report
12,276 characters for the always-loaded `agent_instructions.md` against the
11,250-character limit. The fixture checks preserve the 290 pinned tool names,
64 native event names and KG Health schema version 1.3. The generated tool
catalogue has two updated generator-path references and identical tool entries.
[Native MCP source evidence](inventory/r5-native-mcp-source-verification.json).

The retained Guideline import application suite passed 33 cases after its
fixtures separated context-only imports from historical metric exports. It
tested metric refusal before board or storage access for dry-run and commit,
preserved the local metric definitions and original revision on same-ID import,
and exercised rollback on adapter and commit failures. The Community
persistence and REST suites passed another 61 cases on a disposable database.
[Guideline import evidence](inventory/r5-a1-guideline-import-verification.json).

The scenario-type validation suite passed 15 cases and showed the same five
failures on the pinned wheels and the earlier R5 checkout. Four failures came
from projecting a persisted unsupported `scenario_type` during Spec update.
The fifth compared the redacted location of an unexpected transport field
with its unredacted spelling. The corresponding tests and product behavior
were preserved. [Paired scenario-type result](inventory/r5-scenario-type-baseline-control.json).

The full pinned Core suite completed with 11,175 passes, 138 failures,
10 skips and 4,459 errors. The session fixture attributed 4,458 setup errors
to a test changing the process-level `DATABASE_URL` away from the isolated
temporary database.

The pinned Community suite completed with 6,124 passes, 254 failures,
4 skips and 1,341 errors. Some installed-wheel fixtures required an
explicit Grafx 0.0.8 artifact. Later failures and setup errors reported
file handle exhaustion on Windows. The run log is
`../validation/okto-pulse-pytest.log`, with SHA-256
`c07a6f756356d2603b21e1a088d54b338e7341a8c6eb3e71c3b9acfbcd181f62`.
A clean full regression run remains pending.

The storage and startup suite passed 138 cases. One legacy test hard-coded
current schema 407 while the pinned implementation already declares 408. The
corrected test passed on its own and confirmed the 405 → 406 copy keeps its
source bytes and remains incompatible with direct startup.

The focused MCP and traceability regression run passed 84 tests. It covered
both hosts, HTTP board credentials, the exact SQLite dependency overlay,
Spec collection paging, the Knowledge Workspace projection and guide
fallback parity. The external wheel loaded all 38 draft schemas, two
isolated read operations and eight guides.

The Spec precedence checkpoint passed 178 regression tests. It includes
native persistence and REST, both MCP hosts, dependency graphs, typed errors,
request replay and concurrent writes on the same revision. Two assertions
about legacy Card transitions also failed on the unmodified Core tag. The R5
test copies now exercise the transitions that the pinned registry actually
offers. A third assertion now covers resuming a completed Spec in R5. The
external wheel advertised three operations, eight guides and 38 schemas, and
returned the typed validation envelope for an invalid write request.

The format 408 contract matches all 1,043 schema definitions from the pristine
Community tag. An external wheel converted a temporary 407 store, verified the
408 fingerprint and preserved the exact source bytes. The storage regression
run passed 112 tests. Its sole remaining assertion expected manifest v9 while
the pristine Community tag already declares v10. The corrected census passed
separately.

Format 409 adds two tables, two indexes and four triggers. An installed wheel
copied a temporary format 408 source after verifying all 168 predecessor
tables and all predecessor schema definitions. The source bytes stayed
identical. The storage and MCP regression suite passed 86 tests. The
transaction test verifies a rollback after computing the response, one
commit across concurrent identical requests, payload conflicts, rejection of
out-of-scope results and immutable receipts. It exercises the new storage
adapter directly.

The MCP progress integration compared the committed response with a fresh
`pulse_next` read and verified rollback when the output schema rejects the
guide. It covers authorization, exact replay, same-request payload conflict,
shared scenario writer contention, stale pagination, semantic invalidation,
scope extension and a recorded scenario creation after Card completion.
The first checkpoint seeded the completed Card and scenario creation history
in SQLite.

The focused integration suite passed 109 tests. Eleven host, progress and
contention tests passed after adding the retryable HTTP conflict for a busy
SQLite writer. The external wheel loaded all 38 schemas, eight guides and
five tools, returned a board guide and produced the typed contention
envelope for a progress report.

The scope-authoring checkpoint uses the existing REST endpoints to add a
criterion and scenario and records the actual scenario creation event. It
preserves the Spec's previous edition, validation and authored items. It
rejects missing or stale revisions, existing item edits and evidence on a
new scenario. The MCP integration then records the first result on the
completed Card and keeps its lifecycle. The targeted frontend suite
passed 52 tests, including the existing Tests tab's request for an
executing Spec.

The targeted Python suite passed 53 tests, including native creation of
Task, Test and Bug Cards in an active Spec through REST and MCP. The
scope-authoring and progress integration also passed outside the checkout
against the installed wheel and a new SQLite fixture.

The wider run found 63 failures in the inherited structured-authoring and
scenario REST suites. A detached comparison at `2758f3af` reproduced the
same 63 failing test IDs. Running only those two suites in both trees
reproduced the same 51 failures in each. Fixture authorization and runtime
composition remain open items for the full acceptance run.

The Lite Spec authoring checkpoint passed 103 regression tests. Its SQLite
fixture verifies permission denials, creation and partial edits in Draft,
native scope extension during execution, distinct request conflicts,
concurrent Spec revision conflicts and exact replay. A deliberately invalid
scenario-edit response forces a rollback after the native writer stages
its data and history. The installed wheel repeated this integration
outside the checkout and advertised seven operations, eight guides and all
38 schema files.

The installed wheel exposed nine tools, eight guides and all 38 schema files
outside the checkout. A fresh SQLite fixture exercised creation and edits for
the six requirement kinds and linked them to governed Spec content. It also
checked decision supersession, permission and scope denials, rollback after
response validation, exact replay and preservation of the predecessor.
The expanded source suite passed 74 tests. One inherited graph materialization
case failed when its connectivity probe reached the deadline during
consolidation. The same case passed in separate runs on the R5 checkpoint
and on the detached comparison at `2758f3af`.

The corrective Bug checkpoint passed 64 Python regression tests, 56 storage
tests and 36 frontend lineage tests. The MCP fixture assigns an original
Card's pending criterion to a Bug and shares a regression scenario across
both Cards. It checks the original lifecycle and authored links, Spec
denominators, permission checks, rollback, retry and removal history. The
source-lineage projection and existing panel show the active link's
provenance. The installed wheel exercised corrective progress and verified
the 409 → 410 CLI copy against an unchanged source file.

The native completion checkpoint exercised the existing REST move endpoints
for Task, Test, Bug and Spec and the MCP completion preview. A blocking board
rejects stale results and an unassigned criterion. An advisory board keeps
missing criteria visible. The Task, Test and corrective Bug complete from
current progress, and the Spec completes after the required Card transitions.
The fixture verifies that progress writes preserve the native guideline
subject version. No formal execution report is needed for the tested policy.

The storage suite passed 73 tests and the frontend suite passed 127. The
production frontend build verified 79 packaged files. The external wheel
repeated the native completion integration, contained the Delivery action
and verified the 410 → 411 copy against unchanged source bytes. The wider
Python regression run passed 39 tests and reported two failures in signed
delivery evidence admission, before the completion gate ran. Both failing
test IDs reproduced with the same admission error at `355d1e8a`. The
existing delivery-evidence projection continues to report its historical
ledger coverage. The Lite progress result is available through the
completion guide and native transition checks.

The `pulse_transition` integration exercises Story triage, Ideation and
Refinement evaluation, cancellation and reopen, Spec review and execution,
Task hold and resume, and Bug and Spec completion. The test proves concurrent
identical requests return one receipt, revision checks detect a return to
the same state, and response validation can roll back the native move,
event and receipt. REST and MCP both block a direct Spec start when the
board requires semantic validation. The authorized direct start retains
the other native gates.

Sixty regression tests passed across the isolated MCP host, native
Checklist and Spec admission, permission introductions, corrective links
and progress. The execution suite reported two inherited failures concerning
the expected coverage error text and signed evidence admission. Both failed
with the same results at `1476a9bb`.

The offline wheel repeated the lifecycle and concurrency integration from
an external environment using a fresh format 411 SQLite database. Its
isolated MCP catalog listed ten operations, returned all eight versioned
guide bodies and passed schema validation for all 38 packaged files.

The discovery integration uses MCP to create and edit Story, Ideation
and Refinement records in a format 411 database. It pages Topics created
through REST, detects a stale attempt after a REST edit and confirms
the persisted Story origin through both transports. Two simultaneous
metadata edits with the same request ID return the same response.
Cross-board references, missing permissions and the native Draft and
completed-parent gates were exercised. A deliberately invalid response
forces the native write and receipt to roll back before a successful
retry.

The two regression runs passed 28 and 44 tests across discovery
lifecycle, native pagination, corrective links, Spec precedence and
lineage. The offline wheel reproduced the discovery integration outside
the checkout. It listed eleven tools, loaded eight guides, verified
version 3 of the discovery guide and validated the 38 packaged schemas.

The conversation integration creates native questions and answers on a
Card, Ideation, Refinement and Spec, and exercises text comments and
multi-choice polls on a Bug. REST reads the same planning records and
updates the persisted poll response. An open question blocks evaluation,
and the original author can resolve it and advance the Ideation.
The integration covers choice validation, scope and permission denials,
stale replies and cursors, concurrent replay and rollback of an invalid
response. The discovery concurrency test now uses the same shared unit of
work factory as the application and verifies both the saved label and
the single native version advance.

The targeted regression suite passed 26 tests, including the native
concurrent Q&A test. The offline wheel repeated the conversation and
discovery integrations outside the checkout with independent SQLite
fixtures. The isolated catalog listed twelve tools and eight guides.
The check loaded discovery guide version 4 and execution guide version 3
and validated all 38 packaged schemas.

The Spec authoring integration creates a Draft with structured content,
verifies partial edits and compares the committed validation summary
with the native REST endpoint. It checks concurrent creation replay,
stale revisions after REST edits, scenario snapshot conflicts,
cross-board references, missing override permission and rollback of
a staged create with an invalid response.

A completed Refinement supplies immutable source context. The test copies
direct Refinement Knowledge and ancestor-only Knowledge into separately
versioned native snapshots, then reads the effective results. The write
locks the selected source in its actual collection and the adapter
retains the binding to a previously selected ancestor.

The regression run passed 63 tests across native Knowledge propagation,
Spec lineage errors, planning, child authoring and MCP contracts.
An offline wheel installed outside the checkout repeated the Spec
integration on an independent SQLite database. It listed thirteen tools
and eight guides, loaded version 3 of the specification guide and
validated the 38 packaged schemas.

The Card authoring integration creates a Task, Test and Bug in an
in-progress Spec and edits them through the native writer. It checks
Test scenario links, Bug origin and severity, selective Knowledge
snapshots, board isolation and permission denials. A REST dependency
removal invalidates the previous Card revision. Bulk replacement and
single-edge `precedes` writes share the native graph, which reports the
direction from prerequisite to dependent. A rejected cycle and an
invalid staged response leave the Card and receipt unchanged.

The Card integration passed on SQLite. A separate regression run passed
98 tests across the isolated MCP host, planning, progress, completion,
lineage and native Knowledge. The offline wheel installed outside the
checkout repeated the Card integration on a new SQLite database, listed
fourteen tools and eight guides, and validated all 38 packaged schemas.
The active listener continues to use the baseline catalog.

The Knowledge search integration uses native SQLite effective resources,
a Grafx board graph, and the Grafx global discovery index. It verifies
current Knowledge, architecture, mockup and graph hits with source
references. It excludes working graph records and global digests from a
board without a grant or with a restrictive board override. The same test
exercises entity scope with or without an explicit board, page reuse,
permission errors and invalidation after an edit to a source.

The REST query-policy tests found a Windows rounding case in the shared
monotonic deadline. The adapter now clamps the remaining interval to the
configured budget. A controlled clock test verifies the cap for the
original scope and a nested query.

The focused regression run passed 66 tests across MCP, native resources,
Grafx discovery and graph query limits.

The offline wheel was installed outside the checkout. It listed fifteen
isolated tools and eight guides, loaded version 2 of the Knowledge guide
and validated all 38 packaged schemas. Eleven tests passed in that
environment, including the SQLite and Grafx search integration and the
REST query-policy tests.

The Knowledge proposal integration records a pending update in the
existing SQLite proposal table and reads it after reopening the store.
It pins effective resource revisions and the canonical graph revision,
retains the cited revision from global discovery and verifies work
and Spec decision references. It checks inaccessible and stale sources,
reviewer visibility, concurrent replay and rollback before a receipt
can be reserved. The existing maintenance proposal stays intact.

The regression run passed 47 tests across MCP, the Knowledge Workspace,
Grafx discovery, native Board erasure and retired-maintenance compatibility.
The offline wheel listed sixteen tools and eight guides and validated all
38 packaged schemas. The same search and proposal integration ran against
the installed wheel outside the checkout.

The retirement integration archives and restores a Spec with Task and
Test descendants, then verifies the Story and Card lifecycle paths.
It tests native changed-entity references, audit reasons, permission
denials, cross-board roots and corrupt descendant links. A REST restore
invalidates the previous MCP revision. Concurrent replay and invalid
response rollback preserve the original work and relationships.

The focused regression run passed 51 cases across the Lite protocol,
native lifecycle, Card gates and Spec dependency REST paths. A separate
native archive test passed for the quality-assessment lifecycle. The
offline wheel exposed seventeen isolated tools, eight guides and 38
valid schemas, and ran the retirement integration outside the checkout.

The project administration integration uses the native board, checklist,
design system and guideline records in a disposable SQLite database. It covers
concurrent creation with one receipt, the enrolling user's ownership, the
agent's audited actions and board grant, pinned resource bindings, guideline
adoption with a native impact receipt, cross-owner denial and rollback after a
failed binding. A native board edit invalidates the MCP project revision.
Graph initialization for MCP-created boards uses the existing lazy path.
The offline wheel installed outside the checkout passed that integration
and loaded eighteen tools, eight guides and all 38 schemas.
Fifty focused regression tests passed across MCP, native Board scope,
checklists, guideline adoption and design system conformance. The HTTP
transport test also verified credential checks for the unscoped create call.

The resource integration writes and reads native Knowledge, Excalidraw,
HTML mockups and Card attachments in a disposable workspace. It verifies
stale resource and copy references, same-board authorization, native HTML
sanitization and attachment rollback after an invalid response. Mermaid
remains available in Markdown. The offline wheel ran the integration outside
the checkout and loaded nineteen tools, eight guides and 38 schemas.
Fifty-one focused tests passed across the Lite protocol, knowledge storage,
architecture persistence, attachment compensation and design system conformance.

The public listener uses the existing request credential, admission and
trace components. Fifty-five focused tests passed, covering the published
contract, admission saturation, startup failure rollback, trace wiring and
the existing transport boundaries. The installed run checks both listeners
on loopback. It verifies first startup, restart, backup, restore and
byte-preserving refusal of an incompatible SQLite fixture. See
[the installed listener evidence](inventory/lite-public-wheel-smoke.json).

`storage restore-copy` verifies the full backup and publishes a restored
home at a new path. A native attachment test verifies rebinding to the
copied object, the original database and backup database bytes, checksum
failure and refusal to overwrite an existing home. Fifty-two focused
tests passed. A separate combined run passed 73 tests, including the native
Grafx and SQLite recovery snapshots. The external wheel ran the attachment
fixture and restarted from a home created by the restore command.
[Installed restore evidence](inventory/lite-restore-wheel-smoke.json).

The focused Help and Header suite passed 70 tests. The paired browser run
verifies Quickstart, mobile help navigation, theme persistence and the Lite
About label. All 79 frontend files passed package verification. The full Lite
frontend suite passed 3,109 tests across 306 files.
[Wheel evidence](inventory/lite-help-wheel-verification.json).
[Browser evidence](UI_PRESERVATION_REPORT.md).

The distribution migration replay exercised all collected variants across 9 Community test files and 39 Core test files. The preservation
ledger records full passing evidence for 48 files. The run records
the remaining case outcomes and the opt-in artifact rechecks. The ledger
has 500 evidence gaps.
[Distribution test file qualification](inventory/r5-distribution-file-qualification.json).

The resource preservation replay passed 292 Python cases across 13 scoped
test files and 24 frontend cases. The Diagram Editor cases exercised native
canvas movement, connection anchors, legacy payloads and Mermaid preview.
The shared Guideline fixture also passed the closed REST request boundary.
Sixteen resource rows now link to this evidence. The preservation ledger
has 484 evidence gaps.
[Resource qualification](inventory/r5-resource-file-test-qualification.json).

The installed SK-A manifest reproduced all 13 pinned internal tool names,
schemas, permissions and documentation references. The wheel verifier
recomputed the updated implementation digests. The Knowledge Graph empty
state and page still match the source blobs verified in the paired
installed captures. The structured Knowledge model matches the tested
derivation source. Four more resource rows now have evidence. The
preservation ledger has 480 evidence gaps.
[Retained resource artifacts](inventory/r5-retained-resource-artifact-qualification.json).

Two Guideline resource rows now record the A1-13 authoring delta. All
retained exports match the frozen source. The 22 focused cases verify
historical metrics, fixed Confidence, text-only revisions and the
fenced binding policy. The preservation ledger has 478 evidence gaps.
[Guideline resource scope](inventory/r5-guideline-resource-scope-verification.json).

A Spec could no longer refresh an inherited Knowledge snapshot once its
Refinement gained direct Knowledge. The isolated reproduction failed at
the write fence. The corrected writer locks and revalidates only the
ancestor source of the current snapshot assignment. A fresh selection
still follows direct-resource precedence. The SQLAlchemy, REST and
traceability replay passed all 52 cases, including direct and inherited
refresh, historical bytes and supersession. The preservation ledger
has 475 evidence gaps.
[Inherited Knowledge refresh](inventory/r5-inherited-knowledge-refresh-verification.json).

The updated Lite wheel matched all 1,482 source payload members. From
an outside-checkout installation, all 20 Knowledge adapter cases passed,
including the inherited snapshot refresh. The running CLI served the UI,
REST and the authenticated MCP registry with exactly 19 tools and eight
resources. It initialized a disposable home and shut down cleanly.
[Installed Knowledge replay](inventory/r5-inherited-knowledge-refresh-verification.json).

The remaining seven Resource modules now link their source deltas and
runtime paths to 218 passing cases covering Guideline unlink and confidence,
Card Knowledge creation and replay, Story revision, governed Mockup copy,
and effective Spec propagation. The report reconciles the scoped collection,
JUnit results and execution trace with the tested source blobs. The Resource
inventory has evidence links for every row. The full preservation ledger
has 455 evidence gaps.
[Native Resource module qualification](inventory/r5-native-resource-module-qualification.json).

The Ideation and Refinement assessment panels show when their Board
disables the ambiguity gate, including an edition without an assessment.
Chromium enabled the gates at threshold 3 from Board settings. The
installed service rejected the Ideation with score 4 and the Refinement
with no assessment. Both returned HTTP 400 with unchanged entity versions.
After Chromium disabled both gates and restarted the same disposable store,
both native transitions returned HTTP 200. The Ideation kept its recorded
score and the Refinement kept its empty assessment history. Desktop and
mobile captures show the disabled state in the existing panels.
The 152 frontend and 30 native tests passed. Aggregate A16 remains partial.
[Gate visibility and persistence](inventory/r5-ambiguity-gate-visibility-verification.json).

The Lite home preflight now rejects a shared SQLite database, WAL, SHM or
rollback journal before opening the database. All four hard-link regression
cases failed before the change and passed afterward. The installed Windows
wheel returned `STORE_INCOMPATIBLE` in all 12 combinations of linked file
and command across `init`, `serve` and `storage backup`. The prior database
rows, fixture bytes and directory entries stayed unchanged.

The same wheel passed initialization, restart, SQLite and full backup, and
restart from the restored copy. The live public MCP host listed 19 tools
and eight resources. The installed OpenAPI generator retained all 12
qualified schema IDs from the pinned baseline and resolved all 818 unique
local component references. Across startup, storage, recovery and package
boundaries, 528 tests passed across 40 files. The preservation ledger now
has 427 evidence gaps, down by 25.
[Runtime and storage qualification](inventory/r5-runtime-storage-architecture-qualification.json).

The Community `v0.4.3` declaration replay identified 76 unchanged declarations
that were classified with their modified modules. Each now records `KEEP` and
has a normalized TypeScript source comparison. The other 72 reviewed
declarations have evidence for the authorized behavior changes or removals.
The application type-check and all 1,950 selected frontend tests passed
across 183 component and service files. Every UI declaration in the inventory
now has an evidence link. The preservation ledger has 279 other evidence gaps.
[UI declaration qualification](inventory/r5-remaining-ui-declaration-qualification.json).

The current frontend source audit found all 736 Community paths. It matched
68 modified paths and six additions to the approved matrix. No original
source path was removed. [Frontend source audit](inventory/ui-preservation-source.json).

The native replay passed 686 cases and recorded two opt-in skips. The isolated
distribution test passed after clearing the inherited Python home inside the
test process. The current Lite wheel passed ownership checks across its
manifest, lock, source imports and wheel metadata. Core's Global Discovery
scan also retained its diagnostics in both checkout layouts. The preservation
ledger now has 224 evidence gaps.
[Core and Community qualification](inventory/r5-boundary-and-adapter-qualification.json).

The delivery and Board qualification passed 893 Python cases, including
native completion, public mutation replay, active-scope progress, amendment
coverage and Board default configuration. It links evidence to 41 runtime
modules, 29 retained test files and four Lite additions. The matrix generator
also applies the existing file review to 22 architecture entries that had
the generic package relocation description.

The unmodified installed runner verified all 58 pinned Board Settings paths
after restarting the Windows wheel. It preserved the control board and
unrelated fields, rejected a stale settings revision and rejected both invalid
values. Two earlier runs timed out at 30 seconds creating the second board
while the source suites were running. The diagnostic run measured 22.985
seconds for that operation and completed the same settings exercise. Aggregate
A16 remains partial. The preservation ledger has 123 evidence gaps.
[Delivery and Board qualification](inventory/r5-delivery-and-board-qualification.json).

The graph and release replays passed 1,193 distinct selected pytest cases after
reruns. The Core test files ran separately after Community fixture teardown
reset the shared database composition in the first combined run. The native
architecture copy test now grants the permissions its handlers check and
preserves the assertions for summary, full, invalid and cross-board requests.

The exact Lite wheel passed the offline locked installation and the installed
release gate on Windows, including the runtime matrix, graph activation for the
starter and newly created boards, restart, and full backup restoration. On Linux
the same wheel ran inside the verified local image with networking disabled
and disposable data. It served the SPA and passed authenticated MCP project
read, 19 tools, eight resources and all 38 input and output schemas. A separate
BuildKit context replay excluded ten local-data fixtures and retained the
four source, SPA and contract inputs in the fixture.

This qualification links evidence to 81 inventory entries and leaves 42 gaps,
including the pinned installed operator case. The production Compose target
was verified through configuration.
[Graph and release qualification](inventory/r5-graph-and-release-qualification.json).

The Readiness and packaged-guide replay added evidence for 40 inventory
entries. The two-Spec benchmark completed both read modes. The persisted
REST fixture returned ten current reads and passed post-load parity. The
historical 0.4.2 binary refused the upgraded copy without changing the
database or its auxiliary files. The rollback command rejected a fixture
with newer authoritative writes.

All 12 reviewed Core guides match the exact installed wheel and load through
the native resource catalog. The Chromium lineage case used the packaged SPA
and a fixture API. The Guidelines revision fixture passed through the REST
contract and all seven editor tests. Installed OpenAPI contained all 22
operations from the five reviewed router groups.

The pinned operator journey remains pending. The seven inspected archives
had the original Card in Done and two historical trigger definitions
different from the recognized schema 408. A disposable copy was aligned
to the canonical trigger definitions without changing its rows and passed
the installed copy-upgrade chain through format 411. Read-only checks found
both original Targets and executions in the migrated copy. Both Cards are
still Done. The original archive was opened read-only and its hash matched
after preparation.
[Readiness and packaged guides](inventory/r5-readiness-and-packaged-guides-qualification.json).

The installed Lite runtime reopened the Normal Card and reset the scenario
through REST in the disposable operator home. The Spec retained edition 3.
The A/B source hashes and historical frontend provenance rechecked
successfully. The Lite process served the frontend assets from its exact
single wheel. Native reads established hashes for 47 existing historical
records before the first browser action.

The installed A/B journey passed four checkpoints through the controlled B
failure. Native projections kept the two A requirements verified and revoked
only the B requirement. The human progress form issued its native receipt.
The browser halted while observing the Validation icon for the next B
report. Six read-only replays on a copy captured the initial icon, the
live workspace refresh replacing it with the loader, and the same single
icon after the second successful cycle read. The original attempt's database
hash remained unchanged.

A fresh installed replay waited for the native live refresh before the
pinned browser assertions. It completed all 11 checkpoints on the exact
single Lite wheel under M01. Six signed reports and five associations
confirmed that fresh B evidence required association, the scenario reset
revoked both bases' credit, and the two bases recovered independently.
The native progress and delivery forms issued receipts, and all 47 existing
historical record hashes matched after completion. The original pinned
wrapper remains byte-identical to the Community tag. Its helper differs
only in three Core import paths relocated under M01.

All eight installed recovery cases passed across the original run and the
focused replay on the exact wheel. The hard-kill case first stopped at the
test's temporary-folder naming check. With the required folder name, it
terminated its owned child and verified adoption, crash accounting and
completion. The installed A/B replay supplies the final missing inventory
evidence link. The aggregate preservation and coverage cases retain their
current statuses while the wider scope is audited.

The same installed wheel preserved all 58 Board Settings schema paths and
read back the saved values after restart. The isolated control board kept its
original settings. Partial edits preserved the other fields, and REST rejected
invalid values and a stale Flow Health revision. The form retains 32 controls
and both TypeScript interfaces after the approved removal of self-answering
configuration. The current source passed 113 Community gate cases, 45 Core
gate cases and 34 frontend cases for the validation workspace. A16 still
requires gate-effect evidence across the full matrix.

The candidate audit verified all 489 indexed PNGs, the current frontend
tree and the evidence paths for 58 Board settings and 23 gate contracts.
The acceptance matrix still contains 82 passes, seven partial cases, two
checkpoints and one pending case.
[Current candidate audit](inventory/r5-current-candidate-audit.json).

The current installed comparison verified the shipped Community and Lite
bundles in light and dark modes, at 1440 × 1000 and 390 × 844. All 80
primary and eight focused browser cases passed. It indexed 84 paired
captures and eight additional Lite focus and scrolling captures. The
settled Design System screenshots match pixel for pixel in each viewport.
The mobile search field still extends past the visible panel in both
editions. This comparison qualifies the covered states. Accessibility
across the rest of the UI remains under review.
[Current screenshot comparison](inventory/r5-installed-visual-comparison.json).

The populated installed replay added 24 desktop and 24 mobile comparisons.
Both editions opened all five seeded stage lists and details, plus the
Task Comments and Q&A tabs, in both themes. A59 and A60 pass with 66
pairs in each viewport across the empty and populated runs. A62 remains
partial and includes the clipped mobile Design System control.
The overall matrix now records 84 passes, seven partial cases and one
pending case.
[Installed visual evidence](inventory/r5-installed-visual-comparison.json).

The Design System search now fits at 320 and 390 px and responds to keyboard
input in both themes. The corrected wheel passed the 40 visual cases and
three installed Design System and mockup cases. The focused component
suite passed 20 cases. The populated browser flow preserved the native
default, board association, structured payload edit and versioned mockup
consumption at the tested boundaries. The 1440 px captures match the
preceding wheel in both themes. A62 stays partial for the remaining UI.
[Design System verification](inventory/r5-design-system-layout-verification.json).

### Board policy effects

The previous installed Lite wheel returned Task allocation as blocking after
the Board-wide exception disabled its predicate. The corrected projection
reports Off and restores the native blocker when the exception is cleared.
Individual Task exceptions retain their native behavior.

The installed replay edited seven policy fields across eight planning checks.
Two Boards used identical Specs and Tasks. REST and authenticated
`pulse_next` agreed on state, mode and native result at every observation,
including after restart. All 58 saved Board Settings paths were read back.
The current candidate passed 87 Core cases, 23 validation transport cases
and 20 Spec Validation panel cases. A16 remains partial while the audit
covers the remaining gates and their operator-facing explanations.

The current Lite and v0.4.3 Community installations each tested six
independent structural settings after restart. Business, technical,
contract, integration, observability and Task requirement-link coverage
each refused the validation with the same message shown by the native
preview. Refusals preserved the Specs and Tasks and wrote no assessments.
The control validated immediately. Restoring each bypass and restarting
admitted the same six Specs. Lite reports the disabled Task-link check as
Off. The tag reports it as Passed, and both admit the same write.
[Board policy effects](inventory/r5-board-gate-effect-verification.json).

### Gate explanations and Task link remediation

Planning coverage now identifies the Board policy or the Spec exception
that disabled a check. Acceptance coverage also identifies when the Board
disabled Spec validation. Code Evidence continues to require a complete
native projection before reporting an exception.

REST and authenticated `pulse_next` agreed on the reasons for eight planning
checks on the installed wheel, including after restart. The Task allocation
blocker named `pulse_relation_save`. Following that guidance resolved the
blocker on the edited Board. The identical control Board remained blocked.
The installed UI showed Off with its Board policy reason. Clearing the
exception in Board Settings persisted the change, and reopening the Spec
showed Required with the Lite action. Pass counts were 94 Core and eight
transport cases. A16 remains partial for the gates outside this replay
and their explanations.
[Gate explanations and remediation](inventory/r5-board-gate-explanations-verification.json).

### Current wheel and frontend preservation audit

The pinned TypeScript comparison reviewed the 22 absent declaration names
or export aliases and bound each to the approved delta. The verifier
rejected a new absence inside a MODIFY area and a stale review for a
restored declaration. All 82 focused frontend cases passed.

The exact installed wheel preserved the 425 baseline application route
registrations and exposed 464 application registrations. The served
OpenAPI matched the registry comparison. The semantic waiver request again
matches the pinned definition.

The installed CLI restored all 3,324 files in the isolated snapshot.
SQLite preserved 1,043 baseline objects, and the restored copy matched
the source rows in all 172 tables. The restored server returned the
different persisted Task allocation decisions for the two test boards.
An authenticated MCP read succeeded and the host published the 19 Lite
tools, 38 tool schemas and eight resources. A04, A61 and A68 remain partial.
A92 remains pending for broader functional qualification.
[Current cross-surface verification](inventory/r5-current-cross-surface-verification.json).

### Spec keyboard navigation

Three focused cases reproduced the inaccessible list title, missing initial
focus in the loaded dialog and the focus hook replacing a deliberately
focused control. The corrected frontend passed all 177 cases in the focused
suite. The exact installed wheel opened the same Spec fixture by keyboard
at 1,440 and 390 px, wrapped focus in both directions, and returned focus to
the title on Escape. The 390 px replay used the collapsed Board sidebar.
A62 remains partial pending keyboard and accessibility coverage across the
rest of the interface.
[Spec keyboard verification](inventory/r5-spec-keyboard-navigation-verification.json).

### Story, Ideation and Refinement keyboard navigation

The preceding installed wheel left focus outside the three detail overlays
on pointer opening and exposed their titles only as headings in the lists.
The corrected wheel used native title buttons and named dialogs for all
three stages. Three regression cases failed on the control source and all
152 focused cases passed after the correction. The installed replay used
equivalent saved data created through REST in independent homes. It verified
initial focus, Tab wrapping and Escape return at 1,440 and 390 px. At 390 px
the Board sidebar was collapsed and the visible Refinement title was
truncated in the header. A62 stays partial for the remaining interface.
[Stage keyboard verification](inventory/r5-stage-keyboard-navigation-verification.json).

### Task, Bug and Test Card keyboard navigation

The preceding wheel presented the Card wrapper as a control but left the
title outside the Tab order. Enter did not open the detail, and pointer
activation left focus outside the unnamed overlay. The corrected wheel
exposed named dialogs and separate open and drag controls. The browser
replayed six detail paths and the linked Spec focus return after restarting
the isolated installation.

The keyboard drag selected the next enabled status column. Cancelling with
Escape preserved the Board state and returned focus to the drag control.
Both keyboard and pointer drops of eligible Test Cards persisted In Progress
through the native REST route. The final focused suite passed 232 tests. The
rerun used a 20-second test limit after three foreign-Spec context cases
exceeded the initial five-second limit. A62 remains partial elsewhere in the
interface.
[Task board keyboard verification](inventory/r5-task-keyboard-navigation-verification.json).

### Spec planning gate census and Board policy effects

All 17 components in the pinned Core planning registry have explicit
matrix bindings. The four added rows cover Requirement Lint, Policy
Compliance, Architecture and resource task coverage. The matrix now has
27 gate contracts and 58 typed Board Settings paths.

The installed wheel replayed seven policy changes across two equivalent
Boards and read back all 58 settings paths after restart. REST and
authenticated `pulse_next` agreed on state, mode, native result and reason
codes for 16 components. Policy Compliance returned the operator decision
in REST. The assigned agent received `read_access_required`, with semantic
assessment details reserved for the operator surface.

The replay checked the technical validation and Requirement Lint policy,
resource task coverage, Architecture propagation and Code Evidence. Mockup
propagation created a Task attachment that persisted after the policy was
disabled and the server restarted. Marking Architecture inapplicable on
the Draft cleared that blocker while retaining Task resource coverage.
All 152 retained native tests passed. A02 and A16 remain partial for
the broader inventory and operator-facing gate explanations.
[Installed planning gate census](inventory/r5-installed-planning-gate-census.json).

### Spec planning resource status explanations

Architecture and resource allocation now explain which Board policy led to
Off. A saved Architecture N/A mark appears as Not applicable when Board
policy requires the check. The panel also shows the native inapplicable
Policy Compliance result. The assigned agent retains the existing Policy
Compliance read boundary.

The installed replay verified the new decisions through REST and authenticated
`pulse_next` and read back the 58 Board settings paths after restart. The
operator enabled Architecture propagation and resource task coverage in the
installed Board panel. Reopening the same Spec preserved the Architecture
mark and showed the uncovered mockup as Required in resource allocation at
1,440 and 390 px. Both Board edits read back after restart. The native suite
passed 152 tests and the frontend suite passed 79. The checklist response
was `checklist_board_binding_missing` for the fixture Board without a
binding, which the client handles as its unbound state. A16 remains partial.
[Installed verification](inventory/r5-spec-planning-resource-status-verification.json).

### Bug regression settings

Board Config and Global Default now expose the native regression switch and
minimum Bug severity. The installed Board form persisted each field through
its own PATCH. Raising the minimum to Critical allowed a Major Bug to start
and kept the Critical Bug blocked. Disabling the gate then allowed the
Critical Bug to start. The control Board kept its Major threshold and its
equivalent Bug returned HTTP 409 before and after restart.

The mobile Global Default editor saved the staged values in one version.
After restart, a new Board inherited those values and both existing Boards
retained their own policies. The first mobile attempt resumed after the
operator dismissed the guided tour and reopened Board Settings. All 131
focused frontend tests and 11 native regression tests passed. The installed
catalog exposed 19 tools and eight resources. A16 remains partial for the
broader gate inventory and editor coverage.
[Installed verification](inventory/r5-bug-regression-settings-ui-verification.json).

### Board Settings and Guided Help

The preceding wheel let the Board tour intercept the Global Default tab at
390 px. The installed correction paused the guide while Board Settings was
active. Global Default accepted a pointer click at 390 and 1,440 px. Reverse
Tab stayed in the dialog and Escape restored focus to the menu button. The
guide then showed the same step with its saved progress intact.

The Evidence Gate banner also opened Board Config with the guide paused.
Escape restored focus to the banner. The replay cleared the temporary
setting through the same Board form. Two regression tests failed before the
correction and all 79 focused cases passed afterward. The full frontend
suite passed all 3,142 tests in 308 files. A62 remains partial for the
rest of the interface.
[Installed browser verification](inventory/r5-board-tour-pause-verification.json).

### Frontend module preservation

The TypeScript replay compared 906 KEEP declarations and the top-level
statements of four changed modules whose module entry is KEEP. Those four
modules are App, GuidedHelpProvider, GuidedHelpPopover and the Guided Help
types. The comparison checks imports, declarations outside the approved
delta and statement order against the pinned Community tag.

Three negative controls rejected a removed import, an added top-level
statement and a duplicate declaration with an approved name. All 30,579
matrix entries now have an evidence link. A03 remains partial pending
functional qualification of the complete inventory.
[Declaration and module evidence](inventory/r5-ui-declaration-source-evidence.json).

### Spec coverage exception precedence

The installed control counted one Spec exception when its Board-wide
bypass already disabled both coverage checks. The corrected wheel reports
zero on that Board and one on the otherwise identical control Board. After
restart, clearing the Board-wide bypass restores the single Spec exception
and keeps the original exception recorded. Both checks share that exception.

REST and authenticated `pulse_next` returned the same coverage gate states
and reasons. The fixture agent's read policy withholds Policy Compliance,
which leaves its aggregate exception count unavailable. The regression failed
on the preceding R5 source. All 73 Core and 78 transport cases passed
with the correction. A16 remains partial across the wider gate inventory.
[Installed exception precedence evidence](inventory/r5-planning-exception-precedence-verification.json).

### Assigned Board validation cycle through MCP

The public MCP host now includes the native Policy Compliance and waiver
reads for a credential assigned to the Board. The installed `pulse_next`
validation summary matched REST. It reported one effective exception with
the Spec override alone and zero after the Board override took effect. The
same result survived restart.

The authenticated credential received `NOT_FOUND` for an unassigned Board
and for the assigned Board immediately after revocation. The public catalog
listed 19 tools and eight resources. The 60 focused tests exercised
transport parity, Policy Compliance redaction for limited actors and native
historical waiver handling. A16 still requires qualification across the
remaining gates.
[Installed verification](inventory/r5-mcp-planning-board-read-verification.json).

### SDLC transition registry census

The pinned Core defines 78 transitions across six entities, with 51 edges
using one of 18 named registry gates. The installed Lite registry matches
the complete metadata and relative order of those transitions. The six Lite
additions match their authorized templates, including the original gate
preconditions for Review and reopen paths. The gate matrix links the state
transition entry to this census.

Four negative controls rejected a missing subtype-specific edge, a weakened
completion gate, a missing dependency precondition and an unapproved
direct start. The 77 Core and seven transport cases passed. A02 remains
partial for inventory coverage outside the SDLC registry.
[Registry census](inventory/r5-sdlc-transition-census.json) ·
[Installed and test verification](inventory/r5-sdlc-transition-verification.json).

The installed REST replay queried every explicit lifecycle status. Each
edition accepted 34 status reads and returned HTTP 400 for three malformed
requests and the legacy Card `started` enum. The tagged response exposed
73 transitions and the Lite response exposed 79, including the six
authorized additions. The audit matched the order, gate labels,
preconditions and Policy Compliance responses against the respective
registries. Four subtype-specific Card transitions and the internal
rejection transition are outside the status-only projection. Both fixture
Boards stayed empty and passed SQLite integrity checks.

A second installed replay used explicit Card IDs to exercise those five
contracts on both editions. Each accepted four moves and refused six.
Normal Tasks could return to planning. Tests and Bugs could use that
return after the native Started migration, and current Tests and Bugs
without the migration record were denied. Test rework from Validation
completed. Rejected Tasks and Bugs without a sealed cause remained
blocked, and the direct move to Rejected stayed unavailable in the
preview and mutation routes. The ten Cards were prepared in disposable
stores, including their policy records. Each refusal preserved the exact
Card and wrote no move history.

The REST inventory links the preview and six mutation entrypoints to
their source use cases, public transition IDs and classified gates.
[REST inventory](inventory/api_routes.csv) ·
[Installed and test verification](inventory/r5-sdlc-transition-verification.json).

The gate matrix now indexes each of the 18 labels used by 51 pinned SDLC
transitions and four approved Lite additions. Each row includes the original
preconditions, reason codes, side effects and visibility. Eight linked Board
defaults match the pinned OpenAPI schema. The registry and enums extracted
from the current wheel match the independently replayed transition census.
The matrix verifier rejects a missing label, an omitted completion condition,
an invented `none` gate and a changed Board default. A16 remains partial for
runtime policy qualification beyond this registry census.
[Gate matrix replay](inventory/r5-sdlc-transition-verification.json).

### Operational gates outside the SDLC registry

The gate matrix now has separate entries for Ideation ambiguity, Refinement
ambiguity, missing references, impact evidence, critical context and
delivery evidence. Each entry links its pinned Core declaration, Board
defaults, settings controls and test evidence.

The wheel archive and installed Python matched all 14 compared source
declarations. The two authorized delivery dispatches use Lite progress
while preserving the native fallback. The other 12 declarations matched
after namespace relocation. Three negative controls rejected changes to
the ambiguity threshold, reference refusal and Card delivery scope.
The 70 Core and 14 transport tests passed. A02 and A16 remain partial
across the remaining inventory and policy scenarios.
[Operational gate verification](inventory/r5-operational-gate-verification.json).

### Current replay of historical failures

The replay at d74155d4 covers all 275 pinned declarations with a recorded
failure or setup error and no passing result in the consolidated recheck
index. Of 262 retained selectors, 260 passed after the documented rechecks.
All 16 replacement selectors passed across 13 authorized test changes.
The first eight groups produced 393 passes, five failures, one setup error
and one skip across 400 variants.

Four Community cases passed after adding the nested Python dependencies
and using a disposable checkout for the frontend test. SC24 passed with
the historical Community wheel and the matching Core 0.4.2 wheel rebuilt
offline from the recorded Git commit. Both wheel hashes matched their
earlier qualification. The old two-wheel metadata test remained skipped.
Its M01/R07 replacement verified the installed Lite console entrypoint,
the shared contents of the Core and Community packages, and the absence
of separate Pulse distributions and asyncpg requirements.

TS8 passed in isolation and failed in each grouped run. The two failures
occurred at different digest creation steps. Two diagnostic runs with
worker logging enabled passed all 12 test variants. The report retains both
failures and the isolated pass. Three additional Community
Code Traceability end-to-end cases passed as a separate run. These
rechecks used the locked pytest stack for the targeted Core and
Code Traceability runs. The initial groups and Community fixture rechecks
used pytest 9.2.0 and pytest-asyncio 1.5.0.

The selection, JUnit and logs are recorded with hashes. A68 remains partial
and A92 remains pending for qualification of the complete candidate.
[Current test evidence](inventory/r5-current-historical-failure-replay.json).

The audit at `b07de027` checked the 18 sets of JUnit results and logs
against the Git test blobs and added 256 exact passing declarations
beyond the two retained indexes. All three exact archive passes on older
test files had current-source passes in the retained index, including
the replay of the consolidated list instruction test. The comparison
uses the passing archive classification and exact parameter variants.
The earlier TS8 archive records both passing and failing outcomes.
[Reconciled evidence](inventory/r5-current-inventory-consistency.json).

Three declarations with evidence in the frozen standard suite were
rechecked on the current checkout. Both README ownership and source-map
checks passed. The two native WAL variants preserved the corrupt data and
refused rebootstrap. The retained index preserves the older skipped WAL
observation and records all four current variants as passed.
[Exact selector rechecks](inventory/r5-retained-pytest-rechecks.json).

Two grouped runs on the current TS8 test source used the locked
pytest and pytest-asyncio versions. The first passed nine cases and
failed TS8 when the digest worker acknowledged zero events. The
disposable SQLite outbox retained the consolidation event with one
retry and a Grafx database-open error. The second group passed all
ten cases with an observer that only reads the outbox after a failed
assertion. Both runs remain in the evidence.

Two further grouped runs recorded native exceptions at the pool-open
boundary and passed all ten cases each. Each run observed 18 retryable
Grafx index-open errors during TS8. Those observations show that this
error also occurs during successful runs.

A subsequent worker-boundary trace captured `OSError 24` while reading
the Global Discovery backend binding. The test fixture now closes cached
Grafx participants between independent cases, after the previous case's
health probes have drained. The ten selected variants passed in two
grouped runs with the locked test stack. The instrumented run started
each case with zero cached participants and observed a peak of eleven
after a case. The tagged Community composition uses uncapped participant
residency. Long-lived Windows process behavior under handle pressure
still needs qualification.
[Current TS8 group results](inventory/r5-current-historical-failure-replay.json).

The retained indexes now record 14,383 all-passing declarations on the
current test files. The historical failure archive adds 251 distinct
exact-source passes. The frozen qualification verifier accounted for all
23,801 standard variants and the nonstandard verifier accounted for all
111 declarations outside standard collection, including the recorded
helper and authorized replacements. A03, A68 and A92 remain open for
the wider candidate audit.
[Inventory and source coverage](inventory/r5-current-inventory-consistency.json).
[Nonstandard verification](inventory/r5-nonstandard-test-declarations.json).

### Mockup Design System gate

The gate matrix now links the Board's Design System mode to the six pinned
Core declarations that resolve the effective Design System and enforce its
identity, version and evidence when a mockup is created, edited or
propagated. All six matched the current source, wheel and installed modules
after namespace relocation. A negative control changed the default from
Off to Blocking and the comparison rejected it.

The 20 Core and two transport tests passed. They cover the advisory audit,
blocking refusal before persistence, retained mockups and destination-Board
rules. The gate entry also links the earlier installed proof that the
configured mode and blocking behavior survived restart.
[Gate verification](inventory/r5-operational-gate-verification.json).

### Task validation thresholds and scenario evidence

The gate matrix records the four Board settings and matching Spec overrides
for Task validation. The field-by-field resolver returned the same result
for all 65,536 combinations tested against the pinned Core and the installed
Lite wheel. The earlier installed replay also tested outcomes at the exact
threshold and confirmed that different Board policies survived restart.

The current paired REST replay changed one limit per Board. Each edition
rejected the same scores with exactly one violation for confidence,
completeness or drift. The inclusive control reached Done. After restoring
the limits and restarting again, three fresh Tasks reached Done with the
same scores and the prior rejection records kept their original limits.
Repeated validation requests returned the existing assessments. The Tasks
were prepared in Validation on disposable stores, and no additional
completion gate fired in this replay.
[Installed Task validation](inventory/r5-task-validation-thresholds-verification.json).

The scenario evidence gate covers writes for automated, failed and passed
scenarios. The focused replay passed 106 Core and eight Community tests,
including the Board bypass audit and its effect on verified delivery evidence.
The source audit rejected two simulated regressions in the Task comparison
and the scenario bypass. A16 remains partial across the wider gate inventory.
[Gate verification](inventory/r5-operational-gate-verification.json).

### Test Card scenario limit

The gate matrix binds the Board's scenario limit to five pinned Core
declarations. All five matched the installed wheel after namespace
relocation. The comparison rejected a change that would refuse the exact
limit.

The previous wheel returned the native reason code for over-limit Card and
relation writes. The corrected wheel also returns the requested scenario
count, the Board limit and the remediation. REST and MCP returned the same
counts on creation, edit and linking. All six refusals preserved both sides
of the link. The limit of one survived restart, the control Board retained
three, and raising the first Board's limit to two allowed the link.

The two regression cases failed on the previous wheel and passed in the
ten-case installed suite. All 28 focused Core tests passed.
[Scenario limit evidence](inventory/r5-scenario-limit-board-verification.json).

### Community import-boundary oracle

The first Community group at 5ff971bc found that the Architecture table
recorded 1,614 public imports while the executable boundary audit counted
1,615. The extra import is a public Core contract used by the Lite MCP
planning read. The audit recorded zero private reach-ins.

The Architecture table and its reviewed Git blob now match the audit.
All 27 focused documentation and boundary cases passed with the corrected
table. The frozen qualification run retains its original failed result.
[Boundary recheck](inventory/r5-current-boundary-oracle-recheck.json).

### Installed cross-surface replay

On the wheel used for the frozen qualification run, the frontend audit found
all 736 original paths and matched 906 retained declarations. The REST audit
found 425 original registrations and 39 additions with recorded authority.
The installed OpenAPI hash matched the previous installed audit. All 290
native MCP names had a published destination or a formal removal, and the
Lite endpoint exposed 19 tools and eight resources.

The installed storage audit preserved all 1,043 SQLite objects from v408.
It verified every copy upgrade through v411 and checked 1,662 files against
the backup manifest after restore. The CLI refused to serve the v408
fixture, and the database copy was byte-identical after refusal. The audit
used disposable Board, Spec and Card data.

The three Code Traceability opt-in cases, the complete graph pipeline and
the 1,000-iteration release stress test passed. The stress test's JUnit is
retained. A later reporting step found more than one evidence file, so
individual execution counts per fault mode are absent from this replay.
Installed recovery is still being retested after correcting the isolated
checkout's line endings and moving the fixture environment outside the
source workspace. A68 remains partial and A92 remains pending.
[Replay evidence](inventory/r5-release-cross-surface-replay.json).

### Installed release and Delivery replay

The release artifact test passed with the frozen Lite wheel and verified
Grafx 0.0.8 in a fresh isolated environment installed offline. It checked
wheel member identity, SQLite recovery after a crash and under concurrent
initialization, five knowledge graph artifact families, init and restart,
the authenticated project read, the Board graph, full backup restore and
the public catalog of 19 tools and eight resources.

Chromium ran the Delivery journey on the installed SPA. The JavaScript
served by the runtime matched the wheel. The journey preserved four prior
evidence records and added exactly one human test record under `local-user`.
The disposable source fixture was byte-identical after the run. The browser
case used a deterministic embedding stub.

The PostgreSQL opt-in test passed against a disposable PostgreSQL 16.16
container. It checked `REPEATABLE READ` before the first dependency query.
The container was removed after the test.

The standard suite snapshot recorded 3,432 Core passes and one skip in 11
of 52 groups, and 618 Community passes and one failure in two of 26 groups.
The Community failure was the import-count assertion with a passing recheck
on the corrected documentation. A68 remains partial and A92 remains pending
while the remaining groups and external installed recovery are qualified.
[Release and browser evidence](inventory/r5-release-opt-in-replay.json).

### Opt-in execution evidence

The audit verified all 16 marked selectors in the frozen collection against
their JUnit identities and hashes. Fifteen passed on their original runs.
The failed installed recovery case reached the fixture path assertion and
passed in isolation with the required path marker and the same Lite and
Grafx wheels. The browser case also matched its nested Chromium result.

The fresh stress run recorded 1,000 iterations, 200 in each of the five
pinned modes. It recorded zero corruption, unexpected WAL truncation,
orphaned locks and purges without quarantine. The retained report was
recovered after the capture wrapper searched one directory too shallow.
The verifier rejected four negative controls covering the JUnit hash,
selector identity, duplicate results and stress mode names.
[Verified marked tests](inventory/r5-opt-in-marked-qualification.json).

The standalone two-basis My Board journey remains open for R5. Its
completed historical journal describes a split Core and Community build.
The configured historical process has ended. The R5 replay requires the
unified wheel and an isolated fixture for the same journey.

The installed R5 server exercised the two-basis verification sequence on a
generated Board, one shared scenario and four implementation obligations.
All 12 REST checkpoints matched the global and per-Card projections. A
failure on the second basis preserved the first basis. New passing results
restored credit only after association. Reset cleared current credit and
advanced the scenario generation. Both fresh associations retained their
credit after restart. SQLite readback confirmed six native acceptances,
five test associations and both original implementation records. Four
installed backend and 113 focused frontend cases passed.
[Installed two-basis Delivery replay](inventory/r5-installed-two-basis-delivery.json).

Chromium opened the disposable Board from My Boards after restart and
matched both Task matrices against the persisted Delivery results. Each
matrix rendered the current requirement and criterion titles with separate
Implementation and Verification columns. The served JavaScript matched the
wheel. Board graph activation returned HTTP 503 on the fixture, and the
first capture shows the Graph information notice.
[Task matrix captures and readback](inventory/r5-installed-two-basis-delivery.json).

On a separate copy of the two-basis fixture, Chromium submitted both native
human forms from the Task's Delivery tab. Each form exposed the description
and optional remaining work. Both writes returned HTTP 201 and generated
an audit receipt for the local human actor. The receipt hashes matched the
submitted content and intent. Exact replays returned the original receipts.
The update kept the Task in execution, and the delivery report moved it to
Validation using the existing technical assessment. Both receipts were
read back after restart. The prior Delivery records and verification
acceptances were unchanged. Two backend and 38 frontend tests passed.
[Installed human forms and receipts](inventory/r5-installed-human-delivery-verification.json).

### Frozen test collection census

The frozen pytest collection contains 23,817 variants across Core and
Community, including 16 marked opt-ins. Matching the relocated file, class
and test name accounts for 14,652 of the 14,763 pinned declarations. The
111 exceptions include 58 standalone acceptance methods, one installed
My Board journey, three native digest methods, the historical binary
scenario, the logging filename helper and 47 matrix-classified test changes.
The census links every exception to its existing evidence. The release
qualification report records the standalone acceptance and digest outcomes.

All 30,591 preservation index entries have evidence links. A03 remains
partial pending behavioral verification of the applicable entries. The
collection census records selectors and planned runs. Passing outcomes
remain in the separate test reports.
[Collection census](inventory/r5-current-pytest-collection-census.json).

### Installed Board Settings and planning policies

The installed replay saved and read back all 58 pinned Board Settings paths
after restart. The control Board retained its own settings. REST and the
assigned agent's `pulse_next` agreed on all 17 planning components, including
Policy Compliance, before and after restart. The replay exercised Board
overrides, resource propagation, an explicit Architecture exception and the
Task link remediation.

The first attempt used the older redaction expectation for the assigned
credential. The verifier now checks the full current projection. A16 remains
partial across the wider gate inventory.
[Installed policy replay](inventory/r5-current-board-policy-runtime-replay.json).

### Installed recovery after an interrupted build

The external installed recovery run passed seven of eight cases, including
Grafx materialization, resource reads over HTTP and both unusable worker
inputs. The hard-kill case stopped at its test-only directory guard before
signaling the process. The same selector passed on the same wheels with the
required path marker in an external disposable fixture. It verified that the
restarted worker adopted the interrupted build, charged the attempt and
completed recovery. All eight distinct cases now have passing results.
[Recovery evidence](inventory/r5-release-opt-in-replay.json).

The frozen Community suite's fourth group flagged a missing paired Core
path in the Card status scenario. SC18 passed after pointing the runner to
the relocated Core in the same candidate checkout. The native digest
population and acknowledgement methods also passed, including all 16
fault variants and eight commit-fence cases. The combined digest method
passed all 35 cases across five stages, including nine operational log
checks. The remaining standard suite groups are still running.
[Scenario and digest evidence](inventory/r5-release-opt-in-replay.json).

### Agents keyboard navigation

The control test opened Agents from the Header and found no named dialog.
The corrected modal uses the shared focus trap and returns focus to the
Header menu after Escape. All 60 focused frontend tests passed, including
the credential and Board Access cases. The complete frontend run passed
all 3,143 tests across 308 files.

Chromium exercised the exact installed wheel at 1,440 and 390 px. It opened
Agents with Enter, checked the initial focus and both Tab boundaries,
opened Board Access and returned to the Header on Escape. Every served
frontend manifest entry was checked, and all 27 diagram modules still
matched the pinned definitions after import rebinding. The wheel comparison
found 29 renamed build assets and byte-identical backend members. A62
remains partial for the rest of the interface.
[Agents keyboard evidence](inventory/r5-agents-keyboard-verification.json).

### Native graph relationship contract

The installed wheel matched the pinned Core's 11 node types, 16 relationship
names and 85 directed endpoint pairs. The runtime comparison checked 2,448
resolver cases, including missing hints and unknown relationship names.
`precedes` retained the four Entity and Bug combinations. The cognitive
`depends_on` relation retained its separate Decision-to-Decision endpoints.
All 60 focused tests passed across dependency persistence and projection,
physical Grafx layouts, related-context filters and native Spec relation
parity.

The installed Community and Lite replay passed the same 60 cases in each
edition across five test modules. The JUnit results cover Card dependency
ownership and removal, physical relationship layouts, related-context
filters, native FR/TR link projection, and queue reconciliation after
rebuild and replay. The test runs completed with optional timeout marker
and JUnit metadata warnings.

The tagged and current Lite adapters mapped all 85 directed Core pairs
to their exact physical Grafx Board tables. Both agreed with their
bootstrap manifests and the archived catalog. Each edition exercised
2,057 directed calls, rejecting 1,972 undeclared combinations. The
report links every logical relationship to its physical inventory IDs.
The adapter probe opened no stores. The separate catalog replay still
covers the tagged, initialized, installed and restored fixtures.

The current source audit replayed 1,280 pinned Python declarations and
found zero unreviewed KEEP changes in its scope. The only stale comparison
entry was the Git blob and line for the already classified Spec planning
reader. A02 and A04 remain partial for their wider acceptance scopes.
[Graph contract evidence](inventory/r5-current-graph-domain-contract.json) ·
[Declaration comparison](inventory/r5-pinned-declaration-results.csv).

### Packaging, POSIX permissions and planning rechecks

The F14 wheel build failed in the frozen Core run. Capturing the build
subprocess stderr identified a Python standard-library mismatch. Both the
dependency ownership test and the clean Core-only
import test passed with CPython 3.12.12 specified for the offline build.
The rebuilt wheel matched all 1,482 source members of the frozen package.

The local key suite passed all seven cases in a disposable Linux container,
including the POSIX permission case skipped on Windows. The container ran
the current source from a read-only checkout with networking disabled.

The pinned planning census wrapper passed on replay after its Community
child had timed out in the broader run. Its two child reports contain 73
Core passes and 129 Community passes.
[Qualification rechecks](inventory/r5-release-opt-in-replay.json).

### Complete replay of the pinned acceptance methods

The run at `5ff971bc` executed all 58 pinned acceptance methods across 88
child runs. Fifty-seven methods passed on the first run. The planning
census passed on the matched replay with the same selectors and launcher.
All 58 methods have passing evidence at that revision. The standard suite
reconciliation appears below. The full release acceptance remains open.
[Pinned acceptance reconciliation](inventory/r5-release-opt-in-replay.json).

### Installed Help Guide keyboard navigation

The previous wheel failed to wrap focus in Help from both the Header and
the Board's Checklist entry at 1,440 and 390 px. In the corrected wheel,
focus wrapped among visible controls, Escape restored the opener, and the mobile topic
selector could open Board Settings by keyboard. The guide now shows the
native default of three scenarios per Test Card. The two wheels matched
byte for byte across backend package members.

Three regression assertions failed before the correction and all 85
focused tests passed after it. The first full run recorded seven five-second
timeouts. The full replay passed all 3,145 tests in 308 files with five
workers and a 20-second timeout. Chromium used the installed wheel. The
HTTP probe checked all 79 manifest entries and the source comparison
verified 27 diagram modules. A62 remains partial for the rest of the
interface.
[Help keyboard verification](inventory/r5-help-keyboard-verification.json).

### Installed New Card keyboard and scenario-limit verification

The previous installed wheel focused the Title field, left its visible
label unassociated, lost focus outside the dialog and refused a fourth
scenario on a Board configured to allow four. Chromium reproduced these
behaviors at 1,440 and 390 px. The corrected form associated the visible
labels, restored focus to Add card on Escape or submit, and accepted up
to each Board's limit. The eight keyboard submissions each returned
201 and the stored Task, Test Card or Bug fields were read back through
REST. The focused regression also lowered the limit with the form
still open and confirmed that submission waited for the selection to
be adjusted.

The first installed replay reached a Task write, then the test driver
failed on a relative readback URL. A second run timed out after Board
navigation. The successful replay used an absolute URL and waited for
the selected Board and its seeded Task to appear before opening the
dialog.

Three assertions failed against the previous form and all 28 focused
tests passed after the correction. The full frontend suite passed 3,148
tests in 308 files. The wheel comparison checked all non-frontend
payload members for byte equality. The HTTP replay covered 79 manifest
assets and verified 27 diagram modules. A16 and A62 remain partial for
their wider acceptance scopes.
[New Card verification](inventory/r5-card-creation-keyboard-verification.json).

### Knowledge Graph Help and Global Discovery transport guidance

The previous wheel advertised more than 25 MCP tools in the Knowledge
Graph Help and identified a native operation as the Global Discovery MCP
equivalent. The current wheel documents the available Lite tools and
retained REST paths. At both viewport sizes, Chromium used the native
REST search route and ran the saved Board blockers query. A controlled
Working-layer row exercised the populated result panel.

Both wheels returned the same 19 tools, eight resources, and six
documented REST operations in the installed protocol checks. The
package replay verified 79 served assets. The 1,406 non-frontend
payload entries matched the previous wheel. The declaration audit
found no changes among 917 retained frontend declarations in 60 files.

Five assertions failed on the previous frontend. The first candidate
test run hit a five-second timeout in a separate Resource Gate Help
case. All 27 focused tests passed with the 20-second timeout. The
browser reused the previous server after its startup took longer
than the driver allowed. A separate transport check confirmed the
candidate after the browser returned its results and closing the
test browser timed out.
The full frontend suite passed 3,149 tests in 308 files.
The wheel replay passed 10 MCP Card, Task link and host tests.
It loaded all three adapter modules changed after the standard suite's
frozen revision from the wheel installation.
[Knowledge Graph guidance evidence](inventory/r5-knowledge-mcp-guidance-verification.json).

### Standard test collection and terminal reports

The frozen Core and Community standard plans contain 23,801 cases in
78 groups. All 78 groups have terminal reports. The audit checked every
collected test identity against the JUnit results and verified the JUnit
and log hashes.
Core group 028 recorded a failure and a teardown error for one identity
while the disk was full. The reconciliation preserves both observations
and counts the identity once as an error.

All 52 Core groups are terminal. The standard outcomes record 15,819
direct passes. The follow-up audit verified six passing replays, five
Community writer-adapter counterparts and nine authorized unified-wheel
replacements. These cover all 15,839 frozen Core cases. The 26 Community
groups recorded 7,949 direct passes and 13 case-specific passing replays,
covering all 7,962 cases. The verifier rejects changed JUnit hashes and
unrelated passing selectors.
With a replay removed, it identifies the exact unresolved case.
[Standard follow-up reconciliation](inventory/r5-standard-followup-reconciliation.json).

Community group 018 reported 317 passes and one Test Card projection
failure. The native materialization health probe reached its deadline
and deferred the graph write. The exact case passed in isolation using
the same frozen checkout, wheel and test environment.
[Test Card projection replay](inventory/r5-card-children-native-parity-recheck.json).

Community group 019 recorded 315 passes and five outbox-wrapper failures.
The standard launcher omitted `OKTO_PULSE_CORE_REPO`, which those wrappers
require before they run their scenarios. Adding the pinned v0.4.3 Core
checkout allowed all five exact selectors to pass on the frozen candidate.
The original failures and the five passing replays stay linked to their
respective JUnit reports.
[Paired Core outbox replay](inventory/r5-outbox-paired-core-recheck.json).

Community group 020 passed all 314 standard selectors on its first run.
The collection excluded the separately qualified offline installation case.
[Group 020 terminal evidence](inventory/r5-current-standard-qualification.json).

Community groups 021 through 026 passed all 1,711 standard selectors on their
first runs. The audit matched every selected identity and the original JUnit
and log hashes.
[Terminal evidence for groups 021 through 026](inventory/r5-current-standard-qualification.json).

The Core 028 replay matched all 303 selected case identities and
recorded 301 passes and two Health failures. The two assertions also
failed in a focused run. Tracing the native probes showed the test
could receive an unevaluated read or a previously cached observation.
The test now waits for an evaluated probe completed during the lookup.
All seven native parity tests passed, including the two failure cases.
The native 0.3-second probe deadline is preserved.
Core 041 reported 300 passes and eight skips in the legacy split-wheel
and offline wheelhouse cases. Each skip now links to its authorized M01/R07
replacement on the current Lite wheel. A fresh Python 3.12 environment
installed 122 hash-pinned dependency wheels with the index and cache
disabled, then ran the Lite CLI, restart and restored-backup checks.
The isolated Core imports passed with the Lite runtime fenced. The
auditor accepted the built metadata and blocked a copy with `asyncpg`
reintroduced. The frozen outcomes remain visible.
[Current offline qualification](inventory/r5-unified-offline-install-verification.json).

The historical qualification wheel was removed during build cleanup.
Rebuilding its recorded commit produced a different archive digest.
The eight M01/R07 packaging counterparts and AF41 were verified against
the separately authenticated current Lite wheel. A clean Python 3.13
installation used 122 hash-pinned dependency wheels with cache and index
disabled. The installed runtime passed restart and backup restoration,
and the ownership gate audited the manifest, lock, source, ledger and
wheel. The follow-up register preserves the previous artifact references.
[Current offline replay and provenance](inventory/r5-unified-offline-install-verification.json).

The replay of Community group 014 matched all 315 case identities. It
recorded 313 passes and two failures, one in the Health test's elapsed
time assertion and one at the native history rollback deadline. The
summary uses these replay outcomes and retains the original 288 passes,
23 errors and four failures. Both replay failures have verified passing
follow-ups. A group replay
with a missing, unexpected or duplicate identity or an interrupted run
leaves the original outcomes in the summary.

The snapshot separates skipped cases from passes. Focused packaging,
POSIX and documentation rechecks remain linked to their original
evidence. A68 remains partial.
[Standard qualification reconciliation](inventory/r5-current-standard-qualification.json).

The follow-up register links 29 original nonpassing cases to their verified
results without changing the frozen JUnit outcomes. Five Core filesystem
cases have passing counterparts in the pinned Community adapter suite.
All five adapter counterpart selectors passed again on the current checkout.
[Writer adapter recheck](inventory/r5-retained-writer-adapter-verification.json).
The current unified wheel passed the AF41 ownership ledger and the offline
F14 install. The first AF41 invocation selected the legacy split-package
profile through explicit arguments. The replay used Lite detection and
checked the manifest, lock, source, ledger and wheel with zero findings.
The register also records the focused results for both Community 014
replay failures. All five Health tests passed. The rollback test
restored the original commit history and cursor with the same 120-second
restore budget. The focused results preserve the failures observed
during the full-group replay.
Core 043's rollback scenario passed with the two legacy v0.4.2 packages.
Community 017's dependency check passed with the declared Grafx source
checkout. Both rechecks executed the original frozen selectors.
[Standard case follow-ups](inventory/r5-standard-case-followups.json).

### Execution evidence for pinned Python tests

The execution audit matches 14,763 pinned test declarations against the
frozen collection by module, class and test name. It checks every standard
variant at each matching selector against terminal JUnit results or a
verified case-specific follow-up. All standard variants are covered for
10,163 Core declarations and 4,474 Community declarations. Another 111
declarations have no matching selector in this collection, and 15
declarations have only opt-in variants. The standalone and opt-in reports
provide separate execution evidence.

The ledger records which test files changed after the frozen run. The
summary also records the three changed backend modules, so the results can
be used alongside the focused installed-wheel replay. A03 and A68 remain
partial.
[Execution audit](inventory/r5-pinned-pytest-execution.json) and
[per-declaration results](inventory/r5-pinned-pytest-execution.csv).

### Pinned Python declarations outside standard pytest

The supplemental audit resolves all 111 declarations outside the standard
collection. It verifies the passing child reports for 58 standalone
acceptance methods, all stages of three Digest unittests, and the installed
historical R6.4 journey. It binds 48
declarations to separately observed counterparts within the change matrix.
The remaining resolved declaration is the portable log filename helper.
Both source versions explicitly exclude it from pytest discovery, and the
same helper passed its filesystem portability test. The 15 declarations
collected only under opt-in markers account for all 16 marked cases.
[Supplemental execution reconciliation](inventory/r5-nonstandard-test-declarations.json)
and [reviewed source counterparts](inventory/r5-pinned-outside-standard-review.json).

The original completed R6.4 journey used separate Core and Community wheels.
Its source plans and exact A/B Git blobs match the recorded build. The
archived QA database contains the original A/B targets,
executions, and implementation records. The current Lite wheel refused
its format 408 copy because two delete triggers differed from the
registered schema. A separate QA copy aligned those trigger definitions
and passed each explicit upgrade to format 411. The fingerprints of all
168 original tables and the archived database hash stayed unchanged.
The installed Lite replay ran all 11 checkpoints through REST and the native
Task delivery UI on a disposable copy. It verified the original edition 3
Spec, A/B Target, execution and contribution bindings, six fresh demonstration
results, five exact associations, and both human forms with native receipts.
The intentionally failed B observation affected only its business rule.
Scenario reset invalidated both bases, and fresh associations restored them.
All 47 earlier ledger records remained unchanged. The test verified the
unified wheel and its served frontend assets and rechecked the original store
and archive hashes after the run.
A03 and A68 remain partial for the wider preservation audit.
[Historical A/B evidence](inventory/r5-historical-r6-fixture-evidence.json),
[Lite two-basis replay](inventory/r5-installed-two-basis-delivery.json) and
[Lite human forms](inventory/r5-installed-human-delivery-verification.json).

### Current release artifact across UI, REST, MCP and storage

The audit matched all 1,486 installed wheel members byte for byte.
The frontend retains all 736 original source paths and 917 unchanged
declarations in changed modules. The full frontend replay reported
3,149 passes. The three backend members changed after the frozen
standard run have 10 focused installed-wheel passes.

All 425 original REST registrations remained present. The 464 application
registrations and OpenAPI contract matched the frozen wheel, as did the
crosswalk for 290 native MCP tools. The live smoke confirmed 19 public
tools, eight resources and an authenticated Project read on the current
wheel after restart and after a full restore.

The same run verified 1,681 backup files. Its SQLite replay preserved
all 1,043 tagged schema objects through three copy upgrades and found
the 15 classified additions. Startup declined the disposable v408 store
without changing its database or file list. The audit used disposable
homes throughout. A92 remains pending for the full functional audit.
[Release cross-surface replay](inventory/r5-release-cross-surface-replay.json).

### Tagged Sigma canvas inventory

Four rendered Sigma surfaces now link directly to their tagged source
declarations and capture checksums. The bindings cover the populated
canvas, the hover tooltip, the quick preview and the node detail panel.
The tagged UI inventory now binds 60 declarations to 41 captures.
A02 remains partial across the remaining inventory.
[Tagged UI capture catalog](inventory/ui-baseline-captures.json).

### Architecture transport delegation recheck

Core group 036 exposed a module-wide assertion that matched a helper in
the pinned MCP server. The pinned architecture handlers already called
the shared architecture use cases. The adapted test keeps the three
service-catalog checks and verifies the named handlers in the retained
native MCP, REST and Lite MCP paths. The rest of the test module and
the application paths used for architecture were preserved.

The recheck passed all 54 selected Core tests and both Community tests.
The Community cases round-tripped architecture and mockup data through
the retained transports, including edits, stored revisions, diagram
payloads, propagation and readback.
[Architecture delegation evidence](inventory/r5-architecture-delegation-replay.json).

### Knowledge Graph node details keyboard navigation

Two regressions reproduced the focus remaining behind the node dialog
and Back sitting outside its Tab cycle. The focused frontend replay
passed all 48 tests after the correction. Chromium at widths of 1,440
and 390 px verified focus on open, forward and reverse Tab, Back to
the preceding node and return to Show more on Escape. The browser
used reproducible synthetic graph nodes in the graph list view.

The packaged frontend rebuilt successfully. All 1,406 other wheel
members covered by the comparison are byte-identical, and the source
audit verified 919 retained declarations and 27 diagram modules.
The full frontend run passed all 3,151 cases. Installed OpenAPI
registrations and the MCP crosswalk matched the preceding wheel.
A62 remains partial for the wider interface.
[Node details verification](inventory/r5-kg-detail-keyboard-verification.json).

### Global Discovery result navigation

The installed search has a named query field and a focusable title in
each semantic result row. At 1440 × 1000 and 390 × 844, Tab reached the
title with a visible focus indicator. Enter and Space opened one node
dialog per activation, and Escape returned focus to the title. Both
installed builds opened the node through a click on its row. The
result and node details used controlled responses. A separate query
reached the real Global Discovery REST endpoint in both builds and
returned HTTP 200. The component test opened a result in its own board
and kept the query. All 27 focused tests and all 3,151 frontend tests
passed.

The wheel audit verified the 80 packaged frontend files, all 79 served
assets and 27 diagram modules. The 1,406 package members outside the
frontend and wheel record matched the preceding wheel byte for byte.
The installed registry replay checked 464 REST registrations and 19
public MCP tools. The tagged Graph Controls and Refresh capture
bindings bring the reviewed census to 62 declarations across 42
screenshots. A02 and A62 remain partial.
[Search verification](inventory/r5-global-search-keyboard-verification.json) ·
[Tagged capture bindings](inventory/ui-baseline-captures.json).

### Persisted graph query deadlines

The installed Grafx Analytics route ran the same read on two disposable
Boards. After editing one Board to 100 ms, it returned the tagged
`graph_query_timeout` problem under a controlled 250 ms elapsed clock.
The control Board kept its 1,200 ms budget and completed the query.
Requesting 30 seconds could not widen either Board's limit. Requesting
100 ms on the control Board produced the same timeout. Both settings
and outcomes persisted across restart. Restoring the edited Board's
longer budget restored the successful read. A zero budget returned 422
and preserved the valid value.

The shipped route and error mapping matched the pinned Community
declarations. Ten focused transport tests passed using the installed
packages. A16 remains partial for the wider gate inventory.
[Installed graph deadline verification](inventory/r5-kg-query-timeout-verification.json).

### Bug Learning and guideline transition gates

The gate matrix now binds Bug Learning closeout and guideline compliance
to their original declarations, configuration controls, and tests. The
current wheel contains all eight compared declarations. Both evaluators
match the pinned source after namespace relocation. The installed
registry has all 13 original guideline-gated edges and the two authorized
additions for Refinement and Spec review. The source audit rejected
changes that would require Learning in Advisory mode or bypass guideline
enforcement on mutation.

Ten installed Bug closeout tests covered Advisory and Blocking modes,
atomic writes, and no partial closeout on rejection. Two source preview
tests verified that the required Learning input is shown without a write.
The installed guideline runs passed 18 evaluator cases and 31 cases
covering Spec readiness, allowed-transition preview, and REST and native
MCP mutations. The installed Spec replay used the repository's async
fixture configuration. The wider inventory and gate acceptances remain
partial.
[Operational gate verification](inventory/r5-operational-gate-verification.json).

### Knowledge Graph Help keyboard and mobile layout

Chromium at 1440 × 1000 and 390 × 844 exercised the graph toolbar,
the empty-state help button, and the question-mark shortcut. The titled
dialog takes focus, disables the graph's controls, and contains the Tab
cycle. Closing help restores the opener. The next Escape closes the
graph. Topic selection works by keyboard on both layouts. The mobile
reading area measured 99% of the dialog width, up from 36% in the
preceding wheel. The preceding build's dialog source matches the
Community tag. Both builds ran on disposable Boards.

All 18 focused tests passed, and the full frontend suite passed all
3,152 cases. The installed wheel matched the 80 packaged frontend
files and served all 79 assets. The registry replay
preserved 464 REST registrations and 19 public MCP tools. A62 remains
partial for the wider interface.
[Knowledge Graph Help verification](inventory/r5-graph-help-keyboard-verification.json).

### Graph controls resize and persistence

Chromium reached the separator by Tab at 1440 × 1000. The divider
exposed its preferred width and its relationship to the controls panel.
Arrow keys changed the rendered width, Home and End enforced the 180
and 520 px limits, and Enter restored the default 256 px. Reloading
the installed app restored the keyboard-selected width. Both builds
supported pointer resizing and double-click reset.

At 390 × 844, collapse and expand transferred focus to the visible
control and preserved the desktop width preference. A focused component
case also verified persistence when the last mouse move and release
arrived together. All 18 focused tests and all 3,153 frontend tests
passed. The wheel matched 80 packaged frontend files and served 79 assets.
The 464 REST registrations and 19 public MCP tools matched the preceding
wheel. A62 remains partial for the wider interface.
[Graph controls verification](inventory/r5-graph-sidebar-keyboard-verification.json).

### Vitest cases on the pinned tag and wheel 68b0bb61

The pinned Community tag passed 3,105 Vitest cases in 305 files. The
frontend in wheel `68b0bb61` passed 3,153 cases in 308 files, including all 305 pinned
Vitest files. The runs used the same lockfile. The comparison checks the Git
trees, JUnit results, terminal summaries, and current package hash.

There are 3,065 occurrences with the same file and full test title. Of
these, 2,396 belong to byte-identical test files and 669 belong to changed
test files. The comparison counts repeated titles by occurrence and does
not use equal titles in changed files as proof of equivalent assertions.
Source review of 40 titles found 11 passing counterparts and 27 changes
covered by the approved matrix. Two original behaviors need focused
verification. These are the guideline editor's write guard for a malformed
metric target and the Agents modal's reveal-once buffer when My Agents
refreshes while the modal is open. The inventory also lists 25 pinned
files outside Vitest for separate browser and exploratory qualification.
A03, A04, A61 and A68 remain partial.
[Vitest comparison](inventory/r5-current-frontend-test-reconciliation.json)
and [reviewed source and assertions](inventory/r5-current-frontend-case-review.json).

### Guideline revision guard and the Agent list refresh

The pre-fix editor enabled the revision button after a title edit on a
loaded revision that contained an unsupported metric target. The corrected
editor still displays the historical target and blocks the write, reports
the reason, and keeps text revisions available for supported history.

The Agents test also exercises returning read authority while the modal
stays open. The credential stays hidden during denial. After the second
list request returns, the modal still offers the previously revealed key
and uses it in the copied configuration.

All 51 focused cases and all 3,155 Vitest cases passed on the new checkout.
The Agents test ran under its original tag title. The Guideline test ran
under the updated editor group. The current comparison finds 3,066
same-title occurrences and reviews the remaining 39 original titles against
12 passing counterparts and 27 authorized changes. It still lists 25
original browser and exploratory files outside Vitest.
[Current Vitest comparison](inventory/r5-frontend-regression-fidelity-reconciliation.json).

The new wheel retains all 1,406 non-frontend payload members byte for byte.
The install verified 1,486 wheel members, and its app served all 79 manifest
entries. The diagram check matched 27 modules after resolving generated
chunk names. The installed smoke confirmed 19 public MCP tools, eight
resources, and an authenticated Project read after restart and backup restore.
Full feature acceptance remains open.
[Test and package evidence](inventory/r5-frontend-regression-fidelity-verification.json).

### Canvas cases outside Vitest on the current tree

All nine cases in the five Canvas files passed. Seven ran with the standalone
Vite fixtures. The two Delivery cases require the native REST fixture and
passed through its Python integration on a disposable SQLite database. That
integration also checked the saved association, idempotent replay and agreement
between native REST and MCP after the write.
[Canvas test evidence](inventory/r5-native-delivery-canvas-verification.json).

### Reconciliation of all tagged browser files outside Vitest

Playwright collected all 25 original files using the same lockfile on both
trees. The tag declares 52 cases and Lite declares 55. The per-case ledger
maps 39 cases by file and full title and reviews the other 13 original
titles against their source and browser counterparts. The first Lite run
exposed a stale Knowledge Graph Help locator. The Help dialog was visible
in the page, and both tests passed after using its accessible dialog name.

The current replay passed 52 cases across the installed wheel, visual
snapshots and standalone fixtures. The three imported Archives and
Historical Context cases still fail and point to controls and routes absent
from the executable tag. Their original failures and the tagged source
checks are recorded. The scoped replay on the tag used the standalone test
fixtures with no API backend. It recorded five passes and eight failures,
including the same three imported cases. The installed Delivery case verified the actual wheel
entry point, retained earlier evidence, and persisted one new association
on a disposable copy. The browser record supplies the JUnit and terminal
logs for each group. The wider preservation audit remains open.
[Browser declarations and execution evidence](inventory/r5-pinned-browser-declarations.json).

The current consistency verifier checked all 30,617 matrix identities and
matched 844 PNG captures to the UI report. It independently replays the
matrix and checks the classifications in all 433 REST registrations and
3,762 UI declarations. The UI inventory now carries the approved
justifications for 232 modified declarations. The old export failed the
new check at the first mismatched declaration. Regeneration preserved every
source path, symbol, API reference and baseline capture binding.
[Current inventory consistency](inventory/r5-current-inventory-consistency.json).

### Board settings and gate decisions on the current wheel

The current installed wheel preserved all 58 tagged Board Settings schema
paths after restart on a disposable home. The replay exercised seven
coverage overrides and seven further planning policy edits. The scoped
decisions agreed between REST and `pulse_next`, and the control Board
retained its settings. The test rejected invalid policy values and an
outdated Flow Health edit. Restoring the Task-link policy reintroduced the
blocker until the test added the missing link through MCP.

The current source passed 108 Checklist and Spec validation backend cases
and 36 cases for Board Settings, Spec Checklist, Help and the REST client.
[Installed Board Settings replay](inventory/r5-board-settings-runtime-verification.json) ·
[Checklist regression reports](inventory/r5-checklist-gate-board-settings-verification.json).

The installed Checklist replay started with the tagged Advisory default.
Native REST edits selected Blocking, Advisory and Off in turn. Only Blocking
required a receipt, and the other modes returned their respective native
reasons. A stale edit returned HTTP 409 and left both binding histories
intact. After restart, the three admitted Spec editions still used their
original bindings, and a fresh Spec used the persisted Off mode. A read-only
query of the disposable SQLite store matched all four edition snapshots and
the edited and control Board histories. A16 remains partial for the other
gate families.

The paired installed replay exercised the native admission state in each
edition. Community freezes the Checklist binding at Approved and Lite
freezes it at Review under M03, M04, M08, R01 and A1-06. Both rejected
an attempt to start the frozen Blocking Checklist against the Board's
current Off binding with HTTP 409. A ten-item passing receipt satisfied
the Blocking gate in each edition. After restart, the receipt remained
current, the three admitted Specs retained their respective bindings,
and a fresh Spec inherited Off. Read-only SQLite checks found four
binding snapshots, one execution, one receipt and ten item results in
each disposable store.
[Installed Checklist mode and persistence evidence](inventory/r5-checklist-gate-board-settings-verification.json).

### Task Validation inheritance on the installed wheel

The current wheel returned the same effective Task Validation policy and
field sources through Card REST and authenticated MCP context in 15 paired
reads. Two Tasks on the edited Spec kept its explicit `false` and zero
overrides while inheriting the Board's changed completeness threshold. A
Task on a second Spec inherited all four Board values. The edited policy
survived restart. Setting the overrides to `null` restored Board inheritance
on both Tasks. All writes used the public REST API in a disposable home.

The resolver is byte-identical to the pinned Core source. Fifteen Core,
six Community and 152 frontend cases passed. The source audit reviewed
all 5,338 pinned files with zero unresolved KEEP or distribution moves.
[Threshold and inheritance evidence](inventory/r5-task-validation-thresholds-verification.json).

A second installed replay prepared an in-progress Spec on a copy of the
disposable fixture. Both linked Tasks started through REST. With Task
Validation required, completion returned HTTP 409 and identified the missing
scenario. Disabling the Board switch allowed the same request to finish the
first Task. Restoring the switch returned the same blocker for the second
Task, which stayed in progress. The disposable source database hash matched
before and after the copy. A16 remains partial for the wider gate inventory.

### Test Card coverage and delivery policy

The installed replay used matching Test Cards on two disposable Boards.
With Advisory delivery and Test coverage enabled, REST and MCP refused
Done while the linked scenario was still unrun. Skipping Test coverage
made the completion gate advisory. Changing delivery to Blocking restored
the requirement and both transports refused Done again. The refusals
left the Card unchanged.

After restarting with Advisory delivery and the saved coverage bypass,
REST and MCP completed separate Test Cards on the edited Board. Both
scenarios remained unrun with zero completed validation. The control
Board kept its original settings and still rejected Done. The preview
and guide agreed on the Done edge and the scoped progress decision.
The guide's three suggested actions stayed the same across those policy edits.
The fixture prepared two disposable Specs in progress before testing
Card admission. Twelve installed Python cases, three pinned Core cases
and 43 frontend cases passed. A16 remains partial for the wider gate
inventory.

The current installed replay started two Specs through native REST and
kept Test coverage required on both Boards. The three unrun Test Cards
showed the same blocker in REST and `pulse_next`. The REST scenario
endpoint refused an unauthenticated result for each declared verification
method. Two explicit `pulse_report_progress` results raised their Cards'
validation from zero to 100% and cleared the blocking coverage gate.
After restart, one Card completed through REST and the other through MCP.
The untouched control remained in progress with the same blocker. A read-only
SQLite check confirmed both declared results and preserved the authored
scenarios' Ready status.

[Installed Test Card coverage verification](inventory/r5-test-card-coverage-policy-verification.json).

### Done in the Lite progress guide

The previous Test Card replay found an admitted Done transition below the
three suggested actions. The current installed guide recommends Done first
when native admission and current scope allow it. Reporting the unrun
scenario remains visible. A Blocking policy and the unchanged control
Board kept the same recommendations and rejected completion.

After restart the edited Board kept the recommendation and both transports
completed separate Test Cards. Both scenarios remained unrun with zero
completed validation. The new ordering test failed on the previous wheel
and all 45 focused cases passed on the current one. The wheel comparison
found one changed payload member, the progress guide module.
[Installed recommendation evidence](inventory/r5-pulse-next-done-priority-verification.json).

### Keyboard navigation in the installed Diagram Canvas

Chromium opened a native Excalidraw import from Spec Resources on the
installed wheel at 1440 × 960 and 390 × 844. Shift+Enter opened element
details, Tab and Shift+Tab stayed inside the dialog, and closing it returned
focus to the selected shape. Escape closed details, then fullscreen, then
the parent Spec. Delete inside details left the underlying diagram intact.
The keyboard sequence issued no content writes and both native REST reads returned identical
architecture designs.

All three tagged canvas cases, three supplemental cases and 3,155 frontend
unit tests passed. The wheel served the 79 declared frontend files and
retained byte equality for 1,406 members outside the frontend. A62 remains
partial for the wider accessibility surface.
[Keyboard and package verification](inventory/r5-architecture-keyboard-verification.json).

### Tagged and installed legacy architecture canvas

The paired Chromium run matched the imported Excalidraw payload across the
tag and installed Lite. It captured six states per edition and checked
that both REST designs were unchanged after navigation. The tagged
fullscreen button required keyboard activation at 390 px. The installed
regression reproduced the clipped button on the previous Lite wheel and
passed pointer entry, entity details and exit at 390 and 320 px on the
corrected wheel. The expanded desktop layout retained three columns.

The UI inventory now binds 64 tagged declarations, including
the architecture workspace and editor. The installed wheel verified
1,486 members and served 79 frontend files.
The wheel retained byte equality for 1,406 members outside the frontend.
All 3,155 frontend tests passed with the established 15-second timeout.
The initial five-second run timed out in two tests, and both passed on
focused replay.
Six canvas browser cases also passed. A02 and A62 remain partial for
the rest of their respective surfaces.
[Legacy architecture evidence](inventory/r5-architecture-legacy-pair-verification.json).

### Native ambiguity policy in the installed progress guide

On the previous installed wheel, Ideation and Refinement completion returned
an aggregate transition gate. The current `pulse_next` also identifies the
native ambiguity gate and reports its Board limit, effective state and reason.

The installed replay used two disposable Boards with equivalent subjects and
a score of 4. A maximum of 3 blocked both native transitions. A maximum of
4 allowed both and exposed the matching ready state in REST and MCP. Turning
the first Board's gates off persisted across restart and allowed completion
on the original assessment edition. The second Board retained its settings.
The replay also verified the missing-assessment outcome.

All 42 native cases and 18 transport cases passed. The installed listener
listed 19 tools and eight resources. The crosswalk and REST registration
checks covered 290 pinned names and 464 registrations. A16 remains partial
across the wider gate inventory.
[Public ambiguity gate evidence](inventory/r5-public-ambiguity-gate-verification.json).

### Current installed artifact and frontend CI evidence

The default CI declaration and packaged diagram comparisons rejected stale
evidence on the current frontend. The refreshed records match both Git
blobs, all 920 checked KEEP declarations and the 27 packaged diagram
modules. The original comparisons passed against committed evidence. The
installed app served all 79 Lite frontend files.

The same installed artifact kept all 425 baseline REST registrations. Its
served OpenAPI matched the measured registry, and all eight framework
routes responded. The MCP listener listed 19 tools and eight resources,
and the crosswalk resolved all 290 pinned names.

The storage replay booted from a full backup with 1,681 verified files.
The disposable SQLite copy upgrades retained 1,043 baseline objects and
refused to start directly from format 408. The fixture checksum stayed the
same. The aggregate behavioral qualification under A92 remains open.
[Current artifact verification](inventory/r5-release-cross-surface-current.json).

### A61 completed on the current frontend

All 736 pinned frontend source paths are present. The source review matched
920 KEEP declarations in changed files. The 22 absent declaration names or
export aliases each have an approved delta and a reviewed counterpart or
effect.

The pinned Vitest run had 3,105 passing cases. The exact Lite frontend
had 3,155 passes. The reconciliation matches 3,066 occurrences by file
and title. It reviews the 39 remaining original titles as 12 passing
counterparts and 27 authorized changes. Every pinned Vitest file appears
in the Lite results.

The current replay covers all 25 original browser files outside Vitest.
It passed 52 retained cases and all three supplemental diagram keyboard
cases. The three imported Archives and Historical Context cases still
reproduce the failures recorded on the pinned tag. Their controls and
routes are absent from the original product. The current Delivery case
verified the served wheel, associated authentic proof and preserved
earlier evidence. The harness waits for the fixture's first native
projection before Coverage takes its initial snapshot.

A61 passes. A62 and the aggregate behavioral qualification under A92
remain open.
[Current frontend preservation audit](inventory/r5-current-frontend-preservation.json).

### Tagged REST handler inventory

All 425 application registrations now link to the exact handler source in
the Community tag across 46 modules. The checker matched 410 decorators
and reconstructed 15 Quality and Validation Cycle factory registrations.
Each entry identifies its documented or explicitly registered success
status. It also traces calls to 176 local helpers, alongside the existing
route dependencies and OpenAPI schemas. The hidden Delivery requeue retains
its registered HTTP 202 status.

Python 3.11 and 3.13 generated byte-identical handler catalogs. The
verification rejected a changed decorator method, a changed generated
handler name and a missing successful response. CI replays the bindings as
part of the 30,612-entry inventory check. A02 remains partial across the
wider inventory.
[Source and verification evidence](inventory/r5-baseline-rest-handler-bindings-verification.json).

### Current CI and installed wheel verification

The CI comparisons against the v0.4.3 Community tag cover 920 KEEP
declarations and 27 packaged diagram modules. The evidence now points to
the current Architecture component blobs and embedded frontend tree.
All 79 manifest assets matched the installed HTTP responses. The full
Vitest run passed 3,155 cases on the same frontend source and bundle trees.

The installed wheel exposed 464 REST registrations and 19 public MCP tools.
The MCP crosswalk accounts for the 290 tools in the pinned Core registry.
The live probe matched the registered OpenAPI schema and verified eight
framework responses, eight MCP resources and all 38 tool schema directions.
Twelve installed Python cases and 35 retained Core source cases covered the
reviewed backend and test changes. Chromium verified the installed Delivery
flow with a disposable database copy and preserved four prior evidence records.

A04 and A68 remain partial, and A92 remains open for aggregate acceptance.
[CI and installed wheel evidence](inventory/r5-current-ci-and-installed-candidate-verification.json).

### Current installed storage replay

The installed wheel verified a full backup of 1,681 files and restarted
successfully from the restored home. A separate offline restore matched
all 937 recovered files byte for byte, including the upload and both the
Board and Global Discovery Grafx catalogs. A second restore to the same
destination was refused.

SQLite retained all 1,043 baseline schema objects. The public `upgrade-copy`
command preserved the populated fixture through formats 408, 409, 410 and
411, with the source checksum intact at each step. The installed runtime
refused to start from the unsupported baseline copy. All 87 focused storage
tests passed using the installed package. All databases used for this
replay were disposable fixtures. A92 remains open for the wider audit.
[Installed storage replay evidence](inventory/r5-current-installed-storage-replay.json).

### Current Board policies and Decision planning

The installed wheel read back all 58 tagged Board Settings paths after
restart. The replay compared REST and `pulse_next` through seven coverage
override edits and seven further planning policy edits. The control Board
retained its original settings.

Two additional disposable Boards each had an active Decision with no
verification plan. Both transports reported the same blocking result.
Saving the legacy `skip_decisions_coverage_global` switch left that result
in place. Adding a scoped inspection plan through `pulse_decision_save`
cleared the gate on the edited Board. The control Board remained blocked
after restart, and the decision reads left both Specs intact.

The tagged Decision planner and admission predicate matched after the Core
import relocation. Fifteen installed Community tests and four Core source
cases passed, including promotion refusal and rollback with Spec validation
enabled and disabled. A16 remains partial across the wider gate inventory.
[Decision planning policy evidence](inventory/r5-current-decision-planning-policy-verification.json).

### REST recovery from evidence conflicts

Decision review and Delivery evidence conflicts now return a `GET` action
scoped to the affected Board and Spec. Both regression cases previously
returned retired MCP tool names. On the installed wheel both follow-up
requests returned HTTP 200 and matched the retained native projections.
The rejected writes left the stored review and Delivery records intact.

All 74 focused installed cases passed. The wheel comparison found one
changed runtime module. The installed registry still exposed 464 REST
registrations and 19 public MCP tools, and its OpenAPI schema matched the
previous wheel. A92 remains open for wider behavioral acceptance.
[REST recovery evidence](inventory/r5-evidence-error-rest-remediation-verification.json).

### Typed Delivery closeout recovery

Card and Spec completion refusals return an authenticated REST readiness
action for the assessed scope. The Card action includes its Card filter.
Both actions returned HTTP 200 with `Cache-Control: no-store` after the
native worker published readiness in the disposable fixture. A rejected
atomic report returned the existing Card detail path with its gate details
and created no Delivery record. The native Core error envelope retained
the original diagnostic and MCP action.

All 56 focused tests passed on the installed wheel. The replay also
reproduced a separate readiness read failure before projection publication.
[Typed delivery recovery evidence](inventory/r5-typed-delivery-closeout-rest-recovery-verification.json).

### Readiness retry actions and requeue conflicts

The installed REST response for pending readiness kept HTTP 503 and the
native pending reason. Its `GET` action preserved the Card, verification
phase and page size and returned HTTP 200 after the worker published the
projection. An expired snapshot returned HTTP 409 and offered a fresh page
with the same filters. Invalid summary and projection queries recovered
through their respective REST reads.

Both requeue routes returned HTTP 409 for a stale revision and pointed to
the current projection. Following that action kept the terminal job and
its requested revision intact. All 50 focused installed tests passed.
The OpenAPI schema and the 19 public MCP tools matched the prior package.
A92 remains open.
[Installed readiness recovery evidence](inventory/r5-readiness-rest-retry-verification.json).

### Card resume follow-up actions

The installed REST resume response now points to five kinds of retained
REST reads and the public `pulse_read` Card gate context. The ledger and
progress links returned HTTP 200 and `Cache-Control: no-store`. The
related Test Card ledger kept the Test Card identity from the verification
plan. The paired REST and native read preserved the same resume data
outside the follow-up entries.

A multibyte resume response stayed within 128 KiB. Its progress cursor
returned the remaining checkpoint without skipping any of the 21 records.
All 26 installed tests passed. A92 remains open.
[Installed Card resume evidence](inventory/r5-rest-card-resume-follow-up-verification.json).

### Readiness diagnostic actions in REST and the UI

The successful REST readiness summary and issue detail now expose the
retained REST operations for the five action kinds that had native MCP
references. The projection retains action IDs, permissions, dependencies,
states and known inputs. The UI shows the method, path and evidence body
reference in the action context and copied diagnosis. The readiness page
budget includes the projected action size before choosing its cursor.

The wheel passed 59 focused Python tests and the installed Delivery case
in Chromium. Forty Core source tests passed with the native renderer.
The full frontend run passed 3,151 of 3,156 cases initially. The five
timeouts passed when their files ran with one worker and the same
five-second timeout. All 79 frontend manifest responses matched the wheel.
The package retained 19 public MCP tools and eight resources. A92 remains
open for aggregate acceptance.
[Readiness action verification](inventory/r5-readiness-rest-action-projection-verification.json).

### Keyboard navigation for Integration and Observability requirements

Chromium reached the installed Spec disclosures with Tab and toggled them
with Enter and Space at desktop and mobile widths. The controls kept
visible focus, exposed their expanded state and left Edit and Remove as
separate tab stops. The REST readback confirmed the original Spec revision
and both requirement records. The first replay reached all keyboard
assertions and received a 404 on the test's readback URL. Both browser
cases passed after correcting that URL and reusing the same wheel.

All 112 focused frontend cases passed. The wheel served 79 manifest
assets and retained 1,408 byte-identical non-frontend members. The
installed MCP registry still exposes 19 public tools and eight resources.
A62 remains partial and A92 remains pending.
[Requirement keyboard verification](inventory/r5-operational-requirement-keyboard-verification.json).

### Keyboard disclosures across six Spec sections

The installed Chromium replay covered Integration, Observability, Business
Rules, Contracts, Decisions and Test Scenarios at 1,440 × 1,000 and
390 × 844. Tab reached native disclosure buttons with visible focus.
Enter and Space toggled each row and its expanded state. The existing
authoring buttons received focus separately. REST readback confirmed
the same Spec version and all six fixture records after navigation.

The four regression assertions failed before the correction. All 707
selected frontend tests in 43 files and both installed browser cases
passed on the candidate. The wheel preserved 1,408 non-frontend members
byte for byte and served 79 manifest assets. The MCP registry exposed
19 tools and eight resources. A62 remains partial for other interface
areas and A92 remains pending.
[Structured Spec keyboard verification](inventory/r5-structured-spec-keyboard-verification.json).

### Current release preservation replay across UI, REST, MCP and storage

The installed wheel matched all 1,488 package members. Compared with the
earlier cross-surface replay, eight backend members differed and each mapped
to an authorized matrix row. The frontend still includes all 736 tagged
source paths. All 3,161 Vitest cases passed in 308 files. Against the 3,105
passing cases from the tag, 3,066 matched by file and title. The remaining
39 matched 27 authorized changes and 12 passing counterparts. Titles in
changed files establish identity at this granularity.

The replay also passed 87 installed Community cases covering Delivery and
Readiness changes, 69 focused Core cases against the checkout and two
Chromium cases against the wheel. The retained Core runner requires source
imports. The package served all 79 manifest assets and matched the current
REST contract, preserving all 425 tagged application registrations within
464 installed registrations. The crosswalk covered all 290 pinned names,
and the live catalog returned 19 public tools and eight resources.

The runtime verified all 1,681 files of the full backup and restarted from
the restored home. SQLite preserved all 1,043 tagged schema objects and
matched the 15 registered additions. Each public copy upgrade preserved
the input checksum and the populated fixture rows. The runtime refused the
unsupported copy without changing its database or file list.

A02, A03, A04 and A68 remain partial. The replay adds current artifact
evidence to A92, which remains pending for the full functional audit.
[Current release preservation replay](inventory/r5-current-release-preservation-replay.json).

### Production bundle source modules

The Vite comparison found 369 shared application modules between the
pinned Community rebuild and the Lite wheel. The eight Community-only
modules in this comparison belong to permission presets (R04) and retain
their pinned source blobs. The matrix now has 30,615 entries. It links
the module comparison to the relevant source files and authorized deltas.

The final Lite outputs reproduced all 79 bundle assets in the installed
wheel. The Community source rebuild reproduced 46 of 78 tagged assets
by path and SHA-256. The 384 passing focused Vitest tests and the static
module comparison add evidence for A02, A03, A04, A61, A68 and A92.
The remaining functional checks keep the open acceptance statuses in place.
[Bundle comparison and focused test evidence](inventory/r5-ui-bundle-module-verification.json).

### Task decomposition policy origin

The previous wheel discarded the legacy Board decomposition policy on
an unrelated typed settings edit. On the Board-only fixture this brought
back the approval requirement. The corrected wheel retained the stored
policy and reported Off with the Board policy reason after the edit and
restart. A Spec-only exception reported its own reason, the Board policy
took precedence when both applied, and the control continued to require
approval. Installed REST and `pulse_next` agreed in every case.

The current wheel replay verified all 58 typed Board Settings paths after
restart and served 79 verified frontend assets. The focused backend and
frontend suites passed 149 and 42 tests. A16 still covers the remaining
effective gate decisions, and A92 stays pending for the full functional audit.
[Policy origin and installed replay](inventory/r5-decomposition-policy-origin-verification.json).

### Legacy Spec evaluation threshold after Board edits

The previous wheel dropped the Board's stored qualitative threshold when
saving a typed Board settings edit or a Flow Health policy. The native
start preview then accepted a current review scored 90 on both Boards.

The corrected wheel preserved the stored thresholds of 95 and 96 after
both writes, restart and Flow Health restore. The start preview and MCP
guide agreed. REST and MCP refused both starts, leaving the Spec editions
and revisions unchanged and recording no MCP mutation receipts. The
control Board with a threshold of 85 allowed its Spec to start. Flow Health
still rejected a stale policy revision and advanced its revision on restore.
All 44 focused tests passed. The wider A16 gate qualification remains open.
[Installed threshold persistence evidence](inventory/r5-legacy-qualitative-threshold-verification.json).

### Flow Health with compact SQLite settings

The previous wheel rejected Flow Health save and restore with HTTP 409
even though both requests supplied the current policy revision. The
disposable Board document contained compact JSON with the same settings.
The corrected wheel saved revision 2 and restored defaults at revision 3.
It still refused a stale revision 1. After restart, REST and MCP agreed
that a review scored 90 remained below the stored Spec threshold of 95.
The refused start left the Spec and MCP receipt table unchanged for that request.

Seven isolated tests exercised the installed adapter. They include equivalent
JSON, SQL and JSON nulls, and a competing write between the comparison and
the fence under both SQLite transaction modes. Four cases failed on the
previous wheel. All 80 focused checkout tests also passed.
[Installed compact settings evidence](inventory/r5-compact-board-settings-verification.json).

### Installed OpenAPI wire contracts

The installed wheel published all 424 OpenAPI operations from the tagged
Community snapshot and 39 classified additions. Resolving references
and comparing requests, responses and security objects yielded 390
equal contracts and 34 changed contracts. Five existing route entries
now identify the authorized delta explicitly. Four Board routes inherit
the Lite defaults for same-agent answering and reviewer separation. The
lineage response adds `corrects` alongside `precedes` and the other
baseline relation values.

The installed check exercised Board Settings create, list, read and edit,
the checklist path converter, and both lineage relations after restart.
The 110 focused tests passed. The wire census covers the OpenAPI surface.
Full per-route behavior and cross-surface preservation remain open under
A02, A03, A04, A68 and A92.
[Wire comparison and installed REST checks](inventory/r5-current-rest-wire-contracts.json).

### Board creation keyboard navigation

The previous wheel focused the Name input, but the dialog had no accessible
name and the fields were missing label associations. Tab could leave the dialog and Escape could
leave focus outside the opening control. The corrected wheel names the
dialog and fields, wraps Tab in both directions and restores focus to the
Header menu or sidebar launcher when it closes.

Chromium created one Board entirely by keyboard at 1440 px and 390 px,
then read back its name and description through the installed REST API.
The component suite also checked the fallback when the first-Board
launcher is removed. All 66 focused tests passed. A62 remains partial
across the wider UI.
[Installed Board creation keyboard verification](inventory/r5-board-creation-keyboard-verification.json).

### Board sidebar keyboard navigation

At 1440 px and 390 px the previous wheel let Tab reach Board controls
behind a sidebar with zero width. In the corrected wheel the collapsed
sidebar is inert and its Header button reports the expanded state. On
reopening, the installed Chromium run selected another Board with Enter
and confirmed that the current marker moved to the newly selected Board.
The 57 focused tests passed. A62 remains partial across the wider UI.
The default fixture Board returned HTTP 503 on graph activation in both
wheels. The second fixture Board returned 200 in both wheels. The
following replay isolates graph activation and verifies recovery.
[Installed sidebar keyboard verification](inventory/r5-sidebar-keyboard-verification.json).

### Board graph activation during temporary contention

All seven direct activation requests against the previous installed wheel
returned HTTP 200. During rapid Board switching and a browser reload,
Chromium captured a retryable `board_runtime_busy` response with
`Retry-After: 1` on the second Board. The default Board reached ready.

Both wheels then opened the default Board by keyboard while a test
launcher held its real graph storage window for seven seconds. The
previous wheel received three HTTP 503 responses and asked the operator
to refresh. The corrected wheel made a fourth request, received HTTP 200
and reached ready after 10.3 seconds without a refresh. The Board stayed
visible in both runs. The API returned the original typed busy response
while the existing reader probe was blocked.

In a separate rapid-switch and reload replay with the full frontend suite
running in parallel, the corrected wheel exhausted its four automatic
attempts for the default Board. The server reported writer admission and
reader contention. Keyboard switching still worked at 1440 and 390 px.
After the suite finished, a new isolated run reached ready before the
manual refresh, and that refresh also returned HTTP 200. Automatic
recovery during longer contention remains open.

The full frontend suite passed all 3,171 cases across 308 files. All 47
focused backend cases passed. The two wheels had identical non-frontend
payloads. The installed candidate served all 79 verified frontend assets.
Its live MCP registry exposed
the exact 19 public tools and eight resources from the Lite contracts,
and an authenticated project read passed. A62 and A68 remain partial,
and A92 remains pending.
[Installed graph activation evidence](inventory/r5-board-activation-retry-verification.json).

### Prepared graph readers during another Board's startup

In the previous wheel, opening a native reader for one Board held a pool
lock and caused the prepared Board's first activation to return HTTP 503
after 1,025 ms. Its second request selected a different prepared reader
and succeeded while the first pool was still busy.

The corrected wheel returned HTTP 200 for both requests while the other
Board's native open was held, in 35 ms and 23 ms. The prepared Board
acquired no writer. The other Board completed its fenced checkpoint,
flush and fsync after the fixture released the pool. With no alternate
prepared reader, the existing observation deadline still applies.

All 184 focused backend cases passed. The installed Chromium replay
switched Boards by keyboard at 1440 and 390 px. Each captured activation
reached ready, and all 80 files in the frontend bundle matched the previous
wheel byte for byte. Cold initialization and contention without an
alternate prepared reader remain outside this replay's recovery claim.
[Prepared reader evidence](inventory/r5-cross-board-reader-admission-verification.json).

### Guideline enforcement across Ideation evaluations

The installed release replay started two Ideations with equivalent content
and Blocking bindings. Editing one Board to Advisory advanced the binding
revision. Both already-open evaluations kept their original Blocking
scope after the edit and after a restart.

Two new Ideations captured the different current Board policies. The
missing-assessment blocker applied to both. After recording the same
current score of 60 against a threshold of 70, REST and MCP agreed that
the Advisory policy allowed the transition and the Blocking policy
refused it. At restart the decisions held. The Advisory Ideation moved to
Done through REST. The control Ideation rejected both a REST move and
`pulse_transition` with the native Policy Compliance reason, preserving
its version and status. The comparison used explicit not-applicable
decisions for Architecture and Mockup and kept the historical metric
definition intact.

All 18 installed Community, 18 Core source and 21 frontend guideline
configuration cases passed. A16 remains partial across the other gates.
[Guideline binding policy verification](inventory/r5-guideline-binding-policy-verification.json).

### Keyboard access to Discovery activity and versions

The installed Chromium replay used native REST edits and completion
transitions to create Ideation and Refinement history and snapshots. At
1,440 × 960 and 390 × 844, Tab reached each disclosure with visible focus.
Enter opened the diff or snapshot, Space closed it, and Escape restored
focus to the detail opener. REST readback confirmed the same snapshots,
versions and lifecycle states. Some narrow Activity headings still
truncate summaries. The expanded content is readable.

All 91 focused Vitest cases passed. The first browser run found the
controls in the accessibility tree and failed on the test locator's
scope. The replay passed with the corrected locator and the same wheel.
The wheel served all 79 frontend assets and retained 1,408 identical
non-frontend members, 19 public MCP tools and eight resources. A62
remains partial and A92 remains pending.
[Discovery history keyboard verification](inventory/r5-discovery-history-keyboard-verification.json).

### Activity headings at narrow panel widths

The previous installed wheel clipped the Ideation summary at 390 × 844.
The shared Activity heading now wraps the action, summary and metadata
according to the space in its panel. The installed replay exercised
Ideation, Refinement, Spec and Card at 320 × 768, 390 × 844 and 1,440 × 960.
All four preserved visible focus, keyboard disclosure and before/after
values. REST readback preserved entity versions and Discovery snapshots.

All 241 focused Vitest cases and the installed Chromium case passed.
The wheel served all 79 frontend assets and retained 1,408 byte-identical
non-frontend members, 19 public MCP tools and eight resources. Both
disposable databases contained the same misencoded arrow in Ideation
transition summaries. The pinned Core tag contains the same literal in
the Story and Ideation history writers. A62 remains partial and A92
remains pending.
[Activity heading width verification](inventory/r5-activity-heading-width-verification.json).

### MCP input schema definition reuse

The Project, Resource, Requirement and Card save schemas share local
definitions across validation branches. Expanding the new references
reproduces each previous input schema. All 19 output schemas and all 290
baseline crosswalk entries retain their prior contents.

Both installed wheels returned 19 tools and eight resources and matched
all 38 published schemas to their own package. The same authenticated MCP
fixtures verified a Board policy edit and replay, Requirement and Task
creation and edits, and Knowledge creation and copy by content reference.
Each wheel rejected four invalid payloads at the schema boundary. All 12
focused tests passed, and regeneration matched all 40 contract files.

The measured tool names, descriptions and input schemas dropped from
52,685 to 48,027 tokens (8.8%). The two wheels served separate
disposable homes. A68 remains partial and A92 remains pending.
[Installed schema verification](inventory/r5-mcp-input-schema-sharing-verification.json).

### Policy Compliance in Refinement and Spec Review

On the previous installed wheel, changing a Board binding from Blocking
to Advisory changed the policy of a Refinement already in Review. The two
focused admission cases also rejected semantic assessments for Refinement
and Spec in Review.

The corrected wheel froze the policy when each subject entered Review.
Editing a binding left the original Review subjects on Blocking. New
subjects used their current Board policies. Both modes required a current
assessment. A score of 60 against a threshold of 70 permitted transitions
under Advisory and blocked them under Blocking. REST allowed transitions,
`pulse_read` and `pulse_next` agreed on the Policy Compliance verdict.

After restart, the Advisory Refinement moved directly to Done and the
Advisory Spec moved directly to Validated through the native REST moves.
REST and `pulse_transition` refused both Blocking transitions and preserved
their versions and editions. The Spec fixture supplied an approved
decomposition evaluation and used the configured direct-move path with
the separate Spec Validation requirement disabled and Checklist set to Off.
Historical metric definitions remained readable. The two wheels used
disposable stores. All 55 focused cases passed. A16 remains partial and
A92 remains pending.
[Installed Review policy verification](inventory/r5-guideline-review-admission-verification.json).

### Native Spec Validation with Policy Compliance and a Blocking Checklist

The previous installed Lite MCP listener reported the Checklist gate code
and dropped its specific cause. The corrected listener returned the same
missing-receipt cause and enforcement mode as REST. Its remediation opened
the current Spec validation cycle through `pulse_next`.

The installed replay used four Specs in Review across two disposable
Boards. Spec Validation was enabled, and each Spec passed all ten items
of the Blocking Checklist and recorded current Requirement Lint evidence.
REST and MCP returned the same planning manifest, submission fence and
gate verdicts. The test also verified atomic refusals for a missing
Checklist receipt, a missing semantic assessment and a stale validation
head.

A semantic score of 60 against a minimum of 70 allowed positive native
validation under Advisory. Under Blocking, the same positive submissions
failed before recording validation or decomposition. Negative opinions
were accepted as failed reviews and left the Specs in Review. Both
transports replayed the stored conclusions after restart and refused
changed bodies under the same keys. Read-only SQLite inspection found
four native validation receipts and two Lite MCP mutation receipts,
corresponding to the four accepted requests. All 97 focused cases passed.

The Boards seeded with the historical metric had no graph catalogs.
Their background Policy Constraint projection reported unavailable graph
capability. The replay covers native validation and relational storage.
A16 remains partial and A92 remains pending.

The current paired installations saved `require_spec_validation` off and
reopened the same edited Board. Native assessment returned 409 with
`gate_disabled`, and a direct move reached Validated with an empty
assessment history. The control Board refused the direct move and
required a native assessment. After restoring the edited Board and
restarting, another Spec on that Board required the same assessment.
Every refusal preserved the Spec state. Restoring the policy also
preserved the earlier direct promotion's empty assessment history.
[Installed native validation evidence](inventory/r5-native-spec-validation-policy-verification.json).

The gate generator reproduced all 116 committed records by ID and field
values from the pinned tags. It now includes both previously recorded
Decision planning policy evidence links.

### Native gate contracts in the tagged source

The nine gate constants in Core now link to their native decision paths,
applicable settings, original UI declarations and named tests. The matrix
records typed Board defaults, the stored qualitative threshold fallback of
70, the Advisory checklist template default, and the two controls required
to activate cognitive readiness blocking.

The frozen checkout generator and a replay from the two Git commits agreed
on the nine records. The other 107 rows retained their values. The audit
rejected the old constant-only rows, an unbound gate name, a missing UI
declaration and a missing tagged test. The focused checkout runs passed
102 Core and 12 Lite cases. A02 and A16 remain open for the wider inventory
and runtime qualification.
[Tagged gate binding evidence](inventory/r5-native-gate-bindings-verification.json).

### Spec Validation manifest scope, concurrent writes and replay access

Both installed wheels rejected a manifest read from another Spec on the
same Board even though the two Specs had the same edition, version and
validation head. Recording lint on the sibling preserved the target's
manifest. Recording lint on the target or changing its Board's confidence
threshold made the original manifest stale without changing the Spec
submission fence. REST and MCP refused those submissions and preserved
both validation and decomposition history.

Each wheel also received simultaneous native REST and Lite MCP validation
requests with identical planning inputs and distinct request keys. MCP
committed in both observed races. REST returned a manifest conflict. The
winner stored exactly one validation, one decomposition and one native
receipt. After restart, the exact retry returned the same conclusion
without appending a second result. SQLite confirmed one matching Lite
mutation receipt for each race.

The previous Lite exact-retry path returned saved decomposition identifiers
without checking current evaluation read access. The corrected wheel
shares the native read-authorization rule. The installed regression
withheld the result from both exact retry and native recovery whenever
the corresponding read permission was missing. It also withheld an
earlier conclusion that referenced an existing evaluation submitted
outside the original validation request. Restoring read access recovered
the original response. All 26 focused source cases and the installed
authorization regression passed. A68 remains partial and A92 remains
pending.
[Installed manifest and replay evidence](inventory/r5-spec-validation-race-and-replay-verification.json).

### Current R5 acceptance status

The first-run terms dialog now focuses its scrollable text and keeps Tab
navigation inside the dialog. Twelve focused tests passed. Chromium
verified that Escape keeps the dialog open, End scrolls to the bottom and
enables acceptance, and Tab and Shift+Tab cycle through the dialog.
The updated Core authentication-port review matches the source that passed
all 11 focused tests. The pinned file check found zero stale reviews across
5,338 files. The Lite MCP catalog has 19 public tools and eight resources.
[Terms regression](frontend/src/components/onboarding/__tests__/TermsAcceptanceModal.test.tsx).
[Pinned file audit](inventory/r5-pinned-file-delta.json).

The wheel passed integrity checks against 1,484 source members and
1,488 installed members. The installed app served all 79 frontend
manifest entries. The diagram comparator verified 27 renderer modules
after resolving their regenerated import paths.
[Installed frontend evidence](inventory/r5-packaged-diagram-resources.json).

The acceptance register has 86 passing criteria, five partial criteria and
one pending criterion.

| Criterion | Evidence still required |
| --- | --- |
| A02 | Complete domain and gate semantics and connect the UI declarations to rendered flows. |
| A03 | Link behavioral evidence to every remaining inventory entry. |
| A04 | Review the remaining semantic differences against the matrix authorizations. |
| A16 | Exercise the remaining gate decisions after changing and persisting their settings. |
| A62 | Verify keyboard navigation and focus across the remaining UI flows. |
| A92 | Reconcile the final UI, REST, MCP and storage differences with the matrix and prove there were no collateral removals. |

[Acceptance register](inventory/acceptance-cases.csv).

### Saved attestor policy and Refinement Review evidence

The gate matrix now identifies the Code Investigation attestor admission
rule, its original Board control, Core declarations and retained
Community replay test. Removing the agent's Board assignment refused the
same Core request under the saved allowlist policy. The granular-permission
policy let the pre-authorized Core command return the existing request.
The REST transport still required Board membership and SQLite held one
request throughout.

A Draft-to-Review audit previously caused a current Code Evidence receipt
to be reported missing. The corrected resolver accepts the exact
projection audit while checking the contiguous source digests.
An uncited receipt produces the materiality blocker. Citing the current
receipt lets the MCP transition finish and preserves the evidence and
receipt in the completed snapshot. The source regression passed 80 cases.
Both focused cases passed on the installed wheel. The wider A16 gate
qualification remains open.
[Board policies and installed regression](inventory/r5-board-traceability-mode-verification.json).

### Pinned domain Enum declarations

The two upstream tags declare 368 module-level standard-library Enum
classes and two Enum factories. The domain inventory now classifies
all 370. The 101 added rows are KEEP. Whole-file comparisons cover
71 of those rows and declaration comparisons cover the other 30.

The R5 comparison preserved 369 declarations. The cognitive pending
audit retains every original member and adds the authorized REST update
value. Eight focused graph vocabulary and REST cases passed. The census
rejected a missing declaration and an altered member record. A02 remains
partial for the remaining domain, gate and UI inventory evidence.
[Tagged source and runtime results](inventory/r5-baseline-inventory-replay-verification.json).

### Nested derivation and cancellation dialogs

Chromium opened the existing Create Refinement, Create Spec Draft and
cancellation reason dialogs from saved Ideation and Refinement details.
All three previously let Tab leave the dialog and lost the opener on
dismissal. At 1,440 and 390 pixels, the installed candidate moved focus
inside each dialog, wrapped Tab in both directions and restored focus
when Escape dismissed the child. The parent stayed open. Native reads
confirmed that the Spec collection and draft Refinement were unchanged.

The focused frontend suite passed 43 cases. The installed wheel served
all 79 frontend manifest entries. The wheel comparison located the
payload delta in the frontend bundle. The two UI declarations now point
to the rendered flows in the preservation inventory. A02 and A62 remain
partial.
[Browser results and source bindings](inventory/r5-stage-keyboard-navigation-verification.json).

### Same-wheel frontend, REST, MCP and storage verification

The installed R5 wheel served 79 frontend manifest entries. Its
source comparison covered the 736 tagged frontend paths. The full
current Vitest suite passed 3,175 cases in 309 files.
Its results matched 3,065 pinned passing test titles in the same
files. The original-only title reviews accounted for the remaining
pinned cases.

The wheel registered 464 application HTTP operations, including the
425 pinned operations and 39 classified additions. All eight
framework GET and HEAD endpoints responded. The served OpenAPI
fingerprint matched the installed declaration comparison. MCP listed
290 native tool definitions internally and 19 public tools. All eight
public guide bodies matched the packaged manifest and the corresponding
`pulse_read` responses.

The same package restarted and opened the restored copy of the
disposable Board. SQLite retained all 1,043 pinned schema objects.
The copy upgrade verified formats 408 through 411 and a direct start
on the v408 fixture refused before modifying it.

A68 and A92 require further behavioral coverage for the remaining
inventory entries.
[Same-wheel comparison and test artifacts](inventory/r5-release-cross-surface-replay.json).

### Paired Analytics HTTP replay

The two tagged distributions and the same R5 wheel served the
30 original Analytics GET routes with equivalent synthetic Boards.
Thirty-four of 38 cases matched, including success, error and CSV
responses. Funnel counts, date filtering, paginated Spec search and
drilldowns resolved the seeded Ideation, Specs and Task. The overview
CSV neutralized the synthetic formula-like Board name in both editions.

Flow Health returned the same policy after saving and restoring it.
Both editions rejected the stale revision with 409 and advanced the
version on restore. The inventory now links behavioral evidence to 28
operations, including the two policy writers.

The initial four Knowledge Graph comparisons sampled different
operational states. After restart and Board runtime activation, the Lite
report reached zero active items while the tagged report stayed at three
across 12 samples. The exports also differed in queue ages and a probe's
availability.
[Paired HTTP observations](inventory/r5-analytics-transport-replay.json).

### Controlled Knowledge Graph analytics replay

The installed tags and the same Lite wheel served the four Knowledge
Graph analytics routes through their normal ASGI application. Each
edition used a disposable SQLite home, the same clock and health
evidence, and no lifespan workers. Across empty, active and completed
queues, all 24 JSON, CSV and error responses matched. The active queue
reported age percentiles of 3 and 3.9 hours, and the technical dead
letter remained visible after the active items completed.

Six further requests exercised the real cognitive ledger and cursor.
Each JSON alias returned the 501 filtered Specs across two pages.
Both CSV aliases exported all 501, including the second page, after
the request supplied a limit of one. The four routes now have controlled
behavioral evidence, bringing the Analytics total to 32 operations.
The live recovery replay below compares the workers after the earlier
claim expires. Probe timing still varies across live requests.
[Controlled replay and artifacts](inventory/r5-analytics-transport-replay.json).

### Live Knowledge Graph worker recovery

The first tagged sample ended before its outstanding consolidation
claim expired. This replay restarted copies of the two disposable homes
after expiry. The tagged worker cleared the three consolidation items.
Both editions acknowledged all three Global Discovery outbox events,
reported empty consolidation queues and recorded zero consolidation
dead letters. The four installed Analytics routes returned HTTP 200
after the queues drained. Native probe availability still varied
between requests.

Eight worker, persistence and Analytics source files matched the tags
after package relocation. The 57 focused worker tests passed again from
the recorded source checkout. A fresh paired run from native Analytics
fixtures captured one actual claim and two pending items per edition.
Both CLIs restarted the copies after expiry, drained the queue and
acknowledged four consolidation events without dead letters. All four
Analytics routes returned HTTP 200 in each edition. The copied homes
preserved the two input database fingerprints.
[Recovery observations, source comparisons and tests](inventory/r5-kg-worker-recovery-replay.json).

### Code Traceability policies after restart

The installed wheel used the same synthetic Task, implementation
target and technical receipt in three trials. Each policy was saved
through Board Settings and read back after restarting the process.
With a 300-second freshness limit, the REST preview and public
`pulse_next` reported an expired receipt. With corroboration required,
they instead reported insufficient trust. Both blocked trials also
refused the actual REST and public MCP transitions and preserved
the stored Task state.

Requiring the resolved target allowed the native REST move after
restart, with the receipt still outside the 300-second window.
The control Board stayed unchanged. An invalid 59-second setting
returned 422 and preserved the last valid policy. The three focused
source regressions passed. Wider A16 gate coverage remains partial.
[Installed REST and MCP observations](inventory/r5-board-traceability-mode-verification.json).

### Tagged Pydantic domain declarations

The two pinned tags contain 813 module-level Pydantic and settings
classes and 15 model declarations generated by a factory. The domain
inventory added 337 entries. After package relocation, 811 original
declarations matched exactly. The other 17 matched the matrix's
16 authorized changes and one removal.

All 15 factory-generated OpenAPI schemas matched on the installed
wheel. The Guideline request DTO for authoring custom metrics was removed
under A1-13. Both installed input models rejected the removed fields
and accepted the retained payloads. The three historical metrics
schemas remained equal. The exact wheel replay regenerated both original
artifacts and verified all 819 installed OpenAPI schemas against the
recorded document.

A02 remains partial for the other domain, gate and UI inventory checks.
[Source declarations and installed schemas](inventory/r5-pydantic-domain-verification.json).

### Onboarding and Metrics keyboard navigation

The preceding wheel let focus leave both Metrics dialogs and lost the
return target on dismissal. In the corrected installed wheel, Chromium
at 1,440 and 390 pixels confirmed that both dialogs receive focus and
wrap Tab and Shift+Tab. Declining the initial prompt returns focus to
the Board, and Escape returns focus from the menu-launched panel to the
application menu button.

Both viewports retained the four onboarding slides and their keyboard
navigation. Recorded requests showed zero metrics settings writes, and
the installed API confirmed that consent stayed off. All 78 focused
tests passed, all 79 frontend manifest entries were served, and the
wheel payload changes were confined to frontend files. A62 stays
partial for the remaining interface flows.
[Installed keyboard replay and source bindings](inventory/r5-startup-metrics-keyboard-verification.json).

### Preservation report for the current installed wheel

The same wheel supplied the frontend, REST, MCP and SQLite replay.
The complete frontend suite passed 3,177 tests in 309 files. It retained
all 305 test files run on the pinned Community tag. Forty baseline
test titles have reviewed counterparts or authorized changes. The
source comparison found no removed frontend paths, and the package
served all 79 frontend assets.

All 425 original REST registrations remain alongside the 39 additions.
The resolved wire comparison matched 390 of the 424 original OpenAPI
operations, and each of the 34 changed contracts has matrix authority.
The MCP replay confirmed 290 native tools, 19 public tools, and eight
guides readable through both `resources/read` and `pulse_read`.

Disposable SQLite copies advanced from format 408 through 411 with all
1,043 baseline objects intact. The installed app started again after
restoring its full backup and verified all 1,681 files. The preceding
wheel and the current wheel have 1,408 identical members outside the
frontend and package RECORD.

A68 passes with the preservation report, terminal logs and links for all
31,057 matrix entries. Behavioral qualification of all inventory entries
and the wider no-removal audit remain open under A03 and A92.
[Current wheel, log digests and preservation comparisons](inventory/r5-current-wheel-preservation.json).

### Refinement evidence policy after restart

Two Boards saved different evidence policies for otherwise identical
brownfield Refinements in Review. After restart, the `preferred` policy
allowed completion and the native REST move persisted Done. The
`required` policy returned `code_evidence_attestation_required` in the
REST preview and public MCP, refused the transition on both paths, and
kept the Refinement in Review at the same version. The control Board
kept its settings. This adds one persisted gate setting to the A16
evidence.

The paired current Lite and v0.4.3 Community replay saved all three
attestation modes. After restart, `none` and `preferred` admitted the
uncited Refinements. With `required`, the preview and mutation refused
the uncited Refinement without changing its revision or creating a
snapshot. A cited Refinement on that Board completed and froze its
evidence and receipt in the snapshot. Restoring `preferred` and
restarting admitted the same previously refused Refinement. Each
Refinement used the native lifecycle for its edition.
[Refinement policy replay](inventory/r5-board-traceability-mode-verification.json).

### Pinned standard-library dataclasses

The two tags declare 1,726 module-level dataclasses. The domain
inventory adds 1,039 entries and identifies 687 existing entries as
dataclasses. The current whole-file comparison covers 1,355 unchanged
declarations. Another 360 match after package relocation, and the
remaining 11 match approved changes in the matrix.

The installed wheel retained the original Board governance import, the
three fields of its settings record and the defaults used by existing
native command callers. The archived rerun passed 172 Core and 205
Community cases at the recorded source commit. Its negative census
checks rejected missing and unapproved declarations. This completes the
dataclass comparison within A02.
The remaining domain, gate and rendered UI inventory checks stay open.
[Dataclass source, runtime and regression evidence](inventory/r5-dataclass-domain-verification.json).

### Task start and receipt content policies after restart

The installed wheel replay used disposable Boards and the same Task
and evidence for each policy comparison. After restart,
`require_committed_attestation` refused a start backed by a worktree
receipt, and `block_parallel` refused a start while an overlapping Task
was active. REST and MCP returned the same reason in each trial and
preserved the Task in Not Started.

After another restart, `allow_dirty_attestation` and `warn` admitted the
same Tasks through public MCP. REST read both back in In Progress.
The overlapping peer stayed active, and the receipt identities and
current target resolution links remained unchanged.

Changing `safe_excerpt` to `metadata_only` refused a replay, a fresh
submission, and a supersession containing the excerpt after restart.
The metadata-only submission succeeded and the previous excerpt was
still readable. All three focused source regressions passed. This
extends A16 with three persisted policy comparisons. The wider gate
audit remains open.
[Installed policy decisions and test logs](inventory/r5-board-traceability-mode-verification.json).

### Ideation, Refinement and Spec creation dialogs

The preceding wheel focused Title when the three creation forms opened.
Tab and Shift+Tab could leave the forms, and Escape lost the opener.
The corrected installed wheel names each dialog and its existing fields,
preserves initial Title focus, wraps both Tab directions, and returns
focus on Escape. Chromium verified all six cases at 1,440 and 390 pixels.

The Refinement decision list and Spec requirement list acquired named
inputs and actions. Adding a draft item with Enter and then removing
it returns focus to that list input. The empty Create buttons stayed
disabled. The browser emitted zero create requests and the installed
REST readback matched all three stage collections before and after.

All 31 focused frontend tests passed. The wheel served all 79 manifest
entries and retained the same payload outside the frontend and package
RECORD. A62 remains partial for the rest of the interface.
[Installed browser results and matrix bindings](inventory/r5-stage-creation-keyboard-verification.json).

### Current wheel and changed test files

The installed wheel from `a5f6b1ea` retains all 425 original REST
registrations and adds 39. The resolved OpenAPI comparison matches 390
original operations exactly and reconciles 34 authorized changes. MCP
exposes 19 public tools and eight resources. The SQLite v408-to-v411
copy and restore replay preserved 1,043 original schema objects.
[Installed wheel and preservation results](inventory/r5-current-wheel-preservation.json).

The full frontend run passed 3,176 cases directly. Two CardModal cases
exceeded the five-second limit. Both passed in an isolated replay of all
95 cases in that file with the same limit, bringing verified coverage
to 3,178 cases across 309 files.
[Frontend run and isolated replay](inventory/r5-current-wheel-preservation.json#frontend).

The 28 Python test files changed since frozen qualification ran 388
standard cases, including all 347 frozen cases and 41 additional cases.
The initial run passed 387. The KG health case failed in the group after
reconciliation and in isolation before reconciliation. The routed trace
recorded `graph_health_deadline_exceeded` before a later probe passed both
assertions. The correction passed all 56 cases in the original group.
The current source passed all 13 focused cases, including the one that
had failed. The audit now accounts for all 388 standard cases across the
initial run and follow-ups.
[Current KG health recheck](inventory/r5-kg-health-parity-probe-verification.json).

The installed Delivery replay used an existing disposable fixture. Both
browser cases passed, preserved four prior records, and recorded one new
manual evidence item. The browser also verified keyboard access to six
Spec sections.
[Changed Python tests and installed browser results](inventory/r5-current-changed-test-verification.json).

### Pending Code Evidence coverage after restart

An authenticated attestor recorded one Code Evidence item in the
installed app. Completing the Refinement froze the item, and a new
Spec inherited it without a link or disposition. REST and public MCP
reported the same blocking decision.

The saved Board-wide exception and the saved Spec exception each
disabled the gate after restart. The original item remained pending
with zero coverage. Restoring strict coverage brought back the same
blocker. The control Board retained its settings throughout.

REST and public MCP also agreed on the Draft-to-Review transition
preview. The strict REST write returned HTTP 409 and kept the Spec in
Draft. The write returned HTTP 200 with the Spec exception and moved it
to Review with the inherited evidence still pending. The operator
settings passed 12 targeted Python cases and three frontend cases.
This adds three matrix bindings to the A16 evidence. The full gate
audit remains open.
The fresh installed replay reproduced all four policy observations and both Draft-to-Review decisions. All 12 source tests and three frontend tests passed.
[Installed policy and transition replay](inventory/r5-code-evidence-skip-restart-verification.json).

### Code Evidence remediation on Lite transports

The preceding installed wheel refused Draft-to-Review with the native
`code_evidence_disposition_required` reason and referred REST callers
to `okto_pulse_link_code_evidence`, which the public catalog omits.
Public MCP returned the same reason without an action.

The corrected wheel preserves the refusal reason and evidence facts.
The REST conflict, its nested blocker, and the public MCP transition
identify the Code Evidence Matrix and the retained REST actions.
On the same inherited evidence, the advertised POST linked the item
to a requirement. Removing that link restored the initial pending
count, and the advertised PUT recorded a final disposition. Both
actions reached full coverage with the strict policy still in force.
Public MCP then moved the Spec to Review.

Both wheels exposed the same 19 public tools. The corrected archive
contains one new adapter module and three changed modules, with no
members removed and all 80 embedded frontend members byte-identical.
The pinned-file comparison found no new unreviewed source deltas.
All 42 focused Python cases passed.
Fresh installations of both pinned wheels reproduced the comparison
from identical disposable database copies. Both REST actions led to an
accepted transition, and all 42 focused tests passed again.
[Installed comparison and test results](inventory/r5-code-evidence-remediation-verification.json).

### Design System dialog and form focus

At 1,440 and 390 pixels, the preceding package lost focus when the
Design System panel opened, when Tab crossed its boundary, and when
the panel closed. The corrected dialog announces its name, puts focus
on Close, wraps Tab in both directions, and returns focus to the Header
menu on Escape.

The Global Catalog and Board Design System views retain their
keyboard-operated creation and edit forms. Each form names its fields
and focuses Title on opening. Cancel returns focus to the action that
opened the form. Both empty creation buttons remained disabled.

The installed paired replay emitted zero writes. Four native REST
reads per test home confirmed unchanged catalog and Board records.
All 73 focused frontend tests passed. The installed wheels served
79 frontend files each, matched all 463 OpenAPI operations and
retained the same 1,409 members outside the frontend and package
RECORD. The pinned comparison verified all 27 diagram modules in the
corrected package. A62 remains partial for the remaining flows.
The two pinned installations reproduced the keyboard results and all
four REST readbacks at each installation. All 73 tests passed again.
[Installed keyboard and package verification](inventory/r5-design-system-keyboard-verification.json).

### Pinned Python typing contracts

The two pinned source trees declare 280 module-level Protocols, 31
explicit type aliases, 12 TypedDicts and one named tuple. The domain
inventory added 254 entries and refined 70 existing classifications.
It now covers 4,327 domain entries within the 32,350-entry matrix.

After package relocation, 322 declarations matched exactly. The
other two matched the authorized keyword-only parameters
`existing_only` for graph reads and `native_knowledge` for Spec
creation. Both default to `False` in the installed runtime. The
installed and tagged samples matched on dictionary fields and
required keys, status values and the named tuple fields.

The source replays verified 50 distinct passing cases. A mixed run
recorded 17 missing-authentication errors in the Core suite. All 20
Core cases passed in a separate process. Both outcomes were reproduced
and archived, along with the original runtime probe and test selections.
A02 remains partial for the remaining inventory scope.
[Typing inventory, installed signatures and test results](inventory/r5-typing-domain-verification.json).

### Stage Knowledge and Q&A over REST

The installed Lite wheel matched the pinned pair across 72 requests on
15 operations. The requests exercise populated and empty collections,
Knowledge detail, creation, and 404 responses for missing or mismatched
parents. Separate temporary stores preserved all 18 populated reads
within each edition after restart. A03 and A92 remain open.
[Paired stage REST replay](inventory/r5-stage-rest-knowledge-qa-replay.json).

### Full context for critical actions

With the Spec context reader unavailable, the installed MCP transition
blocked Draft-to-Review on both Boards and preserved both Specs. Editing
the setting on one Board let its REST transition proceed. After restart,
the same MCP request advanced on the edited Board and still failed on the
control Board. Restoring the setting restored the denial. Once the reader
recovered, the same request advanced and the audit included the native
context fingerprint.

The fresh replay used two temporary Boards and a synthetic reader
failure on the exact installed wheel. It reproduced the audited
denials and the same-request recovery. All 19 targeted Python tests
passed again. This qualifies the full-context gate for A16. The wider
gate audit remains open.
[Installed policy and audit replay](inventory/r5-critical-context-policy-restart.json).

### Digest parity when graph metrics time out

The previous candidate could mark digest parity as available while
omitting a verified mismatch when the separate graph metrics probe timed
out. Health now evaluates the parity probe's own completed Board and Global
Discovery reads. A failure in the parity probe itself still reports
unavailable. The probe deadlines and read-only boundary remain in force.

The deterministic regression reproduced the omission before the fix.
All 13 focused cases passed with the fix, including reconciliation and
cause precedence. The original 56-case qualification group passed on
replay. The installed package preserved all members, with changes
limited to the Health service and its RECORD entry. The fresh install
served the SPA, returned HTTP 200 on KG Health, and exposed 463 OpenAPI
operations, 19 public MCP tools and eight resources.
[Regression and installed package evidence](inventory/r5-kg-health-parity-probe-verification.json).

### Board collections, lookups and column windows

The pinned pair and installed Lite matched across 59 requests on eight
native GET routes. Board lists returned 25 records and then two, with
stable totals and no duplicates. The replay covered search, archives,
parent and Board scope, Card-to-Spec filters, column continuation and
typed errors. The fresh installed comparison matched all 59 normalized
responses and 13 unchanged restart reads in each edition.

The fixtures lived in separate temporary SQLite homes. The REST
inventory had 174 native operations with only contract evidence at this
stage, down from 182 before this replay. A03 and A92 remain open.
[Paired Board pagination and lookup replay](inventory/r5-board-stage-pagination-replay.json).

### Stage Q&A writes, deletion and revision history

The installed Lite and the pinned pair matched in 71 cases across 22
native operations. Choice and text replies were recorded on the correct
subject. An invalid option returned HTTP 422. Writes using a different
parent returned HTTP 404 and preserved the actual record. Successful
deletion removed the selected question or Knowledge entry while its
sibling survived. Changed Ideation and Refinement titles appeared in
versioned history. Both editions repeated 17 readbacks after restart.

With the stored legacy switch set to false, the pinned pair returned
HTTP 403 for a same-author reply on each of the three stages. Lite saved
all three replies with the author's identity, as required by R02.
Nine targeted source tests passed. Seven more native operations have
behavioral evidence, leaving 167 with only a contract comparison.
[Paired stage mutation and history replay](inventory/r5-stage-qa-mutation-history-replay.json).

### Keyboard access to planning validation

The preceding installed form opened without a dialog name and let Tab
leave the form. At 1,440 and 390 pixels, the corrected form announces
its name and Spec edition, puts visible focus on Close, and wraps Tab
in both directions. Cancel restores the Validate launcher. Escape
returns focus to Close spec when a transition refresh removes Validate.

Neither browser replay wrote to the Spec or submitted a validation.
The before and after REST responses matched within each installation.
All 30 frontend cases passed. The corrected wheel served its 79
manifest assets, retained 1,409 non-frontend members byte-for-byte,
and matched all 463 OpenAPI operations. A62 remains partial.
Fresh installations reproduced both viewport results and unchanged REST
readbacks. The four screenshots and 30 passing tests are archived.
[Installed keyboard and package results](inventory/r5-spec-validation-keyboard-verification.json).

### Topics and Stories through Ideation conversion

The tagged pair and the installed Lite wheel matched in 70 cases across
all 15 native Topic and Story operations. The replay covered Board scope,
Topic merge and safe deletion, paginated search, lifecycle transitions,
archive and restore, linking in both directions, and conversion into new
and existing Ideations. A cross-Board bulk link left the valid Story
unchanged. Each edition repeated nine readbacks after restart.

In the first run, several updates landed in the same second. Each edition
ordered ties by descending generated ID and kept the correct offset window.
The paired comparison used separate timestamps to compare the exact order
of equivalent Stories. All 85 targeted tests passed. Ten more native
operations have behavioral evidence, leaving 157 with only contract evidence.
[Paired Topic and Story replay](inventory/r5-story-intake-rest-replay.json).

### Installed REST regressions and preset catalog round trip

The current wheel passed 312 test executions. Test assertions and observed
HTTP responses give 25 pinned operations behavioral evidence across
checklists, Spec structure and links, quality assessments, Guidelines,
and waiver reads. The guideline export and import preserved stored legacy
metrics, rejected incoming metric definitions, and kept dry runs free of
writes. Adapter-only tests remain outside these route links.

The two installed editions answered 33 requests across all eight preset
routes. Custom creation, inheritance, update, export, confirmed replacement,
and deletion agreed on retained fields. Both editions kept the valid first
item absent when a mixed import returned HTTP 500 for a non-boolean
permission value. On restart, both editions refreshed the imported preset's
`updated_at` and retained its data and the other four readbacks.

The replay checked the six new lifecycle permission values separately.
The installed Spec preset reported `false` for `done_to_in_progress` and
`review_to_in_progress`, while both introduction manifests listed Spec.
This replay left 124 REST operations with only contract evidence.
[Installed REST assertions and paired preset replay](inventory/r5-rest-regression-and-preset-evidence.json).

### Spec lifecycle permission manifests

The two introduction manifests now agree with the transition catalog.
Full Control is the built-in preset with these two grants, and custom
grants still require the corresponding historical authority. The regression
reproduced both mismatches before the change. The corrected code passed
28 source tests and 25 tests in the installed package.

The installed preset list, preset export and board permission projection
matched the preceding wheel after normalizing fixture IDs and timestamps.
All 463 OpenAPI operations and effective grants matched. The rebuilt
package changed only the permission module and its RECORD entry.

The audit checked 5,338 pinned files and refreshed 25 bindings in the
1,853-declaration comparison. This resolves the two manifest discrepancies
under A04. The wider A04 review remains open, and 123 REST operations still
have only contract evidence.
[Manifest, installed package and REST verification](inventory/r5-spec-preset-manifest-verification.json).

### Card collaboration, dependencies, Knowledge and Spec structure

The installed Lite wheel and pinned pair matched across 55 cases on
17 native REST operations. Both rejected cyclic and cross-Board dependency
writes, kept the sibling dependency after removal, and saved the latest
choice response and the Card's Q&A answer. The Knowledge reference produced
the same Markdown attachment and a sibling Card could not download it.

The Spec structure batch replay kept the authored revision. A stale
batch returned HTTP 409. The Card structure projection included its
directly referenced file and the enclosing folder. Both editions
repeated 11 persisted reads after restart in separate temporary homes.

The installed suite passed 102 tests. The retained SQLite route tests
also passed 12 cases, including append-only validation history, grouped
seen markers and bidirectional scenario unlink. The new links give
20 more native operations behavioral evidence. The inventory has 103
operations with only contract evidence. A03 and A92 remain open.
[Installed and pinned REST results](inventory/r5-card-spec-native-rest-replay.json).

### Agent administration, Board sharing and cold Board deletion

The two installed editions matched in 50 cases across 16 REST operations.
The replay covered agent editing and deletion, Board grants and overrides,
credential rotation, Board creation and listing, and sharing with role
updates and revocation. Cross-Board share writes were refused. The surviving
grant and share were readable after restart. The new Board defaults differed
only as authorized by R02. Both editions performed the same legacy Card
transition flag refresh when restarting. Lite refused the previous credential
with HTTP 401 and accepted its replacement. The capture stores a redaction
marker for issued credentials. All 65 installed tests and the source
checkout's import-origin check passed.

On a fresh Lite home started with `serve` auto-init, deleting a disposable
Board removed its SQLite row and returned HTTP 500 with one erasure job
pending. The tagged pair used its normal `init` sequence and returned
HTTP 204 with no pending job. Lite's Global Discovery binding was absent
when the strict erasure phase started. Explicit `init` created the binding.
After the retry became due, the worker completed the existing job and the
surviving Board, agent grant and share were readable.

The administration replay qualified 16 additional operations and left 87
operations with only contract evidence at that revision.
[Agent administration and cold erasure replay](inventory/r5-agent-board-admin-rest-replay.json).

### Cold Board deletion fixed in the installed wheel

First `serve` now uses the same fenced Global Discovery initializer as
`init` and clears the starter graph bootstrap intent only after both graph
stores are ready. The new Lite wheel and tagged pair returned HTTP 204 with
an empty body, then HTTP 404 with the same error body before and after
restart. Read-only SQLite checks found no residual Board or erasure job.
The survivor and the Global Discovery binding persisted through restart.
The installed bootstrap, seed and routing selection passed 45 tests.
The installed smoke passed backup and restore and confirmed the public
catalog of 19 MCP tools and eight resources.

The repeat used the original wheel digests and reproduced both historical
deletion captures byte for byte. The original run logged one stale outbox
execution update in each edition. The repeat logged one in the tagged
edition and zero in Lite. The deletion and restart checks passed in both
editions. The fix qualifies Board deletion under
KEEP and brings the count of native REST operations with only contract
evidence to 86. A03, A04 and A92 remain open.
[Installed and tagged Board deletion replay](inventory/r5-cold-board-delete-fix.json).

### Catalog exchange, Checklist and Resource Gate, and local Metrics

The installed Lite wheel and the two pinned packages matched in 56 cases
across 22 retained HTTP operations. Design System export preserved the
authored tokens after a dry run and a committed version update. The default
Board template import preserved its checklist mode. Setting its default
guideline appended a version with the selected immutable revision and kept
the earlier version in export history. The same export, guideline and local
Metrics state were readable after restart.

Both editions rejected a stale checklist revision with HTTP 409 and
reopened the blocking mode after restart. The same pending Spec was denied
in blocking mode and allowed after the board changed to advisory. The
Resource Gate denied coverage for a Spec with an uncovered mockup while the
Board requirement was enabled and allowed the same Spec with the setting
disabled. Both responses retained the mockup obligation.

The local Metrics replay covered disabled consent, incomplete opt-in,
event admission, export and purge. All 95 selected installed tests passed,
including the telemetry tests with their repository fixtures. The responses
matched after checking the two authorized R02 settings defaults and
normalizing fixture clocks, identifiers, ports and paths. A fresh replay
recreated the recorded checklist revision and mockup in disposable stores.
Both editions reproduced all 56 normalized response digests and the
installed tests passed again. The repository now holds the captures and
JUnit results. The inventory
has 64 retained operations with only contract evidence. A03, A16 and A92
remain open.
[Paired catalog, gate and local Metrics replay](inventory/r5-catalog-gate-rest-replay.json).

### Lineage, Discovery and graph exploration on the installed runtimes

The installed editions matched in 58 cases across 12 HTTP operations.
Bounded lineage returned the same two paginated predecessors. The visual
graph preserved all three directed `precedes` edges through a branch and
merge. Both editions matched all 19 restart reads. Discovery returned the
same intent catalog and scoped selector options. Its history retained the
last 50 entries for the requested Board and user, and saved searches
remained scoped to their Board.

Native graph analytics returned the same weak components, acyclic order
and reachable downstream Specs. After the servers stopped, the runner
enabled temporal tracking and lexical indexing in each disposable Board
graph. Both installed servers then read the retained revision, returned
its title change in the diff, and ranked the same fixture results. The
original paths and primary stores were outside those test homes. Both
editions returned HTTP 500 for an unsupported readiness node type and for
historical content without temporal tracking.

All 66 retained graph tests passed. The separate installed Lite MCP
correction test passed and verified the authorized `corrects` relation.
The repeat of all 67 installed tests passed on the same wheel and the
repository now holds the JUnit results and pinned test selection.
The earlier automatic projection probe returned HTTP 503 in all 24 attempts
per edition. After the runner enabled temporal tracking and lexical
indexing in the disposable graphs, eight native requests returned HTTP 200
in each edition. Four paired responses differed in their snapshot sequence
values. A subsequent replay waited for the commit catalog and then for the
complete topology of four nodes and three edges. All 58 paired cases and
19 restart reads verified. The initial commit history remained a prefix
of the later read. The verifier checked predecessor order and page
boundaries against the actual Spec IDs before comparing the fixture labels.
The repository holds the paired captures and readiness measurements.
The inventory has 52 retained operations with only contract evidence.
A03, A04 and A92 remain open.
[Paired graph exploration and Discovery replay](inventory/r5-exploration-rest-replay.json).

### Installed stage snapshots, validation audits and entity reports

The wheel and the tagged packages matched in 67 cases across 18 HTTP
operations. The replay completed an Ideation through Review, Approved and
Evaluating, then created a Refinement with its inherited context. It read
the immutable Research Decision head, stage snapshots, current assessments
and technical audits for Ideation, Refinement and Spec. The Approved
Refinement rejected a stale override write. The accepted override kept
the exact audit ID, reason and edition after completion and restart.

The Resource Gate prevented the same Ideation from leaving Evaluating
in both editions. Lite returned HTTP 409 and named the missing architecture
and mockup. The tagged server returned HTTP 500 for the same refusal.
The matrix authorizes this transport delta under M08/A1-06.

Both editions checked the entity-report fingerprint before download. An
authored title change invalidated the old fingerprint. The active Markdown
and HTML reports matched after normalizing their generation clock and
fixture identifiers. Workspace tokens advanced through the Spec assessment
workflow and remained stable after restart. The explicit fixture policy change
advanced the tagged Board revision once because its R02 default differed.

All 12 restart responses matched their captures in the same edition. All
186 selected installed tests passed. A new run on the same wheel passed
all 186 tests again. The repository holds the JUnit results, test selection
and the eight original runner hashes. The fresh paired REST replay verified
all 67 cases, including both export formats. Both rendered record dates
matched the authored REST record before clock normalization. The Resource
Gate reproduced both authorized status codes and preserved the Ideation's
state. The inventory has 34 native operations
with only contract evidence. A03, A04, A16 and A92 remain open.
[Paired stage validation and report export replay](inventory/r5-stage-validation-rest-replay.json).

### Installed Spec planning, regression links and architecture authoring

The installed editions matched in 45 cases across 11 HTTP operations.
The single-node Spec write kept its structure revision, returned its
original receipt on replay and rejected a stale write. The Test Card
requirement decision moved from required to optional and back to required.
The retry appended no third history record, and the older note remained
available through the record-specific read. The Bug kept its second test
link after the first was removed twice.

Coverage retained five delivery rows and the same structural totals after
restart. The graph detail grew from 28 to 33 items in both editions while
the freshness indicator changed from incomplete to unknown. The
full-projection checkpoint remained unavailable in both editions. The paginated Decision
impact reads retained the same four confirmed paths. The replay checks the
returned page order within each edition before comparing normalized targets.

Both editions kept Card architecture read-only and allowed an existing
Excalidraw canvas to be edited and compared by version. Under A1-10, Lite
accepted a new Mermaid diagram on a Spec where the tagged server required
Excalidraw. Lite rejected invalid Mermaid syntax with HTTP 422 and returned
the current and earlier sources intact after restart.

All 76 selected installed tests passed again on the recorded wheel. The
fresh Mermaid replay verified the authorized difference and both Lite
revisions after restart. The fresh paired REST replay verified all 45
cases. Before activation, coverage returned five delivery rows while
the graph was unavailable. The activated graph was observed at 28 and
33 items with the same delivery rows and structural summary. The final
33 items and four confirmed Decision impact targets persisted across a
restart. Six planning responses were compared at that settled state.
The inventory has 23 native
operations with only contract evidence. A03, A04 and A92 remain open.
[Paired planning and architecture replay](inventory/r5-planning-authoring-rest-replay.json).

### Installed Code Traceability mutations and reads

Two isolated installed services qualified seven REST operations, with 21 paired
REST cases and five stable reads per package after restart. Both cleared a
Code Evidence disposition with the current Spec version, rejected stale and
repeated clears, preserved the implementation target, and retained Evidence
and receipt revocations across restart. Repeating either revocation returned
the original record. The receipt list preserved the original accepted row,
and the detail returned revoked currentness. The Spec projection continued
to label the receipt head as current in both editions.

The pinned local REST principal refused receipt submissions with HTTP 403.
The tagged MCP accepted the agent, created one receipt per Spec or Card,
and replayed each submission. Lite REST achieved the same receipt facts and
rejected a human principal and an invalid challenge. Assigned keys read the
list and projection. An unassigned key received HTTP 404 on Lite for both
reads. The tagged receipt list returned an empty HTTP 200 from the local
principal. This credential delta is covered by M02/M14/A1-01/A1-02.

The implementation-target execution REST route returned HTTP 403 with
`code_investigation_actor_kind_required` for an assigned agent key in both
packages. The repeated installed suite passed all 111 tests. Two focused
dispatch probes returned HTTP 200 from the execution route in the saved
Board Settings fixtures for the REST and MCP cases. The 21 paired cases,
five restart reads per edition, and installed test artifacts are archived.
Sixteen pinned REST operations still only have
contract evidence. A03 and A04 remain partial, and A92 remains pending.
[Code Traceability replay](inventory/r5-code-traceability-rest-replay.json).

### Installed cognitive readiness and candidate decisions

Twenty-eight paired REST cases qualified four KEEP operations. Both installed
editions paginated candidate decisions, filtered by source and status, and
isolated each Board's records. Dismissal, no action required, linking an
existing formal decision, and promotion retained their audit references.
Promotion created one formal decision in the selected Spec. An unrelated
candidate remained proposed, and another Board remained unaffected. The
promoted source's badge cleared while its ledger status changed to
consolidated. Readiness metrics moved one pending source into terminal
history. Seven readbacks were identical after restart in each edition.
A fresh replay reproduced all 28 normalized responses and seven
restart reads per edition. The paired wheel members matched the
installed packages byte for byte, and all 48 selected Lite tests
passed again.

The cognitive-effectiveness inventory returned HTTP 503 with
kg_metric_unavailable on two disposable Boards in both editions. Health
reported unavailable parity on the first Board and incomplete graph metrics
on the second. At this stage, the positive inventory path and eleven
other native REST operations still lacked qualifying behavior evidence.
A03 and A04 remain partial, and A92 remains pending.
[Cognitive REST replay](inventory/r5-cognitive-rest-replay.json).

### Installed semantic guideline exceptions and waiver history

Twenty paired REST cases qualified four KEEP operations in the installed
tagged and Lite packages. Both returned active and revoked guideline
exceptions with Board scoping, status filtering and stable pagination.
Both approved, rejected and revoked optional waivers with revision
checks and idempotent retries. The waiver audit chain retained separate
requester and reviewer identities. The fresh paired run reproduced all
20 normalized responses and all ten persisted reads per package after
restart. All 47 selected tests passed again on the installed Lite wheel.

Three positive paths remain unqualified. Creating and revoking a semantic
guideline exception each returned HTTP 409 because the use cases generated
36-character event identifiers while the installed SQLite check required
64 characters. Waiver revalidation returned HTTP 500 because the REST
adapter passed evidence_refs to a command that does not accept it. Both
packages exhibited these faults. The failed writes preserved the prior
exception and waiver records. Eight native REST operations still lack
qualifying behavioral evidence. A03 and A04 remain partial, and A92 remains
pending.
[Semantic exception replay](inventory/r5-semantic-exceptions-rest-replay.json).

### Installed human progress and Code Evidence rebase preview

Fourteen paired cases qualified two KEEP operations. Both packages
stored a human progress declaration and its correction as separate
audited records. Retrying returned the first receipt. The route rejected
stale, foreign and forged requests and refused a delivery report without
technical proof. The Card stayed in progress, with two human records and
two audit events after restart.

The rebase preview bound the original and target Refinement snapshots,
validated its digest and found one additional Code Evidence item. It
showed the proposed delivery context change from brownfield to hybrid.
A wrong digest was rejected. Applying the valid preview returned HTTP 500
in both packages. The SQLite adapter's signature lacks eight context
parameters required by the Core port. The Spec stayed tied to its
original version and snapshot. The fresh paired run reproduced all 14
normalized responses and all four persisted reads per package after
restart. All 26 selected tests passed again on the installed Lite wheel.

Six native REST operations still lack qualifying positive behavior.
A03 and A04 remain partial, and A92 remains pending.
[Human delivery and rebase replay](inventory/r5-human-delivery-rebase-rest-replay.json).

### Spec cancellation dialog keyboard ownership

The installed Lite package previously exposed both the Spec workspace and
its cancellation confirmation as modal at the same time. The corrected
workspace exposes the cancellation dialog as modal while it is open and
restores its own modal state on dismissal. Chromium verified visible focus
in the reason field, both Tab directions, Escape and Keep spec at 1440×900
and 390×844. Both dismissal paths returned focus to the launcher and cleared
the draft reason. The browser issued no Spec writes and the Spec readback
stayed identical.

All 140 targeted frontend tests passed. The installed wheel served 79
verified assets and its OpenAPI matched all 463 operations. The 1407
non-frontend members matched byte for byte, apart from the separately
checked RECORD and two packaging metadata fields generated by Hatchling.
A62 remains partial for the remaining interface.
Fresh installations of tagged Community and both Lite packages reproduced
the recorded keyboard outcomes. The 12 browser captures, unchanged Draft
Spec readback and 140 passing frontend tests are archived.
[Spec cancellation keyboard verification](inventory/r5-spec-cancellation-keyboard-verification.json).

### Cognitive readiness rollout on installed packages

The Lite and pinned Community packages agreed in seven isolated tests of the
native completion gate. An expired cognitive skip blocked only when both
the global rollout and the Board blocking policy were enabled. Active items
remained subject to the independent consolidation gate. The cognitive ledger
stayed unchanged after each evaluation.

The installed REST preview and move returned the corresponding blockers
for an expired skip and pending consolidation in both packages. The cards
stayed in progress without a new conclusion. The other REST fixture cases
reached separate delivery, resource or scope gates. Both Board PATCH
responses omitted the rollout policy and neither stored the submitted
value. The test set the policy in disposable databases to exercise it.
A16 remains partial.
[Cognitive readiness rollout verification](inventory/r5-cognitive-readiness-rollout-verification.json).


### Installed cognitive effectiveness inventory

Both installed packages returned HTTP 200 for an unmaterialized legacy
Board whose Health census confirmed zero operational sources. The empty
inventory reported zero totals. With two durable cognitive ledger entries,
the inventory reported one observed candidate and one no-action closeout.
Artifact filtering, candidate-log field visibility, all three layers and
invalid inputs behaved identically. Ten normalized responses matched in
both packages before and after restart. All four fresh captures matched
the original normalized digest. The ledger stayed unchanged.

The activated control Board returned HTTP 503 in both packages because
Health reported unavailable graph metrics. Its ordinary graph stats and
Cypher reads returned HTTP 200. The evidence qualifies the inventory route
for the covered ledger path. Positive inventory of a materialized graph
remains unverified. Five native REST operations lacked a qualifying
positive replay at this stage. A03 and A04 remain partial, and A92 remains
pending.
[Cognitive effectiveness inventory replay](inventory/r5-cognitive-inventory-rest-replay.json).


### Implementation target execution receipt admission

The stock REST route rejected all three credential conditions in each
installed edition before and after restart. Requests with no key, an
unknown key or an assigned agent key all returned HTTP 403. Both local
authentication providers resolve a human principal for this dependency,
and the route requires an agent principal. The denied calls wrote no
execution record or audit event.

The tagged MCP tool accepted a fresh attestation for the target revision
and returned the same receipt on replay. One row and its matching audit
event survived restart. The Lite MCP catalog retained 19 tools and omitted
this formal receipt writer under R03. Both installed Lite integration
cases reached the retained HTTP handler and persisted a receipt with an
agent principal supplied by the test fixture. A fresh run pinned to the
same editions reproduced the six denials per edition, the persisted
tagged MCP receipt and both installed Lite handler cases. The stock
REST build at this stage lacked a positive replay. A03 and A04 remain
partial, and A92 remains pending.
[Target execution credential replay](inventory/r5-target-execution-credential-replay.json).


### Board settings, contextual Help and About keyboard navigation

Chromium replayed the Header menu and its dialogs in the tagged and Lite
packages at 1440×900 and 390×844. Both packages let users open contextual
Help from Board Config and Global Default, dismiss it with Escape, and
return focus to the invoking control. Board settings stayed unchanged in
the REST readbacks. Browser writes were limited to runtime activation.

The Lite menu had an accessible name. Board settings and About placed and
contained visible focus and returned it to the menu on dismissal. Board
settings exposed labelled tab panels. Arrow keys, Home and End moved
focus, while Enter or Space selected the tab. The archived rerun kept
these checkpoints at both sizes and captured Global Default after it
loaded. Help on Board Config took 66 tab presses in the fresh fixture
and 61 in the earlier fixture. All 72 focused frontend tests passed,
including the added native disclosure check. A62 remains partial across
the wider interface.
[Installed Board settings keyboard replay](inventory/r5-board-settings-help-keyboard-verification.json).


### Current strict audit of packaged frontend files

The current strict check failed on 32 stale generated frontend review
bindings. The reviewed archive matches all 80 tracked frontend files,
including the contract manifest. Installed HTTP evidence covers its 79
manifest entries. The diagram comparison verified 27 pinned modules
after resolving generated import names.

The refresh corrected the two changed entry-point hashes and associated
all 32 reviews with the current frontend tree. The strict check passed
across 5,338 pinned files, with 167 verified reviews, zero stale reviews
and zero unreviewed KEEP or namespace changes. The 1,853 declaration
comparisons matched the committed results. This resolves the stale package
review check. The wider A02, A04 and A92 release criteria remain open.
[Current pinned file comparison](inventory/r5-pinned-file-delta.json).


### Installed Bug Learning policy after restart

The tagged and Lite installations agreed in five decisions on two
disposable Boards. Both initially refused Bug closeout without a Learning,
and an invalid policy edit returned 422. Changing one Board to Advisory
through REST persisted across restart and allowed that Bug to reach Done
with one conclusion. The unchanged Blocking policy still refused the
control Bug. Setting the separate cognitive consolidation skip on that
control did not bypass the Learning requirement.

Lite `pulse_next` projected the same request-local precondition as the
native transition preview in every case. On the blocked writes, the
Bug stayed in Validation without a new conclusion. The replay used
legacy Bugs without a Spec link to isolate Learning from independent Spec
delivery gates. It tested the requirement and optionality through REST.
The wider A16 acceptance remains partial.
[Installed Bug Learning policy replay](inventory/r5-bug-learning-board-restart-verification.json).


### Current installed release preservation replay

The archived frontend rerun passed 3,105 tests in 305 tagged files and
3,182 tests in 309 Lite files. The original isolated runs recorded
collection failures for a missing Guideline fixture and for the
generated Mermaid preview. Those 11 suites passed after the inputs
were restored. The test replay accounts for all 40 original case titles
that changed, with 28 authorized differences and 12 passing counterparts.
All 736 original frontend paths remain present. The 1,001 retained
declarations checked by the syntax comparison match their tagged
definitions. The two Spec modal evidence records now reference the current
source and test blobs.

The installed app retained all 425 tagged application registrations,
including the readiness requeue outside OpenAPI. The 424 public tagged
operations remain present. The resolved OpenAPI comparison classified
all 34 changed operations against the matrix and found no removals.
The authenticated MCP replay read all eight guides directly and through
`pulse_read` and confirmed the 19 public tools.

A clean installation, restart, full backup and restore-copy passed.
The restored copy validated 1,789 files. The SQLite comparison preserved
1,043 tagged schema objects through three copy upgrades. The 97-table
Board and 11-table Global Discovery Grafx catalogs matched across the
pinned, initialized, served and restored test homes. The graph comparison
worked on copies. The earlier Code Evidence replay stays tied to the
wheel that ran it via its committed preservation record. The wider
A02, A03, A04, A16, A62 and A92 criteria remain
open.
[Current installed wheel replay](inventory/r5-current-wheel-preservation.json).

### Preservation across the two latest audited wheels

The installed wheel from `d83efa3e` differs from the preceding audited
product in six matrix-authorized frontend files covering Story form
accessibility and Excalidraw import focus. The two wheels have 1,407
identical payload files outside the frontend. Generated distribution
metadata changed its format and build tool version, and the record was
regenerated for the new bundle.

The current wheel reproduced the previous canonical OpenAPI document with
463 operations and eight framework documentation responses. It exposed 19
MCP tools, returned identical content via both read paths for eight guides
and served 79 frontend assets matching the wheel. Initialization, restart,
backup and restoration passed in isolated homes.

The archived wheel was recovered with its original SHA-256. The strict
replay reproduced the live HTTP and MCP captures and both source audits
byte for byte. A fresh install rebuilt and restored the 1,789-file backup.
The historical frontend run needed an isolated recheck for one focus test
that timed out. The fresh run passed all 3,184 cases in 309 files in one
run, retaining all 3,182 prior cases and passing both new focus tests.

The previous audit supplies the tagged SQLite and Grafx catalog comparisons.
A04 and A92 remain open for the outstanding functional comparisons with the
tagged releases.
[Current wheel delta evidence](inventory/r5-current-release-delta-audit.json).

### Installed Design System gate after restart

The tagged application and the current Lite wheel matched in nine mockup
writes across two disposable Boards. The edited Board remained pinned to
Design System revision 1 after the catalog advanced to revision 2.
Both editions kept the Off and Advisory outcomes and preserved one
advisory audit tied to the original mockup.

After restart, Blocking rejected a missing binding, a wrong identity,
the unpinned catalog revision and an edit without evidence. Each refusal
preserved the Spec revision and mockup list. An edit with evidence for
the pinned revision persisted, and the Off control Board still admitted
an unbound mockup. The wider A16 criterion remains partial.
[Installed gate replay](inventory/r5-design-system-gate-restart-parity.json).


### Tagged UI declaration captures

Fourteen additional tagged declarations now have reviewed primary captures
from the dependency and reference views, revision history and Board
settings. The inventory records distinct views for existing declarations,
including desktop and mobile About and the reverse dependency direction.
The paired creation form captures show all five forms at both widths.
The browser opened and dismissed them without writing entities. The screenshots
are linked to the original declaration and checked against the tagged
evidence and capture hash. A02 remains partial for the rest of the
rendered inventory.
[Tagged declaration captures](inventory/ui-baseline-captures.json) ·
[Creation form comparison](inventory/r5-stage-creation-visual-pair.json).


### New Story form accessibility

Chromium found one named control in the previous installed Story creation
dialog. The new wheel exposes all eight names, the three required states
and the existing Status explanation. Tab and Shift+Tab stayed inside the
dialog and Escape returned focus to New Story in both editions.

At 1440 and 390 pixels, the corrected form created one Story with the
named controls and keyboard submission. Native REST read back the topic,
draft status and all entered content. All 19 Stories panel cases passed.
The rebuilt wheel served its 79 manifest entries, and 27 diagram modules
matched the pinned comparison after resolving generated imports.
The wider A62 acceptance remains partial.
[Installed Story form evidence](inventory/r5-story-form-accessibility-verification.json).


### Board policy coverage on the installed wheel

The replay wrote and read back all 58 typed Board Settings paths after
restart in a disposable home. Partial edits preserved unrelated values.
On the same Spec fixtures, REST and pulse_next agreed across 17 planning
components. Board edits changed the decisions of 13 components, including
coverage, Task links, validation, lint, architecture, resource coverage
and Code Evidence. The edited and control Boards kept their respective
decisions after restart. The three Board settings frontend suites passed
134 cases.

The coverage record maps all 59 gate contracts to their configuration and
existing evidence. It records the supplementary cognitive readiness gate
under its own earlier rollout replay. The stored cognitive policy still
requires that rollout and is outside the typed Board Settings API in both
editions. A16 remains partial for the decisions outside this live replay.
[Board policy coverage and native observations](inventory/r5-a16-gate-policy-coverage.json).

### Refinement cognitive closeout after restart

The tagged and current Lite installations matched in five native REST cases
per edition. Pending consolidation blocked the Approved to Done transition
on both disposable Boards. After restarting, the Board with the saved
consolidation skip allowed the transition and wrote one Refinement snapshot.
The control Board remained blocked. Restoring the original setting blocked
a second pending Refinement on the edited Board.

The transition preview agreed with every write. Blocked writes preserved the
Refinement and created no snapshot. Pending ledger bytes matched throughout,
including after the successful closeout. This qualifies the Board setting
and the retained Refinement gate for A16. Wider gate verification remains
open.
The fresh tagged and Lite installations repeated all five decisions each.
The REST readbacks and pending ledger checks reproduced the original results.
[Installed Refinement policy evidence](inventory/r5-refinement-cognitive-policy-restart.json).

### Materialized cognitive inventory diagnostic

The tagged and latest Lite installations returned the same results for
22 native Grafx queries across 11 node types on disposable, materialized
Boards. After those reads, KG Health reported the Board graph metrics
available in both. The inventory still returned 503
`kg_metric_unavailable` before and after restart.

A separate diagnostic restart observed the installed digest parity
collector receive `graph_health_deadline_exceeded` from the routed graph
adapter in both editions. In an instrumented Lite restart, the deadline
check raised before the Global Discovery reader acquired the Grafx lease
for the digest parity query. In a separate run without the trace, a native
Global search and the Board graph stats each returned 200 in both editions.
The inventory returned 503 once before those reads and four times after
them in each edition.

The fresh replay reproduced all 22 query results, the pre-lease deadline
stack and all five inventory denials in each edition. It used a Story
wheel rebuilt from the recorded source commit and verified all 1,489
installed Lite members. The rebuilt archive has its own digest. All 20
focused cognitive and graph-health source tests passed again. That
recorded run returned HTTP 503 for all materialized inventory reads.

The current installed Community and Lite wheels were also checked with
nonempty graphs. Both accepted all three Spec dependencies and returned
them through relational Lineage. After restart and activation, both Grafx
reads returned the Board root, two Spec roots and the source-to-middle
`precedes` edge. The destination projection was still claimed in the
consolidation queue. KG Health identified the graphs as materialized and
reported unavailable metrics. The inventory returned HTTP 503
`kg_metric_unavailable` in both editions. All three Spec rows stayed
unchanged during those reads and both disposable databases passed their
integrity checks.
The default CI inventory check reads the committed endpoint matrix and
the paired graph observations. It rejects an altered endpoint result or
inventory status even when the replacement artifact checksum matches.

The settled-queue replay used a materialized graph with one draft Spec
and verified that its graph identity and empty consolidation queue
survived restart. Lite returned HTTP 200 on two of 19 reads, both before
restart when digest parity was available. Community returned HTTP 503
on all 19 reads. All 15 reads after restart returned HTTP 503 in each
edition, even with successful native Global Search, Grafx stats and
subgraph calls. In both editions, the diagnostic immediately preceding
the rejected inventory requests reported a failed Global Discovery
read, unavailable Board layer metadata or an exhausted probe budget.
Both successful Lite reads returned a read-only inventory with no
cognitive artifacts for the draft fixture. The use case, parity builder,
digest input collector and probe budgets match the pinned Core after
namespace relocation.

In a follow-up on the same stores, each unmodified installed edition
returned two consecutive HTTP 200 responses after each of two restarts.
The replay read the native subgraph and Global Search endpoints before
requesting Health and the inventory. The four restart runs each returned
three or four HTTP 503 responses before the two successes. The successful
Community and Lite bodies matched after removing only the Board ID and
generation timestamp. The Spec and graph identities stayed stable and
the consolidation queues remained empty.

A separate process-local experiment increased only the parity probe
budget from 0.30 to 3.0 seconds. Both editions returned HTTP 200 on all
four reads with that change. The stock comparison in the same experiment
returned one of four successful reads in Community and two of four in
Lite. The production configuration retains the pinned deadlines.
[Paired inventory observations](inventory/r5-cognitive-inventory-rest-replay.json).

### Excalidraw import keyboard navigation

Chromium exercised the native Spec Architecture import at 1440 and 390
pixels on the previous and rebuilt Lite wheels. The named dialog now
receives focus, wraps Tab and Shift+Tab, and restores the launcher on
Escape. After a confirmed import, focus goes to Refresh while the parent
resource reload can disable the launcher again. The mobile JSON editor
grew from 44 to 324 pixels, with Cancel and Import visible.

Native REST read back both diagrams and their Excalidraw shapes after
restart. The rebuilt wheel served all 79 manifest entries. All 38 focused
tests passed, and the 27 packaged diagram modules matched the pinned
comparison after resolving generated imports. The build used Hatchling
1.33.0 and core metadata format 2.5. All non-frontend payload members
were byte-identical. A62 remains partial across other UI flows.
[Installed import results](inventory/r5-excalidraw-import-keyboard.json).

### Bug regression threshold after restart

The installed Lite replay kept the Bug regression gate enabled and changed
one Board's minimum severity from major to critical. After restart, a major
Bug could start on that Board. A critical Bug there and a major Bug on the
control Board remained blocked. Restoring the major threshold blocked a
fresh major Bug. Preview, mutation and stored card status agreed in all
seven Lite cases.

In the pinned Community package, preview read the severity enum's value.
The move converted the enum to text such as `BugSeverity.MAJOR`, which the
gate ranked as minor. Six moves succeeded despite a blocked preview. The
control at the minor threshold blocked in both preview and move. The
installed Core check reproduced the enum fallback.
The Lite move already preserves the string-valued severity. The replay
used disposable stores. A16 remains partial across other configurable
gate decisions.
The fresh replay reproduced all seven Lite and eight tagged decisions.
Both tagged wheels matched the original checksums. The Lite wheel carries
a different archive checksum and matches all 1,485 payload members of
the pinned source commit and the installed bytes.
[Board policy coverage and paired Bug observations](inventory/r5-a16-gate-policy-coverage.json).

### Installed Lite-only REST destinations

The current Lite CLI exercised eight added operations in 26 HTTP cases
on a disposable home. An assigned agent read a paginated activity feed
and marked one mention as seen. Repetition did not create another seen
record. The requests checked missing and unassigned credentials and
rejected a cursor reused with a different activity filter.

The same package returned the architecture authoring schema, attributed
one Spec mockup annotation to the local operator and copied the selected
mockup and answered Q&A to a Card. Repetition did not duplicate the
mockup. A read-only Card snapshot rejected annotation. Activity, mention
history and summary, schema, annotation, copied mockup and Q&A comment
matched after restart.

Two current installed-package integration tests reconfirmed Board and Spec
scope progress and bound Amendment coverage confirmation. The earlier
live records show non-empty Board and Spec progress across restart and
confirmation advancing Path B from `coverage_pending` to `path_b_ready`.
The matrix now links behavioral evidence to all eleven Lite-only routes
that previously had contract evidence alone. Four inherited Community
routes still lack a qualifying positive replay, as listed below. A03
remains partial.
The strict verifier passed the archived replay and both integration
tests against the rebuilt package from the same source commit.
[Installed Lite REST evidence](inventory/r5-lite-added-rest-replay.json).

### Entity Export tagged captures

Chromium opened the native Entity Export dialog for a Story and a Spec
at 1440 × 960 and 390 × 844 on both installed editions. Keyboard focus
entered the named dialog and wrapped with Tab and Shift+Tab. ArrowRight
and Enter selected Preview & manifest. Escape and the successful download
both restored the invoking control's focus and the parent's original
modal state.

The four Story downloads contained Markdown. The four Spec downloads
contained passive HTML and the authored Spec description. The current
scope was sealed before each attachment request. Source entity records
matched their pre-export reads. All 21 focused frontend tests passed.

The rendered inventory links seven declarations to tagged settings and
preview captures. Source checks verified all five original launchers.
The browser replay covered Story and Spec. A02 and A62 remain partial
across their wider scopes.
[Entity Export evidence](inventory/r5-entity-export-browser-verification.json).

### Installed agent guidance

The Refinement and Task Submission guides now name the published Lite
resources and copy Board-scoped `pulse_read` and `pulse_next` calls.
Refinement shows the retained optional Code Evidence REST paths. Task
points to `pulse_report_progress` for criteria and scenario results.
Policy Governance Help points to the published Project Resources guide
and local OpenAPI for policy evaluation and waivers.

Four Chromium runs on the installed wheel covered both workflows at
1440 and 390 px. Enter opened and copied each guide, and Escape
returned focus to the invoking control. The copied instructions matched
the live OpenAPI paths, published guides and Lite tool contracts. All
45 focused frontend tests passed. The installed package served all 79
frontend files, and the 27 pinned diagram modules matched after resolving
regenerated imports. This is focused evidence for A04, A22, A62 and A92.
[Installed agent guidance evidence](inventory/r5-installed-agent-guidance.json).

### Tagged populated screens and Code Evidence

All 48 archived screenshot pairs for the populated Board were verified
from the PNGs and connected to the pinned lists, modal details, Task
comments and Q&A. The mappings include both layouts and both themes.
The RGB replay reproduced the original comparison in all 48 pairs.
Twenty-four were pixel-identical. The Code Evidence and Investigation
Receipt screenshots were verified against their original Git blobs.

The catalog has 94 primary declaration bindings and 89 additional
views. The A02 evidence added here covers 19 declarations, including
the shared paginator, Kanban cards and columns, and receipt indicators.
The rest of the rendered inventory remains open.
[Rendered capture audit](inventory/r5-rendered-capture-coverage.json).

### Optional Implementation Target receipts over REST

The installed Lite wheel authenticates active local agent keys for the
retained resolution and execution receipt routes. The request transaction
checks the Board assignment. Both routes kept their OpenAPI schemas and
Core validation. The public catalog still has 19 tools.

The replay covered 20 credential and repeat cases before and after
restart. An assigned key wrote one resolution and one execution record.
Each had one audit event, and exact retries returned the same records.
Requests without a key returned 403. Invalid keys returned 401, and a
valid key without Board assignment returned 404. A different execution
payload with the same idempotency key returned 409. The Task's lifecycle
and subject revision stayed the same. A fresh run on the reconstructed
wheel reproduced all 20 credential cases, both persisted receipts and
all 48 focused tests. The installation check verified 1,489 wheel
members. Both wheels were reconstructed at their original digests.

This qualifies the missing positive execution REST path for A03. Four
inherited REST operations still lack a qualifying positive replay.
[Assigned-agent receipt evidence](inventory/r5-target-receipt-rest-admission.json).

### Remaining A03 positive REST paths

The tagged and Lite packages exposed the same four request failures.
The replayed failures preserved the affected records. A03 remains
partial and A92 remains pending.

| Operation under `/api/v1/boards/{board_id}` | Observed failure | Evidence |
| --- | --- | --- |
| `POST /policy-waivers/{waiver_id}/revalidate` | HTTP 500. The handler supplies `evidence_refs`, which the command rejects. | [Installed semantic exceptions replay](inventory/r5-semantic-exceptions-rest-replay.json) |
| `POST /semantic-guideline-skips` | HTTP 409. The write supplies a 36-character event ID to a 64-character SQLite constraint. | [Installed semantic exceptions replay](inventory/r5-semantic-exceptions-rest-replay.json) |
| `POST /semantic-guideline-skips/{skip_id}/revoke` | HTTP 409. Revocation hits the same event ID constraint. | [Installed semantic exceptions replay](inventory/r5-semantic-exceptions-rest-replay.json) |
| `POST /specs/{spec_id}/code-evidence/rebase` | HTTP 500 on applying a valid preview. The SQLite adapter lacks eight context parameters required by Core. | [Installed rebase replay](inventory/r5-human-delivery-rebase-rest-replay.json) |

The outstanding decision is whether to authorize corrections in this
release under DEFAULT KEEP. The intended behavior of waiver evidence,
the exception-event ledger, and the Spec rebase context would need to be
specified and confirmed on isolated installed stores.

The cognitive inventory has a distinct, tested availability contract.
The tagged and Lite service function, use case and REST handler match
after namespace normalization. When graph health returns a non-null
metric status besides `available` or `ok`, the service returns HTTP 503 with
`kg_metric_unavailable`. The paired installed replay covers that response
and successful reads after native warm-up and restart. All 12 focused
RKG-01 cases passed on Lite, including the pinned assertion for the
unavailable-metrics response.
[Cognitive inventory replay](inventory/r5-cognitive-inventory-rest-replay.json) ·
[RKG-01 tests](upstream/core/tests/test_cognitive_effectiveness_inventory_rkg01.py).

### Spec cognitive closeout after restart

With delivery evidence set to advisory, the installed tagged and Lite
packages blocked completion when the Spec itself or an active Decision
had pending cognitive consolidation. After restarting, only the Board
with `skip_cognitive_consolidation` enabled could complete those Specs.
Each successful transition wrote one status history entry. The native
ledger updated its metadata and marked the Spec linked to the pending
Decision. All original pending source references stayed pending.

The control Board still rejected both cases after a second restart.
Restoring the edited Board's original setting blocked a fresh Spec.
The raw REST captures and the final isolated stores confirmed seven
rejections and two completions per edition. A16 remains partial across
the remaining gate policies.
Fresh installations of the pinned packages repeated all 18 native
decisions. A ledger metadata update triggered the bytewise assertion in
both capture phases. The final reconciliation verified the REST responses,
pending source references and stored status history for every fixture.
[Spec cognitive closeout evidence](inventory/r5-spec-cognitive-policy-restart.json).

### Agent submission guide clipboard refusal

The installed Refinement and Task guides display a selectable read-only
workflow when Chromium denies clipboard access. The focused test
reproduced the missing fallback before the correction. At 1440 and
390 pixels, all four browser cases reached the fallback by keyboard,
selected the full text, and copied the same workflow after permission
was restored. Escape returned focus to the guide launcher.

All 46 focused frontend tests passed. The installed wheel served all 79
manifest assets, and the 27 diagram modules matched the pinned bundle
after resolving regenerated import paths. The backend payload and live
OpenAPI matched the preceding release candidate. This covers clipboard
access for these two guides. A62 remains partial across the rest of the UI.
[Installed clipboard evidence](inventory/r5-guide-clipboard-verification.json).

The focused reruns rebuilt both historical guidance wheels with their
original SHA-256 digests. They verified 45 and 46 frontend tests and four
installed browser cases per wheel. Each installation used a disposable
store and served 79 assets. The clipboard rerun also reproduced the
missing fallback in the predecessor and verified keyboard selection,
successful retry and focus restoration in the corrected package.
[Installed guidance evidence](inventory/r5-installed-agent-guidance.json) ·
[Clipboard rerun evidence](inventory/r5-guide-clipboard-verification.json).

### Same-wheel release qualification

The installed wheel from `036fbe8e` served all 79 frontend assets. The
fresh frontend replay passed 3,185 tests in 309 files, retaining all
3,184 cases from the preceding audit and passing the manual clipboard case.
The pinned comparisons checked 5,338 files, 1,005 UI
declarations and 27 packaged diagram modules. The seven source files
changed since the preceding full release audit resolve to MODIFY entries.
The source audits, installed registry captures, and live REST and MCP
captures reproduced their recorded checksums.

The live OpenAPI retained all 424 tagged operations. The matrix accounts
for 34 changes to those contracts and 39 additions. The installation
registered 464 application routes. Its 48 focused REST tests reproduced
the previously qualified target receipt dispatch. The MCP listener
advertised 19 public tools and all eight guides. Each guide returned the
same content through the resource URI and its authorized tool fallback.

The historical restore returned HTTP 503 on its first Board activation
and opened both graphs on the next start. A fresh installed run of the
same wheel restored and verified all 1,789 backup files and opened both
graphs on its first restored start. The archived startup logs redact
temporary test credentials. In a separate copy upgrade from version 408
to 411, SQLite preserved all 1,043 tagged schema objects. The installed
and restored schemas matched. All runs used disposable stores.

These checks qualify the current package across the four surfaces.
A03 still requires the four positive REST replays above. A04 and A92
remain open for the remaining functional comparisons beyond this run.
[Installed release qualification](inventory/r5-installed-release-qualification.json).

### Cold graph activation after restoring a copy

The historical backup copies reproduced HTTP 503 on the first
activation of the starter Board in the `036fbe8e` and `d83efa3e` wheels.
Both responses carried `board_runtime_busy` and `Retry-After: 1`.
The runtime log reported writer contention first and a busy reader
probe on the one-second repeat. The original release smoke had
recorded the status alone.

The installation smoke now follows the Board UI's 1, 2 and 4 second
retry schedule for this typed response. In a fresh copy on the
current wheel, the starter Board returned 503, 503 and 200 within the
same server process. The peer Board returned 200 on its first request.
Both graph reads and the saved Topic were verified. Nine focused
checks covered retry limits and failure handling. The complete
installed smoke passed restart, backup and restored startup.

Four runs with a newly verified backup returned 200 on first activation
in both Board orders. Holding the actual writer lock in separate
disposable copies produced the typed 503 in both wheels. Releasing it
allowed both Board graphs to open. The installed retry client also
recovered after two typed 503 responses in the controlled run. The
nine retry contract results reproduced the recorded checksum.
[Restored graph replay](inventory/r5-restored-graph-activation-replay.json).

### Tagged overview, menus and dialogs

All 84 archived desktop and mobile pairs were matched to the pinned
renderers for 21 views. They cover the five stages, Board navigation,
the Header menu, About, Help, Agents, Board settings, Guidelines, Design
System, Analytics and Knowledge Graph. The RGB replay reproduced every
recorded pixel count and bounding box. Forty pairs matched pixel for
pixel.

The inventory now links these captures to 22 declarations. The Global
Analytics dashboard, Board list and Design System import and export
controls gained their first tagged screenshots. The Lite capture commit
is `252d2136`. A02 remains partial across the wider inventory.
[Overview capture audit](inventory/r5-overview-capture-coverage.json).

### Spec missing-reference gate after restart

The installed tagged and Lite packages exercised the same five Spec
completion cases. With both Boards set to Blocking, the native preview
reported `missing_links_open` and the move returned HTTP 409. After
the edited Board's switch to Advisory persisted through restart, its
Spec reached Done. The control Board still refused completion.
Restoring Blocking refused a fresh Spec with the same missing reference.

The diagnostic identified the missing requirement through the
relational source in both modes. The decision and its declared
reference survived every move attempt. Each denied move preserved
the Spec and its history. The successful move added one status
entry. The disposable fixtures used Advisory for the independent
delivery evidence gate. This qualifies the missing-link Spec closeout
path for A16.
The fresh installations repeated all five decisions per edition. The
archive includes each REST response and the matching installed package.
[Spec missing-link replay](inventory/r5-spec-missing-link-policy-restart.json).

### Card missing-reference gate after restart

Both installed editions refused to move a legacy Card from Validation to
Done while its Board used Blocking and the linked Test Task was missing.
After restart, the Card on the Board edited to Advisory reached Done and
saved one execution report and one move event. The control Board still
refused the move. Restoring Blocking refused a fresh Card with the same
missing reference.

Both modes preserved the linked ID and reported the missing target from
the relational source. Four refusals per edition preserved Card state
and move history. Fixture setup used disposable stores. This covers the
Card completion path for A16.
The fresh installations repeated all five decisions per edition and
confirmed that the successful move retained the execution report.
[Card missing-link replay](inventory/r5-card-missing-link-policy-restart.json).

### Lineage source paths by keyboard

The installed Community tag reached “Show lineage path” with Tab and
expanded it with Enter. The preceding Lite wheel looped around the native
disclosure. The corrected Lite wheel reaches and expands it in both
viewports, then Tab reaches “Back to graph” without leaving the dialog.
All three comparison editions exposed seven `precedes` relationships and
supported keyboard zoom and activation of the selected entity's details
button. Canvas node selection itself still requires a pointer in the
tested graph. This was observed in the tag and both Lite packages.

All 37 focused tests passed, and the ten affected files passed all 301
tests after preserving document order. The complete frontend run passed
3,183 of 3,186 tests on its first pass. All three cases that exceeded the
parallel run's five-second limit passed when run serially. Six installed
browser runs left the five relational source tables unchanged. The
corrected wheel served all 79 frontend assets and kept the live OpenAPI
document. A62 remains partial.

Fresh runs on the three installed editions repeated all six browser cases
without writes to the five fixture tables. The source replay passed the 37
focused cases and all 301 cases in the ten affected files. In the
intermediate revision, nine of the ten historical failures reproduced.
The CardModal case for a pending or failed Card switch passed on both
replayed revisions. The strict audit also checked the qualified 3,186-case
suite for the corrected revision.
[Installed Lineage keyboard replay](inventory/r5-lineage-keyboard-verification.json).

### Release qualification for the corrected Lineage wheel

The wheel from `45e054c1` served 79 frontend assets and registered 464
application routes. The live OpenAPI comparison retained all 424 pinned
operations and classified the same 34 wire changes and 39 additions. All
48 installed receipt tests passed. Authenticated MCP advertised 19 tools
and returned the same eight guides through the resource URIs and tool
fallback. Access through an unassigned Board was refused.

The installed command passed initialization, restart and full restore
without Node on the runtime PATH. Both Board graphs opened on each start.
The restored upload matched its backup manifest. Upgrading disposable
SQLite copies through versions 408 to 411 preserved all 1,043 baseline
schema objects and left each source copy intact.

The fresh full frontend run passed 3,186 cases across 309 files. It
retained every previously qualified case and passed the new focus
regression for native disclosures. The stored restore logs redact
temporary test credentials. A92 remains pending.
[Release qualification](inventory/r5-lineage-wheel-release-qualification.json).

### Code Investigation attestor policy after restart

The installed `v0.4.3` and Lite Core use cases read the saved attestor
policy from two disposable Boards after restarting the servers. With
both memberships removed, the Board using the allowlist rejected the
investigation request and receipt replays with `actor_not_in_board_allowlist`.
The Board using `granular_permission` reused both original records.
Restoring that mode on the edited Board allowed both replays there too.
Each Board retained exactly one request and one receipt throughout.

The Lite REST transport separately refused the removed agent key on both
Boards. The tagged REST transport refused it at the agent-kind check.
This qualifies the saved attestor policy in the native replay path for
A16. The wider gate acceptance remains partial.
Fresh installations repeated six native decisions per edition and
confirmed that the saved request and receipt rows stayed identical.
[Installed attestor policy replay](inventory/r5-code-attestor-policy-restart.json).

### Task start receipt policy after restart

Both installed editions read the saved 60-second receipt window after
restarting. The edited Board rejected a Task with an expired receipt.
The control Board kept its 1,800-second window and allowed its Task to
start. Restoring the longer window and requiring corroboration rejected
the edited Board's single-attestation receipt. A 59-second setting was
rejected and the saved policy stayed intact.

On the edited Board, setting target resolution to `required` allowed
the Task to start with the persisted resolution even after the receipt
expired. Both editions recorded one transition per Board. In Lite,
`pulse_next` agreed with the REST preview on both blocked starts.
The replay used disposable stores, and A16 remains partial.
The fresh paired installations reproduced the saved settings, both
refusals and both successful starts in each edition. The Lite capture
also records the two matching MCP previews.
In a current Lite replay, both Specs reached In Progress through the
native REST lifecycle before the Tasks exercised the target gate.
Authenticated REST created the investigation receipts and registered
the target resolutions. SQLite was opened read-only for verification.
After saving a 60-second limit and restarting, the edited Board refused
the Task start as expired, while the control Board let its Task start.
After a second restart, the saved corroborated-trust requirement refused
the same receipt. REST and MCP agreed on both blockers. Restoring the
original policy allowed the edited Task to start with the same
resolution. Each Task recorded exactly one move, and SQLite integrity
passed on the disposable store.
[Installed Task receipt policy replay](inventory/r5-card-target-receipt-policy-restart.json).

The current installed editions also issued new receipts for exactly
60 and 1,800 seconds from the saved Board settings. After restoring
1,800 seconds and restarting, the short receipt expired at its original
deadline. Replaying the original submission returned the same expired
receipt. Code Evidence submission refused it without writing evidence.
The uninterrupted control and a new receipt for the same Spec and source
each admitted one evidence record. Both disposable ledgers passed
SQLite integrity checks.
[Installed receipt expiry evidence](inventory/r5-board-traceability-mode-verification.json).

### Task execution receipt at completion after restart

The installed tagged and Lite editions retained the saved blocking policy
after restarting. Both refused to complete the edited Board's Task
without an execution record. The advisory control Board completed its
Task with the same missing record. Requiring corroboration also refused
the edited Task's single-attestor result. Restoring single-attestation
trust allowed completion with that same record.

Both editions wrote one completion per Board and retained exactly one
execution record and its audit event on the edited Board. All six Lite
`pulse_next` decisions matched the REST previews. The tagged edition
used native MCP to submit the execution record. Lite used the assigned
agent's REST credential. The replay used disposable stores and leaves A16
partial for the gate policies outside this run.
[Installed Task completion replay](inventory/r5-card-execution-policy-restart.json).

### Cognitive readiness at Task completion after restart

Both installed editions completed the Tasks with a future revisit or
no readiness obligation. An expired revisit blocked under the saved
blocking policy with the global rollout enabled. The advisory Board
completed a Task with an expired revisit. After restarting with the
rollout disabled, the blocking Board completed the same previously
refused Task and retained its saved policy.

Pending consolidation blocked independently. The public Board setting
allowed a retry after enabling the consolidation skip, while the expired
revisit still blocked. The inherited readiness policy remains absent from
the public settings schema and was seeded only in disposable stores.
Both editions recorded two refusals and five completions. The cognitive
ledgers stayed intact, and all seven Lite `pulse_next` decisions matched
REST. A16 remains partial across the wider gate inventory.
[Installed cognitive completion replay](inventory/r5-card-cognitive-readiness-restart.json).

### Keyboard selection on the Lineage canvas

The graph uses React Flow selection events to update the existing
details panel. Tab reaches named nodes, Enter selects the Bug in
Origin / derivation, and Space selects the Test in Dependencies. The
installed wheel verified both paths at 1440 and 430 pixels wide, including
Source paths, all seven `precedes` relationships, keyboard drill-down and
focus restoration. Navigation issued no domain writes and left the five
fixture tables unchanged.

Both focused keyboard regressions failed before the fix. All 31 focused
tests passed afterwards, and all 3,188 frontend tests passed across 309
files. The packaged diagram comparison retained all 27 modules.
The wheel served all 79 assets. Its live OpenAPI document and 1,405
packaged backend members matched the preceding wheel. An authenticated
session confirmed 19 MCP tools and checked the eight guides through both
MCP resource URIs and the tool fallback.

The historical browser run recorded four HTTP 503 responses during
Board graph activation and continued through the existing fallback.
The fresh run on the same wheel passed both viewport checks without
console errors and left the five fixture tables unchanged. The strict
audit reuses the qualified 3,188-case Lineage suite from the threshold
comparison. The cold activation recovery has its own paired replay.
A62 remains partial across the wider interface.
[Lineage node keyboard evidence](inventory/r5-lineage-node-keyboard-verification.json).

### Cold activation of the Lineage fixture

Both installed editions returned four `board_runtime_busy` responses
with `Retry-After: 1` when opening filesystem copies of the Lineage
Board. The graph and Topics reads were available during that sequence.
A Board created through REST reached ready on its first activation in
each edition, including after restart. After restarting, the copied
Board was ready on the first attempt in the tag and on the third in Lite.

In the Lite control, the copy still contained only the original Board.
The retry scheduled 15 seconds after the first activation began
returned ready at 20.2 seconds. Its graph and Topics remained readable,
and both copies of the relational fixture retained the same digest.
The initial four-attempt window can expire before the cold copy is ready.

The fresh replay recreated the canonical Board root in both editions
and exercised the installed writer lock directly. Each edition
preserved the root and all five relational tables. After the peer
Board opened, the tagged copy returned one additional typed 503 and
then reached ready. The isolated Lite probe scheduled at 15 seconds
returned ready at 22.725 seconds on the original copied Board.

The latest Lite wheel also passed the installed check from a fresh home
through restart and full backup restoration. Both Board graphs reopened
on all three starts. The saved Topic, authenticated MCP read and restored
upload matched the recorded results. The full backup manifest covered
1,789 files. A92 remains pending.
[Installed Board activation replay](inventory/r5-lineage-board-runtime-replay.json).

### Typed frontend REST consumers

The TypeScript compiler checked 418 tagged and 421 Lite frontend modules
outside the test folders. It linked calls and references to Dashboard API
declarations. Matching the HTTP method and path template against the
installed OpenAPI snapshots identified consumers for 260 tagged and
261 Lite operations. The index links 258 operations used by both
frontends to their call sites and delegated methods.

The two tagged Agent PATCH operations remain registered. Their six
tagged UI calls edited permission flags, presets or Board overrides.
The planned R04 removal of those editors accounts for the change in
consumers. Three classified Lite routes gained consumers for Board
progress, Spec progress and amendment coverage confirmation.

One Dashboard API method, `getPreset`, has no matching OpenAPI operation
or typed caller in either edition.

Outside the Dashboard API, the browser and authenticated clients have
35 transport call sites that reach 65 registered operations through
66 source call chains. Both editions have the same chains. Adding
these clients brings the frontend index to 323 tagged and 324 Lite
operations. Fourteen of the 15 modules match by Git blob. The
Guidelines client uses the authorized A1-13 import envelope type and
retains its transport calls.

The CI check regenerates both sets of bindings from the pinned sources.

The tagged renderer audit follows JSX, registered render slots and
type-resolved function calls from 51 UI entrypoints. Thirty-six
entrypoints connect 135 source consumers to 313 registered REST
operations. The call paths include the Knowledge Graph's Discovery
intent and selector requests and the permissions request delegated
through `fetchWithCache`. The 17 consumers without a path in this
graph account for the other 10 operations and include duplicate
module-level bindings for already connected operations. The standalone
portal adapter sets its Board-sharing slot to `null`. The other
unconnected operations concern Architecture Candidates, saved searches,
search history, local metrics export, purge and guided help telemetry.

All 65 focused Lite frontend tests passed across Discovery, permissions
refresh, Board sharing, Architecture Candidates, metrics settings and
guided help telemetry. These are component and hook tests. The source
dependency report complements the installed runtime captures.
[Tagged UI entrypoint REST dependencies](inventory/r5-tagged-ui-rest-entrypoints.json).
The regeneration now uses OpenAPI served by the current installed Lite wheel.
All 463 registered Lite operations and 324 operations with frontend consumers
match the previous inventory. The source locations were refreshed for
`ScopeProgressPanel`. The audit also matched eight recorded browser saves
to the inventoried Spec modal and scenario method editor calls, covering
both editions at desktop and mobile widths. A02 remains partial for the
other rendered views, domain relationships and gates.
[Frontend REST consumer bindings](inventory/r5-frontend-rest-consumer-bindings.json).

The audit also links sixteen archived browser requests to the classified
REST operations and their UI declarations. Each installed edition saved
two Architecture boundary edits, issued four Card moves for the refused
and corrected Task reports, and read the investigation receipt twice.
The Architecture and Card records include the exact browser request
filters. The receipt check verifies the requested receipt ID and the
unchanged modal source. The inherited revocation focus gap remains open
under A62.
[Architecture editor](inventory/r5-architecture-boundaries-browser-verification.json) ·
[Task reports](inventory/r5-card-impact-selection-browser-verification.json) ·
[Receipt dialog](inventory/r5-receipt-revocation-keyboard-verification.json).

The baseline CSVs now carry the same typed bindings in both directions.
`api_routes.csv` lists the confirmed frontend declaration IDs for 323 of
424 published operations. `ui_components.csv` lists the dependent REST
operations for the 152 declarations identified by the compiler. An
empty list records that the typed scan established no binding. The audit
checks both columns against the pinned source index and the tagged
OpenAPI operation IDs. Regeneration preserved the existing inventory
rows and fields and passed on Python 3.12 and 3.13. Both omitted-binding
controls were rejected.
[REST inventory](inventory/api_routes.csv) · [UI inventory](inventory/ui_components.csv).

The REST CSV also links all 425 application registrations to their pinned
handler declarations and success statuses. OpenAPI provides the statuses
for 424 published operations. The hidden delivery readiness requeue
declares 202 on its registration. The eight framework documentation routes
are listed separately outside OpenAPI. The audit lists source references
to services, use cases or the unit of work for 397 routes. Those references
include calls through identified local helpers. It also records literal
HTTP exception statuses for 221 registrations. Both Python versions rebuilt
the source index from Git and rejected an omitted success status or
service reference.
[REST inventory](inventory/api_routes.csv) · [Pinned handlers](inventory/baseline-rest-handler-bindings.json).

### Current Knowledge Graph source checks

Two Core tests now have passing results on the current test source. They
verify the Knowledge Graph health instructions for agents and preservation
of Cypher relevance ordering. The replay recorded both selected tests,
their Git source blob, the JUnit results and the process exit. This closes
the two outstanding current-source checks identified in the archive of
historical replays.
[Retained Pytest rechecks](inventory/r5-retained-pytest-rechecks.json).

### Independent Ideation and Refinement ambiguity controls

The installed release refused all four moves when scores of 4 exceeded
both Boards' initial limits of 3. Each Board then disabled a different
gate. On reopening the server, the disabled gate allowed its move while
the other gate still refused completion. Each Board then raised only
its active gate's limit to 4. After the second restart, both remaining
moves completed.

The same authenticated `pulse_next` requests reported the persisted
switches, limits and gate decisions. REST recorded six refusals and four
completions. The run used two disposable Boards. The broader A16
acceptance remains partial.
[Installed ambiguity gate evidence](inventory/r5-public-ambiguity-gate-verification.json).

### Task Validation from Global Default through completion

The installed release applied two different Global Default versions to two
disposable Boards. A later Board edit changed only minimum confidence.
Creating the second Board with an explicit minimum completeness retained
the other values from its template. The template history and both Boards'
original template snapshots remained readable after restart.

REST and authenticated MCP agreed on the resolved Task policies, including
the Spec's explicit zero thresholds and its `require_task_validation` override.
The Task using the Spec override completed, as did the Task on the Board
with validation disabled. The sibling Task still following the first
Board's required validation was blocked because it had no linked scenario.
The replay prepared the three parent Spec statuses in disposable SQLite
and used native REST for each Task move. A16 remains partial across the
wider gate inventory.
[Installed Task Validation evidence](inventory/r5-task-validation-thresholds-verification.json).

### REST dependencies by frontend declaration

The TypeScript replay linked each matched transport call or reference to
its enclosing UI declaration or module record. The index covers 152 tagged
declarations and 153 Lite declarations and ties the tagged entries to the
pinned UI inventory.

Three declarations have different operation sets. The removal of the Agent
permission and preset editors accounts for the modal's two PATCH calls and
its preset list call. The Card detail gained the amendment coverage
confirmation operation. The Lite progress panel calls the Board and Spec
scope-progress endpoints. The other declaration-level operation sets
matched. These bindings describe source usage. A02 remains partial across
the wider inventory.
[Frontend declaration and REST operation bindings](inventory/r5-frontend-rest-consumer-bindings.json).

### Pinned gate and Board Settings source references

The source audit resolved 175 declaration-level references and 36
module-level references for the 61 normalized gate contracts. It tied 43
gate candidates directly to those contracts and identified test declarations
where the references name a specific test.

All 58 typed Board Settings rows now point to their exact tagged Python
field. A fresh scan of both pinned trees reproduced 1,813 service mentions
and 2,781 test mentions for the 52 fields covered by the original lexical
lookup. The six nested Analytics and Flow Health fields were located through
their schema paths. Lexical mentions record source locations. Runtime gate
outcomes need their own evidence. A02 remains partial across the wider
inventory.
[Gate and Board Settings source references](inventory/r5-gate-source-references.json).

### Task Validation threshold labels

The shared Board Settings form now associates the three visible Task
Validation labels with their numeric inputs. All three focused regressions
failed before the fix. The Board Settings and Global Default suites passed
all 87 tests after it.

Chromium found Min Confidence, Min Completeness and Max Drift by their
accessible names in both panels on the installed wheel. The Board saved
Min Confidence after a keyboard edit. Global Default saved Max Drift in
a new template version. Native REST confirmed both values in the
disposable store. A62 remains partial across the wider interface.
[Installed Task Validation form evidence](inventory/r5-task-threshold-labels-verification.json).

The same wheel passed installation, restart, SQLite backup and full-home
restore. The restored server reopened both Board graphs, returned the
saved Topic, passed authenticated MCP reads, and recovered an upload
matching the 1,789-file manifest. The first installation run timed out
creating a disposable Board while the frontend suite was running. The
isolated replay passed the same steps within the original limits.

The frontend suite retained all 3,188 prior cases and added the three
threshold tests across the same 309 files. Two cases that exceeded five
seconds in the full run passed an exact isolated recheck with the same
limit. This brings the verified total to 3,191.
[Full frontend and installed recovery evidence](inventory/r5-task-threshold-labels-verification.json).

### Generated frontend file-authority review

The current wheel's embedded frontend matched all 80 files in the
reviewed Git tree. The installed server returned the expected bytes
for all 79 public frontend assets, including the entrypoint after
runtime configuration injection.

Thirty content-addressed filenames have replacements with the same
logical chunk name. The HTML entrypoint and distribution manifest
changed at their existing paths. These observations refresh all 32
generated file reviews. The Python declaration audit still reports no
unreviewed KEEP changes. A04 remains partial for its wider scope.
[Current generated frontend review](inventory/r5-current-generated-frontend-review.json).

The CI source comparison refreshed the Board Settings form blob and
reproduced the same 1,005 KEEP declarations and 12 module signatures.
The diagram comparison kept all 27 tagged module bodies after
resolving generated import paths. The installed asset probe matched
their current response hashes. The inventory now checks both reports
against the current source and packaged frontend tree.
[UI declaration source comparison](inventory/r5-ui-declaration-source-evidence.json)
and [installed diagram resources](inventory/r5-packaged-diagram-resources.json).

### Product file authority

The current frontend, Core and Lite source trees contain 2,277 tracked
files. Of these, 2,106 resolve to tagged destinations, 91 have explicit
addition rows, and 80 belong to the reviewed generated frontend tree.
The matrix now includes the 47 previously unlisted additions, including
the embedded Mermaid build inputs, native REST destinations, migration
fingerprints, and the eight operational MCP documents and their manifest.
The source check binds each addition to its current Git blob and the
commit that introduced its path. A02 and A04 remain partial across their
wider scopes.
[Product file authority inventory](inventory/r5-product-file-authority.json).

### Pinned paths missing after a modification

The CI file audit now requires a matching disappearance review when a
pinned path classified as `MODIFY` is missing. The review binds the
original blob and mode, the destination, the matrix authority and the
observed absence. Generated frontend replacements also bind the current
distribution tree.

A synthetic commit based on `6940c29a` omitted only `Dockerfile`, using
a temporary Git index. The previous check exited 0. The corrected check
exited 1 and identified `Dockerfile`. The actual branch passed the
comparison of 5,338 pinned files. Its 30 missing paths all have reviews
for regenerated frontend chunks within the 167 verified file reviews.
A04 and A92 still require the remaining behavioral evidence.
[CI file audit](scripts/verify_lite_file_delta.py).

### Exact gate test results on the current source

The direct test declarations cited by 29 of the 61 gate contracts resolve
to 41 Pytest selectors. The source replay at `6926e273` passed 69 Core
cases and one Community case, including the collected parameter variants.
The replay ran each suite with separate temporary database and graph
paths. The coverage index binds the exact selectors, their tested Git
blobs and the two terminal JUnit reports to the applicable gate rows.

The other 32 rows have module-level references or separately linked
evidence. This replay measures source tests. The broader behavioral
coverage in A02 and A03 and the Board policy verification in A16 remain
partial. [Gate test results](inventory/r5-gate-test-execution.json).

### Exact cases for the 14 Spec planning gates

The Spec planning rows now cite the six test declarations in the pinned
Core and Community trees. On Lite source `c0cd58c1`, the expanded replay
passed 180 cases across 47 selectors. Of these, 110 cases map to the 14
planning gates. Each shared parameterized test assigns its cases to the
gate the assertion exercises.

The fixtures check native readiness and promotion through REST and MCP,
rollback on rejected promotions, requirement links and Code Evidence
integrity. Separate Architecture cases exercise a missing resource, an
explicitly inapplicable resource and a disabled Board policy. Mockup
coverage has its own cases. The Community replay used the existing
wheel's version metadata to satisfy the composition check while loading
the branch source. Each suite used disposable stores.

The matrix now has exact test declarations for 43 of 61 gate contracts.
The remaining 18 SDLC rows still cite test modules. The release-wide
behavioral and Board policy criteria remain partial.
[Per-gate cases](inventory/r5-gate-test-execution.json).

### Exact cases for all SDLC transition gates

All 18 SDLC gate rows now cite test declarations from the pinned Core
tree. The cases exercise specific conditions such as cancellation
reason, a pending prerequisite on resume, access to the legacy return
path, rejected rework authority, validation, scenario evidence and the
edition change when content is unlocked. The tests use isolated stores.

The new Core replay passed 140 cases. The inventory also verifies the
69 passing Community cases from the previous replay. Their selectors,
product and test files, and dependency configuration are identical at
the cited commits. The inventory rejects reused results when those
inputs differ.

All 61 normalized gates now have direct passing evidence across 71
Pytest selectors and 209 cases. This qualifies the mapped assertions.
The broader A02, A03 and A16 requirements still include complete
behavioral coverage and persisted policy decisions. [Gate results](inventory/r5-gate-test-execution.json).

### Parallel overlap after pausing the active Task

The installed wheel evaluated a single high target overlap after four
restarts. With the peer in progress, `off` and `warn` allowed the
transition preview. `block_parallel` returned
`implementation_overlap_blocking` in both REST and MCP and preserved
the subject in Not Started.

The REST move paused the peer. After another restart, the same saved
`block_parallel` policy and overlap remained visible. The public MCP
transition moved the subject to In Progress, and REST confirmed both
stored states. Policy edits sent the full Code Traceability object
used by Board Settings. The replay used a disposable store and a
control Board that kept its settings. The archived rerun includes five
completed server processes and four matching policy decisions. A16
remains partial.
[Installed overlap evidence](inventory/r5-card-overlap-policy-restart.json).

### Archived Board gate replays

The strict A16 verifier passed for the current evidence. It reconciled 63
gate contracts and 58 persisted Board Settings paths. The installed
replays also verified Task Validation switches and defaults, independent
ambiguity controls, and scenario evidence and linking policies after
restart. Both editions also replayed five Bug Learning policy decisions,
including three after restart. The two installed Design System replays
reproduced nine matching decisions per edition, including six after
restart, while retaining the pinned revision and advisory audit.
A16 remains partial pending behavioral coverage across the full gate
inventory.

### Investigation receipt revocation focus

Installed Community `v0.4.3` and Lite both kept Tab within the receipt
dialog and returned focus to View resolution receipt on Escape. The
receipt remained visible at 1,440 × 900 and 390 × 844, with two successful
reads in each edition. The copies retained the original receipt row and
zero revocations after keyboard navigation.

Both packages transferred focus to the document body on opening the
revocation form and again on cancelling it. The receipt dialog file
matches the tagged Git blob and remains KEEP. A62 records this inherited
issue as `UNDECIDED_BLOCKING`. The proposed scope is focus on the reason
field when opening the form and focus on Revoke receipt after cancellation.
[Paired results](inventory/r5-receipt-revocation-keyboard-verification.json).

### Unified runtime lock and release smoke status

Offline locked exports retained all seven Core runtime packages and all
145 Community runtime packages at the same versions, platform markers
and distribution hashes. The Lite export adds MiniRacer for architectural
Mermaid. JSON Schema was already present in the tagged runtime export
and now has an explicit manifest declaration.

The release smoke's summary pipeline used the runner's implicit shell.
A local replay of the exact step returned 0 when the simulated smoke
returned 23. With explicit Bash the pipeline still wrote the summary,
returned 23 on failure and returned 0 on success. The publishing step
follows this required check. The replay used local shell processes.
[GitHub Actions shell behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstepsshell).

The per-file audit binds both pinned manifests, both locks and the
release workflow to their reviewed Git blobs. A04 still needs the
wider semantic delta review.
[Release configuration evidence](inventory/r5-release-config-verification.json).

### Compose data isolation and installed wheel restart

Compose 5.1.4 resolved the local and PyPI configurations from the pinned
Community tag and the Lite branch using the same project name. Both Lite
profiles mount `r5-isolation_pulse-lite-data` at `/data`, distinct from the
Community volume `r5-isolation_okto-pulse-data`. They publish ports 8100
and 8101 on host loopback. The Lite PyPI profile uses `0.4.3` for both the
image tag and package build argument. Setting `PULSE_LITE_VERSION` to
`0.4.3.post1` updated both values together.

The qualified wheel started twice on the host with `DATA_DIR` and
`KG_BASE_DIR` pointing to the same disposable directory. The fresh replay
reached API health in 78.83 and 25.65 seconds. The SPA returned HTTP 200,
the terms flag required acceptance, and both stops exited cleanly. The
ownership marker and 172-table schema matched across restarts, and SQLite
reported `quick_check=ok` twice. The archived boot logs redact temporary
test credentials. An instrumented `build.sh` run proceeded to
the wheel only after frontend verification passed. A simulated frontend
verification failure exited with status 27 before the wheel step.

The Compose CLI resolved all five profiles without the daemon. After
mapping the isolated build contexts back to the recorded paths, the five
configurations and both build traces reproduced the historical checksums.
The installed wheel replay used host loopback and stub embeddings. The
earlier live-container checks remain recorded separately.
Five exact Git file reviews and the replay artifacts are linked under A04.
See [Compose isolation replay](inventory/r5-compose-isolation-verification.json)
and [live container verification](inventory/r5-docker-runtime-verification.json).

### Pinned SPA routes and SDLC entry points

The TypeScript source audit followed the root render and named imports to
the component exports for `/`, `/analytics`, `/kg-health` and
`/cognitive-action-center`. It matched the three overlays' visibility
conditions and `popstate` handlers, the initial Stories tab, and the labels,
order and rendered panels of all five SDLC tabs against Community v0.4.3.
The inventory now includes the actual entry points on 18 module and
export rows with stable identities. A rebuild from the tagged frontend
reproduced all 3,762 UI declaration identities.

The CI declaration audit checks these bindings. It rejected synthetic
commits that renamed the Analytics route, hid KG Health behind a false
condition or changed the Stories label.
This adds source-level evidence for A02. Browser coverage of contextual
links and keyboard navigation remains open.
[Navigation inventory](inventory/r5-ui-navigation-inventory.json).

### Installed browser navigation and Action Center close

Chrome rendered the four direct URLs from both installed editions at
1440 × 900 and 390 × 844. Enter activated all five SDLC panels, with Stories
selected initially. Tab reached Analytics and KG Health in the Header menu.
Browser Back and Forward restored the matching overlay, including the
transition from KG Health into the Cognitive Action Center. Eight direct
HTTP checks returned the SPA document. Both disposable SQLite stores
passed integrity checks with the same board identities and domain counts
after shutdown. The browser recorded no API 5xx responses.

The tagged Header menu trigger has no accessible name. The initial
name-based lookup timed out on the tag, and its rerun used the visible
menu icon to locate the trigger before exercising the same keys.

Closing the Action Center through its own close control after opening it
from KG Health changed the URL to `/` while KG Health remained visible.
Both editions behaved this way at both viewport sizes. The route entry,
closing and `popstate` handler source blocks are identical. The finding
remains `UNDECIDED_BLOCKING` for a change to the inherited route behavior.
This replay adds evidence for A02, A03 and A62.
[Installed navigation evidence](inventory/r5-installed-navigation-verification.json).

### Task Validation switch and completion after restart

The installed wheel reopened the same disposable Board after its Task
Validation requirement was switched off and again after it was restored.
The REST Card response returned the saved requirement as its effective
validation policy.
When enabled, native REST and `pulse_next` reported the same completion
gate, with missing scenarios blocking and validation progress `unknown`.
REST and public MCP each returned `scope_progress_incomplete` and preserved
the Task. An independent control Board kept the requirement enabled.

With the requirement disabled, the gate was skipped and the missing
scenario blocker was absent. The previously refused Task completed via
`pulse_transition`, and a second Task completed through native REST.
Reenabling the requirement blocked an unfinished Task after restart and
preserved both completed Tasks. The setup used an isolated store and
prepared the parent Spec lifecycle before the transition tests. This adds
evidence for A16, A17, A82 and A83.
[Task Validation switch evidence](inventory/r5-task-validation-switch-restart.json).

### Analytics source and transport review

The audit compared 45 inherited Analytics files with the pinned tags.
Twenty-six were byte-identical and fourteen had only the recorded
namespace relocation. The five other changes now have exact Git reviews.
The frontend changes wrap and label the existing date controls, and
load recorded scope progress from Delivery Intelligence on demand.

All 31 tagged bindings in the Analytics router remain. Its added
Board metrics route returned all 11 native projections on the installed
wheel. Requests without a valid agent key returned 401. Unassigned and
missing Boards returned the same 404. Inclusive calendar dates and
exclusive UTC timestamps produced the expected Task counts. The existing
operator and agent coverage routes agreed on the seeded obligation states.
The ordinary requirement and the unavailable Decision retained their
tagged fields. The earlier verified Decision replay still matches the
current serializer and router source bytes.

All 114 Analytics and scope-progress frontend tests passed. The CI file
audit now rejects an Analytics source delta without an exact file review.
This adds A04 evidence for the scoped Analytics changes.
[Analytics source and transport evidence](inventory/r5-analytics-file-review.json).

### Installed SQLite copy upgrades from format 405

The public `storage upgrade-copy` command ran the six supported Lite
migrations from format 405 through 411. The Community 0.4.3 wheels ran
the three inherited steps through 408. Both editions used disposable
copies of a populated fixture built from the pinned format 405 schema.
Each output passed SQLite integrity and foreign key checks. The Board,
completed Spec, Task and settings rows matched the fixture, including
the Spec version, Unicode text and a Task detail containing a NUL byte.

The paired schemas and schema deltas matched through format 408. The
receipt hashes for `global_discovery_source_revision` varied from format
406 onward because the 405 conversion generated a nonce and timestamp
in each run. All other retained table fingerprints matched. The three
Lite steps added 15 schema objects and preserved all 1,043 format 408
definitions. The CLI dispatch and exact files are linked to the recorded
versions, schema objects and receipts.

Both editions refused an occupied output, the source as output and an
already-current input format. The input copies and the occupied file
kept their checksums. This adds migration evidence to A02, A04, A40, A66
and A92. [Installed migration chain](inventory/r5-installed-storage-migration-chain.json).

### Tagged frontend inventory regeneration in CI

The inventory replay extracted the Community 0.4.3 frontend from its
pinned Git tree and verified the source bytes before parsing with the
locked TypeScript toolchain. It reproduced 772 modules, 3,762 UI rows,
2,614 test declarations and 302 REST call sites. It also matched both
API reference maps, including the transitive references for 725 modules.

The comparison rejected a missing Analytics declaration, a changed REST
call and an omitted API-reference module. The repository workflow now
runs this check after building with the locked dependencies, before the
existing source, resource and frontend tests. The check produced identical
reports under Python 3.12 and 3.13. A local shell replay confirmed that an
inventory error stops the step before the later tests. This adds inventory
evidence for A02 and A68.
[Tagged frontend replay evidence](inventory/r5-tagged-frontend-inventory-replay.json).

### Architecture classification at first Spec start

The Gate Matrix now lists the Core 0.4.3 classification requirement for
starting a validated Spec. The pinned Core test passed against the
installed Lite wheel and verified the gate code, affected IDs, remediation
and unchanged Spec state. Two REST cases covered three and 31 pending
classifications, including blockers beyond the first page. REST refused
the transition with a pending classification or a negative assessment,
then accepted the same Spec after classification and a fresh passing
assessment. Existing Cards kept their stored state.

The replay passed 141 Core and 71 REST test variants across 73 selectors
linked to 62 gate contracts. The Core fixture used the installed Community
package to compose the full schema in a disposable store. The tests used
the existing wheel and disposable stores. This adds evidence for A02, A03,
A04, A68 and A81.
[First-start verification](inventory/r5-architecture-first-start-gate-verification.json).

### Scenario evidence and Test Card limits after restart

The installed tagged and Lite packages returned identical results for eight
REST decisions on two disposable Boards. After restart, the edited Board
kept its limit of one scenario, refused a second link without changing the
Spec or Card, and preserved existing links. The control Board kept its
limit of three and accepted the same two-scenario link pattern. After
restoring the limit and restarting again, the edited Board also accepted
the link and returned it from both records.

The saved evidence bypass allowed a plain scenario status write and
recorded one audit event with zero verification acceptances. A scenario
with a declared verification method still required authenticated evidence.
Restoring the setting blocked a fresh evidence-free write after restart
and preserved the earlier status. REST created all fixtures, and the final
SQLite audit used read-only access. This adds evidence for A03, A16, A68,
A82, A83 and A92.
[Paired scenario policy evidence](inventory/r5-scenario-board-policies-restart.json).

### Preservation audit for the current installed wheel

The wheel built from `c8bc8195` served all 79 frontend files listed in its
manifest. The rendered entry point included the expected runtime config
script. All 3,191 frontend cases were accounted for, including the two
passing reruns of the timed-out cases.

The served REST schema retained all 424 tagged operations. The complete
wire diff matched the prior review of 34 changes and 39 additions. The
installed router registered 464 operations. The audit resolved all 290
pinned MCP tool mappings. All 19 public tool schemas matched their
committed contracts. The eight resources returned the packaged content
through both authenticated paths, with an unassigned Board refused.

The same wheel passed the disposable SQLite copy migration with every
one of the 1,043 tagged format 408 objects preserved and 15 objects added.
Its full backup and restore checked the manifest for 1,789 files. The
live and registry captures reproduced their recorded checksums. In
separate negative tests, the verifier rejected a removed REST operation
and a changed advertised MCP schema. A92 remains pending for the wider
behavioral preservation review. The four inherited REST failures remain
recorded separately for A03 and A04.
[Current installed preservation audit](inventory/r5-current-installed-preservation-audit.json).

### Recheck of tests with older passing source observations

The retained index identified 52 pinned declarations whose passing runs
used earlier versions of the test files. Replaying the current Git archive
passed 52 KG Health cases, 12 Code Traceability REST cases and one Spec
Q&A case. The original Q&A selector no longer collects. Its passing result
uses the replacement already authorized by M03 and R02. It exercises a
saved Board flag and verifies both actor attributions on the answer.

The other 51 declarations now have matching current-source results. The
audit preserved superseded observations and checked each new selector and
collected variant against its JUnit result. The replay used an isolated
checkout and disposable test stores. This resolves the older-source
observation gap and adds evidence for A03, A68 and A92.
[Current test source recheck](inventory/r5-current-test-blob-recheck.json).

### Physical SQLite objects in the change matrix

Each physical object now has a stable matrix ID, its owning table and a
digest of its SQL definition. The 168 tables, 300 indexes and 575 triggers
from tagged format 408 are `KEEP`. The 15 additions are `MODIFY` rows
with authority from their reviewed copy upgrade to formats 409–411.

The audit read eight disposable database artifacts without opening a
writer. Every tagged definition matched in the Community copy, the Lite
migration chain, the initialized store, the manifest-verified backup and
the restored store. All eight passed SQLite integrity and foreign key
checks. The audit compared the SQL for each addition at its first format
and in every later capture. This adds physical storage evidence for A02,
A03, A04 and A92.
[SQLite object inventory](inventory/sqlite_schema_objects.csv) ·
[Read-only replay](inventory/r5-sqlite-schema-object-inventory.json).

### Physical Grafx objects in the change matrix

The Grafx inventory classifies 123 tagged objects as `KEEP`. The Board
catalog has 12 node tables, 85 relationship tables and 11 embedding
spaces. Global Discovery has four node tables, seven relationship tables
and four embedding spaces. Each row includes its full catalog definition,
including column types and the directed endpoints of relationship tables.
The four `precedes` combinations between Entity and Bug are listed
individually.

Eleven catalogs matched the locked physical definitions and logical
recovery schema fingerprints across the tagged, initialized, served and
restored homes. Two Global Discovery copies needed a checkpoint before
read-only inspection. Both checkpoints used temporary copies. This adds
graph storage evidence for A02, A03, A04, A87 and A92.
[Grafx object inventory](inventory/grafx_schema_objects.csv) ·
[Installed catalog replay](inventory/r5-grafx-schema-object-inventory.json).

### Spec completion test coverage and unfinished Tasks

The SDLC matrix now records the Board's `skip_test_coverage_global` and
the Spec's `skip_test_coverage` on the In Progress to Done gate. The
matrix binds both typed `spec_completion` errors to the original Core
method. Its syntax matches the current method after package relocation.

Both installed editions returned the same six decisions. A saved Spec
override and a saved Board bypass each allowed closeout with the test
scenario coverage missing. An unfinished required Task still returned
`cards_incomplete` in the Board with the bypass. The control Board kept
returning `coverage_incomplete`. Restoring the Board setting reactivated
that refusal after the next restart and preserved the previously completed
Spec. Each refusal preserved the Spec and its status history.

The replay used disposable fixtures and the native subject seal. A new
run of the pinned packages repeated all six decisions in each edition.
The REST captures and clean shutdowns from all three starts are archived.
This adds evidence for A02, A16 and A92.
[Installed Spec coverage replay](inventory/r5-spec-completion-coverage-restart.json).

### Current source for prior Python declaration reviews

The source audit reconciles all 69 declarations from the boundary,
lifecycle and resource authority reviews with the current Git tree.
Sixty-four keep their reviewed syntax. Four later deltas match the
reviewed Refinement admission in Review, and one matches the reviewed
current-read check when recovering a Spec Validation receipt. The source
and matrix authority are now checked for every declaration in this set.

On the installed wheel, 21 Core and 19 Community regression cases passed.
The cases covered validation lifecycle and semantic policy, REST receipt
recovery, and read access on the Lite retry. The replay used disposable
test stores and test files extracted from Git. This adds evidence for A04
and A92.
[Current declaration review](inventory/r5-current-declaration-review-reconciliation.json).

### Keyboard focus during scope progress pagination

The progress panel now focuses its heading when the user moves to the
next or first page. The heading stays available while the page loads.
In the browser, Enter moved through 25, 1 and 25 Specs on the installed
wheel. After each transition, Tab reached Refresh progress.

The fresh Vitest and Playwright runs reproduced these observations. All
333 Code Traceability tests passed. The installed wheel served all
79 frontend assets from its manifest and retained 1,409 identical
non-frontend members from the previous wheel, including package metadata.
The browser used a disposable Board with 26 Specs.
[Pagination replay](inventory/r5-scope-progress-pagination-keyboard.json).

### Requirement Lint after a new Spec edition

The tagged installation and the current Lite wheel matched ten gate
decisions after two restarts in each edition. The native predicate still
requires a receipt for the current Spec edition when the Board requires
Spec Validation. Both accepted a submission containing one advisory
finding and retained the result after restart. After reopening the Spec,
the previous receipt remained readable in history and the new edition was blocked.
Submitting the old fence returned HTTP 409. Submitting against the new
edition recorded a separate receipt and passed the gate.

The Board's Off setting persisted across the second restart. Restoring
the setting made the new edition require its own receipt again. The
control Board stayed Off. The tag admitted submissions in Approved.
Lite admitted them in Review and named the Board policy when the gate
was Off. All fixture writes used REST in disposable stores.
[Requirement Lint replay](inventory/r5-requirement-lint-edition-restart.json).

### REST admission for Requirement Lint

The matrix records the M04 admission change on the two preflight routes
and the two submission routes. The installed tag refused both operations
in Review, and Lite admitted them in Review. Both editions still refused
Draft. The Lite preflight also remained available in Approved.

The native and alias preflights returned identical bodies within each
edition. Submitting through the native route and retrying the same request
through the alias returned the same receipt. The two GET schemas matched
the tag. The existing POST schema delta covers the optional evaluated-rule
count under M02/K17. The lifecycle change is recorded separately.
[Installed REST admission replay](inventory/r5-requirement-lint-rest-admission.json).

### Spec validation cycle in Review

Four paired reads of Specs in Review returned Not Started with no
actions in the tag and Pending with the native lint and Checklist
actions in Lite. In the six other cases, the two editions returned
the same cycle state and actions from their eligible stages. Once a
current lint receipt was recorded, the lint action left the list.
Each read preserved the stored Spec.

The retained REST route records the M04 change to eligible stages.
Its request and response schemas match the tag.
[Spec validation cycle evidence](inventory/r5-spec-validation-cycle-review-projection.json).

### Navigation extractor evidence

The TypeScript replay matched the tagged SPA route and SDLC tab
bindings. It checked 1,005 declarations and 12 whole-module signatures
across 88 changed frontend files. The result is linked to the
navigation extractor in the preservation inventory.
[Navigation extractor replay](inventory/r5-ui-navigation-extractor-replay.json).

### Source bindings for gate candidates

All 1,166 gate candidates resolve to functions in the tagged source.
The inventory records the matched name terms, enclosing classes and
direct declaration bindings. It links 44 candidates to normalized
gate contracts, 30 to REST handlers and 13 to MCP tools. MCP bindings
account for decorated functions whose catalog source starts at the decorator.

The 1,079 candidates without a direct binding remain available for
semantic review under A02. This census records source declarations.
The existing gate tests provide runtime evidence.
[Gate candidate bindings](inventory/r5-gate-candidate-bindings.json).

### Code Evidence receipt content and Requirement Lint enforcement

The gate matrix now records the native receipt-content admission check
for Code Evidence writes, replays and supersession. The Board's
`metadata_only` policy rejects submitted excerpts. Under `safe_excerpt`,
the receipt must carry the safe-excerpt capability when the submission
includes an excerpt. The pinned test checks that refusals preserve stored
evidence, and the Board policy replay checks that the saved mode survives
a restart.

The Core gate suite passed all 142 cases against the installed wheel.
The inventory also binds the existing Requirement Lint contract to its
native enforcement method and the planning service that delegates to it.
[Operational gate source evidence](inventory/r5-operational-gate-verification.json)
and [exact gate test evidence](inventory/r5-gate-test-execution.json).

### Board settings used by Requirement Lint

The matrix lists `require_spec_validation` as the Board policy for the
Requirement Lint gate. `lint_languages` remains a typed Board preference.
On both installed editions, the language selection survived restart
and both preflight routes returned the same result throughout. Toggling
Spec Validation changed the gate from Blocked to Off and back to Blocked.
The preference and the Spec kept their stored values during those changes.

Of the 45 typed Board fields linked to gate contracts, two lack literal
mentions in the service source outside the settings schema. The tagged
and current ambiguity resolver construct the Refinement gate switch and
limit keys from the subject type. The installed ambiguity replay verifies
both controls independently.
The fresh Board controls replay verified 31 HTTP responses in each edition
and archived the exact outcomes and both process shutdowns.
[Board controls replay](inventory/r5-requirement-lint-board-controls.json).

### Receipt policies on cited Refinement evidence

Three disposable Boards each accepted an investigation receipt and
cited its Code Evidence in a Refinement. After two restarts, each
Board still enforced its saved restriction. REST and public MCP
agreed on the refusal for an expired receipt, insufficient trust, or
a worktree receipt under a committed-snapshot requirement.

The refused moves preserved all three Refinements in Review at their
original versions. Restoring each Board policy allowed the same
evidence to pass, and REST persisted all three completions. The
control Board retained its settings. The receipt predicates match
the pinned Core after namespace relocation.
The fresh installation reproduced all three refusals and successful
completions. The evidence includes both restarts and clean shutdowns.
[Refinement receipt policy replay](inventory/r5-refinement-receipt-policy-restart.json).

### Receipt content and enforcement mode in Refinement

Two Refinements cited receipts admitted under `metadata_only`.
Switching their Boards to `safe_excerpt` in `blocking` mode caused
REST and public MCP to refuse completion because the receipts lacked
that capability. After two restarts, restoring `metadata_only`
allowed the native REST move. The other Board kept `safe_excerpt`
and used its saved `advisory` mode to complete through MCP.
Both completed with the original evidence citations. The API returned
HTTP 422 for an authored `off` mode and preserved the saved policy.

This evidence and the earlier attestation and receipt-policy replays
cover the six Board settings listed for the Refinement evidence gate.
The fresh installation reproduced the REST and MCP completion paths.
[Refinement receipt mode replay](inventory/r5-refinement-receipt-mode-restart.json).

### Spec Code Evidence disposition after restart

Three disposable Specs inherited one pending Evidence item each and
initially could not move from Draft to Review. The installed replay edited
two Boards and reopened the same store. Blocking still refused both REST
and MCP writes on the first Board. Advisory let the second Spec move to
Review through MCP and retained the pending item as a nonblocking
diagnostic. The third Board's saved coverage bypass allowed the REST move.

The independent planning coverage check stayed blocking under Advisory
and switched off with the coverage bypass. All three projections retained
their original pending item with zero disposition coverage. The pinned
Core and Lite use the same disposition and blocker predicates.
The fresh installation reproduced all three decisions across two
restarts. All 48 selected source tests passed.
[Installed Spec disposition replay](inventory/r5-spec-disposition-policy-restart.json).

### Resource Gate source review

The three pinned Resource Gate modules match the Lite source after package
relocation. The review assigns a role to each of their 105 candidate
declarations, including 94 without a direct contract or route reference.
The roles cover Board policy, completion and coverage checks, architecture
enforcement, lineage, persisted not-applicable markers, read projections,
and REST integration.

All 43 Core and 21 Community tests passed on the R5 source. The suites
cover completion refusals, inherited resource state, auto-propagation,
metadata-only reads and public Spec planning. A02 remains partial across
the wider candidate inventory.
[Resource Gate declarations and test results](inventory/r5-resource-gate-candidate-review.json).

### Delivery Readiness source review

The review assigns roles to 98 pinned declarations in the Delivery
Readiness models, ports, services, cursor, relational reader and store.
Five modules match directly after package relocation. In the other two,
the six changed declarations and supporting imports implement the
approved REST action rendering and local operator authorization changes.
The remaining source in both modules matches the tags.

All 97 Core and 157 Community regression tests passed. The suites cover
response budgets and paging, authorization, cursor binding, generation
integrity, worker processing, cleanup, and retry actions. A02 remains
partial across the wider inventory.
[Delivery Readiness declarations and test results](inventory/r5-delivery-readiness-candidate-review.json).

### Gate caller and interface inventory

The pinned source adds evidence for 185 candidates outside the existing
direct bindings and module reviews. Ninety-four have a recorded call path
from a normalized gate, a registered REST handler or a tagged MCP tool.
Each step records its declaration and calling line. The other 91 are
80 protocol method declarations and 11 Pydantic validators identified
from their class bases and decorators.

The call paths cover statically named calls and resolvable imports in the
two tagged trees. They provide source evidence for A02. Seven hundred
candidates still lack a direct binding or a source role in these reviews.
[Gate caller and interface evidence](inventory/r5-gate-candidate-call-paths.json).

### Conformance tooling and adapter declarations

The source review classifies 147 additional declarations in 45 modules.
It links 33 methods to the corresponding tagged port declarations.
After package relocation, 122 declarations match the tags and 23
differences link to existing matrix authority and prior evidence.

The two consolidated Graph Runtime Surface Gate helpers map to
`_core_root` and `_scan_targets` under M01/R07. Both replacements are
called by the gate, and the scanner still emits the original path labels.
All 148 focused tests passed, including the two graph scan cases. This
leaves 553 candidates outside the direct bindings and source reviews.
[Conformance and adapter evidence](inventory/r5-governance-gate-candidate-review.json).

### Spec validation declaration review

This review classifies 108 declarations across 22 Spec validation,
Checklist and quality assessment modules. After package relocation,
103 declarations match the tags. The five changed declarations match
their matrix authority. The shared Spec check body keeps the original
predicates and arguments, with a static method replacing the receiver.

The two modules with changed declarations have the same Git blobs as the
installed replay of the Review projection. All 212 Core and 206
Community tests passed, covering edition fences, persisted results,
promotion, and visibility. Five
permission cases agreed in the checkout and the installed wheel,
including callable permissions and denial for an invalid checker.
The source review leaves 445 candidates outside the recorded bindings
and reviews.
[Spec validation declaration evidence](inventory/r5-validation-gate-candidate-review.json).

### Code Evidence and cognitive gate declaration review

The review classifies 78 declarations across 13 modules, including
investigation receipts, Code Evidence lifecycle gates, and cognitive
closeout. Seventy-seven declarations match the tags after relocation.
The M02/M11/K15 change wraps diagnostic provider errors. The original
reads and readiness calculation match the tag after removing that wrapper.

Each of the three simulated provider failures produced the typed
`readiness_source_unavailable` error in the checkout and installed wheel.
The normal diagnostic read succeeded, and the completion read depended
only on the cognitive ledger. The completion method matches the tagged
method and the earlier installed closeout replay. All 126 Core and 111
Community tests passed. This leaves 367 candidates outside the recorded
bindings and source reviews.
[Code Evidence and cognitive declarations](inventory/r5-evidence-cognitive-gate-candidate-review.json).

### Readiness projection declaration review

The review classifies 63 declarations across 13 modules for Spec and
policy-resource readiness, projection publication, and storage upgrades.
Sixty-two declarations match the tagged source after package relocation.
The M05/M08 completion preview calls the Lite scope check after the native
prerequisites, with the rest of the tagged method preserved.

Five injected preview cases agreed in the checkout and installed wheel.
The cases cover a native blocker, an absent scope store, an allowed Spec,
and blockers for a Spec and Card. All 112 focused tests passed. The 46
prior worker cases apply to identical product source, tests, and
dependency inputs. This leaves 304 candidates outside the recorded
bindings and source reviews.

All 27 native readiness scenarios passed across the first run and the
targeted reruns. The first run passed 21 scenarios. Five reruns passed
with the locked pytest and pytest-asyncio versions applied to the parent
and child processes. The predecessor scenario passed with the verified
Community and Core 0.4.2 wheel pair.
[Readiness projection declaration evidence](inventory/r5-projection-gate-candidate-review.json).

### Knowledge Graph recovery declaration review

All 74 reviewed KEEP declarations match the tags after package
relocation. Twenty of their 22 modules match at file level after
relocation and distribution naming. The other two modules retain their
previously reviewed Board binding and graph-pool admission deltas.

All 22 current modules match the source of the installed worker recovery
replay. The 129 Core and 122 Community tests passed, covering queue
admission, transaction recovery, rebuild processing, and Grafx storage.
This leaves 230 candidates outside the recorded bindings and reviews.
[KG recovery declaration and regression evidence](inventory/r5-kg-recovery-gate-candidate-review.json).

### Complete source review of tagged gate candidates

The final batch covers 230 declarations across 96 modules. After package
relocation, 226 match the tags. The other four match the reviewed matrix
authority for architectural diagrams, resource propagation, decision
reviewer separation, and credential handling. All 40 Core and 18
Community tests for those changes passed.

The inventory now accounts for all 1,166 tagged candidates. There are
89 direct bindings, 847 earlier source reviews outside those bindings,
and 230 declarations in this batch. A02 remains partial across the wider
UI and domain inventory.
[Complete gate candidate source review](inventory/r5-gate-candidate-final-review.json).

### Baseline desktop and mobile capture bindings

The UI inventory now links 98 tagged declarations to 311 baseline PNGs.
This review linked 109 more archived images across 41 declarations. It
covers the five stage panels, Help and About, Card collaboration, Board
configuration, Guidelines, Flow Health thresholds and Knowledge previews.
The tagged inventory regenerated on Python 3.12 and 3.13. A changed
screenshot checksum pointer was rejected. A02 remains partial for the
remaining rendered views and domain semantics.
[Tagged capture catalog](inventory/ui-baseline-captures.json) and
[frontend replay](inventory/r5-tagged-frontend-inventory-replay.json).

The subsequent A02 review linked 19 more tagged captures to eleven UI
declarations. The catalog now covers 130 declarations and 383 distinct
tagged images. The new bindings include the architecture element details,
empty and filtered graph states, pagination, the list shown without
WebGL, nested Spec details, lineage and mockup previews. Rechecking the
four lineage pairs reproduced the archived pixel counts. The three
mockup ancestry pairs have raw pixel counts in the linked report. The
mobile lineage captures retain the documented header clipping.
[Lineage and mockup capture recheck](inventory/r5-retained-lineage-mockup-capture-bindings.json) ·
[Tagged capture catalog](inventory/ui-baseline-captures.json).

### Tagged domain inventory classifications

The independent source scan rebuilt all 4,327 domain rows from the two
tagged Git trees. The baseline fields and stable IDs matched. The domain
CSV now carries the final matrix dispositions of 4,273 KEEP, 53 MODIFY,
and one REMOVE. The raw source census still records the initial KEEP
classification for each entry.

Each KEEP declaration is covered by a qualified whole file or an AST
comparison. Replaying the declaration audit checked 1,853 domain and gate
declarations in files with source changes. An injected KEEP label on the
removed custom Guideline metric request was rejected. The focused
regression run passed 325 Core and 71 Community cases across transition,
dependency, review, scenario, readiness and knowledge workflows.
[Domain inventory](inventory/domain.csv) and
[source audit](inventory/r5-current-inventory-consistency.json).

### KG Health and Cognitive Action Center route captures

Playwright ran KG Health, its Diagnostics anchor, and Cognitive Action
Center at 1440 × 900 and 390 × 844 in both installed editions. Selecting
the empty My Board fixture produced matching headings in all 12 runs.
Four screenshot pairs were identical. The desktop Diagnostics captures
differ in the graph schema, scheduler readout and health signal count.
Only the signal count differs in mobile Diagnostics. Board identities
and recorded domain counts matched before and after the replay. Both
disposable databases passed SQLite integrity checks.
[Installed route captures and measurements](inventory/r5-kg-route-comparison.json).

### Retained dialogs and Analytics full views

Playwright captured 14 desktop and mobile pairs for Onboarding, Create
Board, and the five native Analytics full views. Ten pairs matched
pixel for pixel. The five Analytics routes rendered in both installations
with HTTP 200 and without visible alerts. The report records the approved
mobile Flow Health date layout and differences in timestamps, graph
diagnostics and the blurred Board list behind mobile Onboarding.

The archived graph Help capture is linked, and the existing Sigma node
detail binding points to the sidebar renderer. The catalog now links
332 tagged images to 114 declarations. A02 remains partial for the
remaining modal and editor evidence.
[Paired measurements and browser evidence](inventory/r5-retained-dialog-analytics-captures.json).

### Code Evidence receipt policy restored after restart

Three installed processes per edition exercised the same Board policy.
The tagged edition used native MCP for authoring and REST for readback.
Lite used its native REST operations. After persisting `metadata_only`,
both rejected an excerpt replay, a fresh excerpt, and a supersession
containing an excerpt. Both accepted a metadata-only submission on the
original receipt and kept the earlier excerpt readable. The control Board
continued accepting excerpts.

After restoring `safe_excerpt` and restarting, both replayed the original
request and accepted the fresh excerpt. Supersession still required a
new receipt for the same source. It then recorded the predecessor link
and preserved its excerpt and the metadata-only record. The focused
source regression passed again. The repeat reproduced both original
observation files byte for byte across six server processes. The archived
server logs redact generated fixture credentials. A16 remains partial
across the wider gate set.
[Paired restart and history evidence](inventory/r5-receipt-content-paired-restart.json).

### Architecture boundary editing and warning acknowledgement

The tagged Community and current Lite wheels both preserved punctuation
and row order when editing architecture boundaries at 1,440 and 390
pixels. All four cases showed inline validation for a blank row and kept
the focused input inside the viewport. The editor and its two passing
source tests match the tagged Git blobs.

Each case blocked a browser save until the operator acknowledged the
coverage warning. The acknowledged save created one revision and
survived restart. An unacknowledged REST update after restart returned
HTTP 409 and preserved that revision. Read-only checks of the four
disposable fixtures found separate acknowledgements for creation and
browser save. The current finding remained active.

Both tagged images are linked to the inventoried editor. The cropped
editor is 266 pixels wide in both tagged captures and 666 and 256 pixels
wide in the Lite desktop and mobile captures. The surrounding workspace
uses different responsive column widths in the embedded Spec view.
The comparisons cover this editor, its save flow, and the warning rule.
[Installed editor and restart evidence](inventory/r5-architecture-boundaries-browser-verification.json).

### Impact evidence and a selected delivery receipt

Both installed editions reproduced the same four browser cases for
existing unlinked Tasks. With impact required, the execution report was
refused with HTTP 409 and the draft stayed open. Adding one declared file
allowed the move to Validation with one stored report. The native create
command still required a Spec, so the unlinked cases were prepared on
stopped disposable copies. The paired editor PNGs matched at both widths.

The linked Task opened the human Delivery report from its normal status
action in both editions. Native REST refused a separate submission with an
old delivery revision and left the Task unchanged. With the current
revision, it sealed exactly one of two recorded entries and kept both
entries available in the ledger. Each edition read all three reports back
after restart. All 13 focused component tests passed.
[Browser, native selection and restart evidence](inventory/r5-card-impact-selection-browser-verification.json).

### Spec dependency authoring and removal

The installed Community and Lite editors saved a prerequisite at desktop
and mobile widths. Each edit advanced the source Spec from version 1 to
2. A server restart preserved the dependency ID in both directions.
Removal required a reason, advanced the source to version 3 and kept
the same dependency ID and reason in history. The prerequisite Specs
were unchanged, and both disposable databases passed SQLite integrity
checks.

Cancel restored focus to the Remove button. The confirmation returned
focus to the dependencies heading after removal. At mobile width, Tab
did not reach the prerequisite radio in either edition. The runner focused
it programmatically and then selected it with Space. A62 remains partial.
[Installed browser and restart evidence](inventory/r5-spec-dependency-dialogs-verification.json).

### Installed ORM relationship navigation

Both editions executed 261 SQLite navigation reads through their installed
SQLAlchemy models. The replay used a matching owner, an unmatched owner
and an owner linked to a distinct row for all 87 tagged relationships.
It covered 42 collection relationships and 45 scalar relationships. A
substituted join column for Agent Board grants failed the replay.

The native schemas independently returned identical definitions for the
276 inherited foreign keys, including column order and update and delete
actions. Nine additional foreign keys belong to the four authorized Lite
tables. SQLite integrity checks passed on both fresh in-memory schemas.
[Runner, package identity and observations](inventory/r5-relational-navigation-verification.json).

The physical constraint inventory reads eight archived disposable stores,
covering both edition snapshots at format 408, upgrades through 411,
fresh initialization, backup and restore. Every capture retains the 168
tagged tables, including their primary-key order, 346 CHECK expressions
and 612 indexes. The index records preserve key order, collation,
uniqueness, partial status and the SQL hash for explicit indexes.
Each tagged table links to its ORM declaration.

The four authorized Lite tables add five CHECK expressions and nine
indexes. Format 411 and the initialization, backup and restore captures
have the same constraint inventory. The integrated verifier checks the
archive and database digests and re-reads the SQLite definitions.
[SQLite constraint inventory](inventory/r5-sqlite-constraint-inventory.json).

### Spec planning editors

Community 0.4.3 and Lite both saved a root project file, linked an
acceptance criterion to a functional requirement and set that requirement's
explicit functional qualification. Each action wrote one Spec revision.
REST returned the same node classification and note, criterion aspect
and required profile after restarting both installations. SQLite
integrity checks passed on the disposable stores.

The desktop runs resumed after an earlier save. The native HTTP trace
confirmed exactly one write for each editor in every fixture. The three
focused frontend suites passed all 71 tests.
[Installed results and captures](inventory/r5-spec-planning-editors-verification.json).

### Tagged overlay inventory

The TypeScript replay found 25 explicit dialog elements, 18 additional
overlay-named JSX renderers and the inline Header menu branch. It linked
63 JSX calls to their renderer declarations. The inventory records the
Git blob, location and existing captures for each declaration. It keeps
separate calls to a shared renderer visible for review.

The paired Global Discovery captures now identify the nested
`ScopedNodeDetail` renderer that provides the dialog. The standalone
portal adapter supplies a null Share Board slot, and the exported
`PolicyWaiverRequestDialog` has tagged component tests and a re-export.
Both declarations lack a resolved JSX caller in the tagged application source.
Dynamic mounts and each visible branch remain part of the UI review.
The source replay rejected an omitted renderer, and all 14 focused
component tests passed.
[Tagged overlay inventory](inventory/r5-tagged-ui-overlays.json) ·
[Installed node detail replay](inventory/r5-installed-node-detail-modal.json) ·
[Replay and test observations](inventory/evidence/tagged-ui-overlays/observed.json).

### Board tour, derivation context and submission guide

At both widths, both editions completed the Board overview tour and
recorded both steps in browser storage. The Refinement submission
guide copied the workflow for its edition. The test intercepted the
Clipboard API before any platform write and matched the Community
MCP references and the approved Lite guides and REST references.

Both editions required a title, allowed excluding and restoring the
Ideation description, and accepted Escape to cancel. The Lite context
selector associated the title label, kept Tab inside and returned
focus to the opener at both widths. The tagged selector left Tab and
focus outside those controls. The current matrix records the Lite
accessibility changes under K01 and A62.

The observed Board, Ideation, Refinement and Spec records were the
same before the browser pass and after restart. SQLite integrity
checks and all 48 focused frontend tests passed. The browser evidence
binds all three renderers to desktop and mobile captures.
[Installed comparison](inventory/r5-help-context-guide-verification.json).

### Guideline and policy dialogs

Both installations opened the Guideline retirement form, the semantic
waiver request and approval dialogs, and the binding skip dialog at
1,440 and 390 pixels. Retirement, request and skip required a reason.
In the approval dialog, a reason alone left approval disabled without
review evidence. Each flow cancelled from the dialog.

The Guideline heading had zero rendered width in both 390-pixel
catalogs. Searching by the exact title isolated the matching Edit
guideline action. The archived screenshots show the opened forms.

The retirement, waiver and skip table rows matched before the browser
pass and after restart. SQLite integrity checks and all 53 focused
frontend tests passed. Four captured dialogs cover five renderer
declarations because the waiver review uses a shared frame.
[Installed browser and restart evidence](inventory/r5-policy-dialogs-verification.json).

### Standalone overlay exports and primary navigation

The source fixture rendered Share Board and the exported semantic
waiver request directly from the pinned Community and Lite sources.
The standalone adapter kept its Share Board slot empty, and the
waiver export still had no JSX caller in the tagged application.
The browser used synthetic permission and share reads. Escape closed
Share Board, and the waiver form gated its submit on justification
and evidence. Both forms closed with the fixture data intact.

All four desktop and mobile PNG pairs matched byte for byte.
Eight focused frontend tests passed. The overlay census now has
direct capture bindings for all 43 identified renderers.

The navigation map resolves four routes and five Board tabs to their
tagged declarations and 18 archived desktop and mobile comparisons.
It records the pinned default export alias for the root route and the
actual screenshot paths for both editions for every entry.
[Component fixture evidence](inventory/r5-unmounted-overlay-verification.json) ·
[Navigation capture map](inventory/r5-ui-navigation-capture-map.json).

### Installed Spec requirement editors

Both installed editions created functional, integration, observability
and technical requirements from the Spec at desktop and mobile widths.
The integration requirement linked to the functional requirement. The
observability requirement linked to both. Editing the technical
requirement preserved its identity, and assigning its Task raised
coverage from 0/1 to 1/1.

The 24 native writes returned HTTP 200. After restart, both editions
returned the same records, versions and links for their respective
fixtures. SQLite integrity checks and all 163 focused frontend tests
passed. The four editor declarations now have direct capture bindings.
[Installed browser and restart evidence](inventory/r5-spec-requirement-editors-verification.json).

### Current pinned file differences

The file audit replays the two tagged Git trees against the R5 checkout.
Its CSV identifies each of the 820 differences beyond the recorded
namespace rewrites by matrix ID, path, authority, Git mode and blob.
All 30 missing source paths are superseded files from the embedded
frontend build. Each matches an existing replacement review. The
other 638 entries without a matching file review remain visible in the
CSV alongside the 182 matched reviews. The file review column tracks
the dedicated file-review ledger. Behavioral evidence remains in the
surface-specific reports.
[File audit](inventory/r5-product-file-authority.json) ·
[File differences](inventory/evidence/current-pinned-file-delta/deltas.csv).

### F16 README and wheel verification

The checkout's architecture tests reproduced a stale F16 README
projection. The generated Core and Community import counts are now
8,236 and 1,625. The focused F16 rerun passed with all architecture
budgets at zero. The offline wheel rebuild retained all 1,485 package
members byte for byte. The README update changed the embedded package
description and its RECORD entry.
[Executable report, test results, and wheel comparison](inventory/r5-f16-readme-wheel-verification.json).

### Native REST closeout on the final wheel

The integrated inventory distinguishes REST contracts and frontend call
sites from runtime evidence. Three frontend references previously
excluded routes from the qualification gap count. The census now
identifies four routes with only contract or frontend references
among 425 native application registrations.

The tagged packages and final Lite wheel reproduced HTTP 409 on skip
creation and revocation and HTTP 500 on waiver revalidation and valid
Code Evidence rebase application. Both editions reproduced 34
qualified neighboring cases and retained all 15 selected responses
after restart. Read-only SQLite integrity checks passed on each
disposable store. The four faulting operations still require
successful behavior evidence for A03 and the final A92 acceptance.
[Current native REST evidence](inventory/r5-current-rest-qualification-gaps.json).

### Board stage loading, error and empty states

Both installed editions rendered a pending list read, an error and a
recovered empty list in Stories, Ideations, Refinements, Specs and Tasks
at 1,440 and 390 pixels. The browser injected the HTTP 503 only for the
active Board GET. The paginator's Try again and Kanban's Retry then
made real HTTP requests. Those returned 200 and cleared the visible
loading and error indicators.

Twenty-six of the 30 pairs matched pixel for pixel. The other four
showed a background Graph notification or different horizontal positions
in the Tasks view. Both 390-pixel Stories error captures show the New
Story label partly clipped. The
retry button remained visible. The browser tests left stage records
empty, and SQLite integrity checks passed after restart. All 42
focused frontend tests passed.
[Installed stage states](inventory/r5-board-stage-states-verification.json).

### Tagged JSX renderers and Graph Help

The pinned compiler program resolves 526 declarations that own JSX.
All nine route or Board-tab screens and 43 overlay renderers have
direct captures. The catalog records 146 primary renderer bindings
and lists 380 declarations without a dedicated binding. It resolves
direct JSX paths from the screens to 467 renderers. The remaining
59 are available for review through their imports, lazy loaders,
component slots and hosts.
The source replay rejected a report with one renderer omitted.
[Tagged renderer inventory](inventory/r5-tagged-ui-renderers.json).

In both installations, all five Graph Help topics had identical text
and displayed schema version 0.7.0 at both widths. Escape closed Help
and left the Graph open. The Lite dialog received focus on opening
and returned it to the launcher on close. In the tagged replay, focus stayed outside Help on opening and away from the launcher on close. At 390 pixels, the available text width
increased from 125 to 349 pixels with the Lite topic selector.
The change is recorded under M13/K10/A62.

Help interactions issued zero REST mutations. The disposable Board
records stayed empty, SQLite passed integrity checks after restart,
and all six focused tests passed.
[Installed Graph Help comparison](inventory/r5-tagged-graph-help-pair.json).

### Investigation Receipt and Knowledge Graph node preview

The capture catalog binds the archived revocation form at both widths to
the tagged ReceiptDetailModal. The installed Knowledge Graph replay
selected a synthetic Bug in Sigma. Both editions rendered the same
preview text and cleared the selection when Enter activated Close.
At 390 px the tagged minimap intercepted the Zoom out pointer target.
Lite kept the target reachable and widened the preview title.
Both disposable databases passed integrity checks after restart.
Nineteen focused frontend tests passed.

[Investigation Receipt](inventory/r5-receipt-revocation-keyboard-verification.json) · [Node preview](inventory/r5-node-preview-viewport-pair.json).

### Frozen source inventory replay

The CI audit now reads 3,179 Python files from the two tagged Git trees
and regenerates all seven source inventories. It checks 27,565 identities,
their source columns, the original KEEP decisions and the tag and lockfile
metadata. The domain CSV's final classifications are checked against the
change matrix. Python's f-string formatting differences are compared as
parsed expressions. The report uses one compact syntax-tree format for the
17 changed Pydantic declarations and two changed typing declarations in
Python 3.12 and 3.13.

The verifier rejected a candidate omitted from both the gate inventory and
the source matrix. It also rejected a changed Cypher expression in the
domain inventory. [Replay results](inventory/r5-frozen-tagged-source-replay.json).

### Paired overlay viewport captures

The inventory checked both edition captures at desktop and mobile
widths for 41 tagged overlay declarations. The two other declarations
are the Preset list and editor. Their tagged captures and the installed
menu observations verify the R04 launch restriction.
Entity Export saved eight successful Markdown and HTML downloads.
Chromium verified focus restoration, and both disposable databases
retained the Story and Spec records after restart.

The source census now recognizes the tagged Stories Topic action menu
and its equality guard. The installed replay exercised the Edit, Merge
and Archive launchers and switched between two Topics at both widths.
Six tagged and Lite capture pairs were pixel-identical. Escape left
the menu open in both editions, and the mobile Topics panel clipped the
last action before keyboard activation. Both Topics survived restart with
the same values. All 19 focused StoriesPanel tests passed. The CI build
step now runs both tagged JSX inventory verifications after the build.
[Topic menu replay](inventory/r5-story-topic-menu-browser.json).

### Native Spec planning conditions

The 14 dedicated Spec planning rows now record their Board scope, native
callbacks, direct branch guards and dependencies. The inventory rebuilds
those records from the pinned Core sources and checks all 17 registered
components, including the three linked gate contracts. A changed
acceptance-coverage guard was rejected.

The final installed wheel passed 42 Core and 68 Community cases. The
archived JUnit output maps each case to one of the 14 dedicated gates.
The test runner checked module origins and used disposable data.
[Gate Matrix](GATE_MATRIX.csv) ·
[Installed replay](inventory/r5-final-planning-gate-predicates.json).

### Native SDLC transition entrypoints

All 18 labeled SDLC gates now identify the tagged writer declarations
and the preview entrypoints for public transitions. The matrix keeps the
registry's preconditions, reason codes, Board defaults and approved Lite edges.
The internal completion rejection binds to the task validation decision.
The verifier rejected substituting the public Move Card command for it.

On the final Lite wheel, 33 cases passed across 28 selected tests. The
archive links the JUnit results to each gate's bound selectors and records
the installed package hashes. The fixtures used disposable data.

[Gate matrix](GATE_MATRIX.csv) ·
[Installed replay](inventory/r5-final-sdlc-gate-entrypoints.json).

### Code Traceability phase scopes

The matrix records the native Board, subject and revision selectors for
Refinement evidence, Spec evidence disposition, Card target and Card
execution. The Card scope includes the policy version and fallback source
revision. All 63 normalized gate contracts now have explicit scopes.

The installed 0.4.3 and Lite packages each evaluated 138 status pairs.
The two changes match the approved direct transitions for Refinement
completion and Spec execution start. The final Lite wheel passed all
17 native evaluator tests with disposable data.
[Gate matrix](GATE_MATRIX.csv) ·
[Installed comparison](inventory/r5-final-code-traceability-scopes.json).

### Contextual JSX source paths

The tagged JSX audit resolved ten more renderers through the Research
Decision component alias, the React application mount, the React Flow
Lineage node registration and the Knowledge Graph Help body registry.
The static graph now reaches 477 of 526 renderers from the inventoried
screens or application mount.

The 49 remaining declarations have source file assignments from the
tagged Vite rebuild. Twenty-six belong to files outside its output
chunks. Twenty-three belong to files assigned to the output and still
need contextual review. The verifier rejected an omitted React Flow
registration and an incorrect output-module classification.
[Renderer inventory](inventory/r5-tagged-ui-renderers.json) ·
[Tagged rebuild](inventory/r5-ui-bundle-module-verification.json).

### JSX values and remaining source references

The pinned scan traced JSX values through selected object members, inline
map callbacks and helper return values. This linked sixteen more
declarations, including status icons, onboarding steps, resource state
icons and presentation helpers. The source graph reaches 493 of 526
renderers. Another 26 declarations belong to files outside the tagged
rebuild's output chunks.

For the seven remaining chunk-assigned declarations, the inventory
records the resolved references. Share Board and the standalone Waiver
Request export have barrel exports and paired source-fixture evidence.
Delivery Evidence and Quality Gate Preview are source entrypoints with
local child renderers. The recorded references describe the pinned
application source and exclude test harness call sites.
Five retained frontend test suites passed all 67 cases.
[Renderer inventory](inventory/r5-tagged-ui-renderers.json) ·
[Overlay source fixtures](inventory/r5-unmounted-overlay-verification.json).

The source entrypoint map links all 493 reachable JSX declarations to
51 named roots. It includes four routes, five Board tabs, 41 overlays
and the React mount. There are 106 declarations with paths from multiple
roots. Each path stops at the next named root so callers above a modal
or tab do not replace its local context. Two overlay declarations remain
outside the application paths and retain their source-fixture evidence.
The focused verifier rejected an Analytics path assigned to the Stories
tab and an overlay fixture added as an application entrypoint.
The Architecture Boundaries, Entity Export and Knowledge Graph diagnostics
suites passed 25 focused cases.
[Tagged JSX entrypoints](inventory/r5-tagged-ui-renderers.json).

[Overlay viewport map](inventory/r5-overlay-viewport-capture-map.json) · [Entity Export replay](inventory/r5-entity-export-viewport-pair.json).

### Defaults and overrides for Board gates

The inventory verifier checked all 58 Board setting schemas and 74
recorded bindings across 39 gate contracts. Spec planning also checks
which Board and entity fields control each predicate. The Architecture
gate now records the empty list constructed by the tagged Board settings
model when no resource types are supplied. The tagged OpenAPI property
retains its original array schema.

Seven cases per edition exercised the tagged Core and Lite models and the
Architecture predicate. Both enabled the gate only when propagation was
enabled and Architecture was selected. Both rejected an explicit null
list and an empty selection with propagation enabled. The audit rejected
a wrong default, an altered schema, a missing control and a coverage
override assigned to the wrong predicate.
The Spec planning parity and native Resource Gate suites passed 39 cases.
[Gate matrix](GATE_MATRIX.csv) ·
[Board settings replay](inventory/r5-board-settings-runtime-verification.json).

### Entity Export keyboard dismissal

Playwright exercised Escape from the Preview tab, Enter on Cancel, and
Space on the close button for both Story and Spec at desktop and mobile
widths in both installed editions. All 24 applications of those controls
closed the export dialog and restored focus and modal ownership.

The four sandboxed HTML preview cases reproduced the same inherited
focus limitation. Two Tab presses from the Preview tab reached the
frame. Escape left the dialog open, and 12 forward Tab presses left
focus in the frame. The driver then focused Cancel directly and verified
restoration. Neither edition issued a download or wrote either subject.
The disposable stores retained the same records after restart and
passed SQLite integrity checks. A62 remains partial.
[Paired dismissal replay](inventory/r5-entity-export-viewport-pair.json).

### Contextual controls on Tasks and in Spec Q&A

The tagged JSX scan records the exact guards for the Kanban Spec filter,
mention suggestions and the diagram connection panel. The installed
replay covers the first two controls at 1440 and 390 pixels in both
editions. The Kanban control focused its search field, found the Spec
linked to a fixture Task, selected it and cleared the filter. Escape
left the filter open in all four cases. In Spec Q&A, Escape dismissed
the Owner suggestion and kept focus in the input. ArrowDown and Enter
inserted the mention without submitting the question.

Both disposable stores preserved the records after restart. The eight
captures show the control in context, including the Lite Reference Gate
banner above Spec Q&A.

The Architecture connection panel was also captured in both editions at
1440 and 390 pixels. The operator selected the connection, linked the
Storage API interface and changed Direct to Curved. All four native PATCH
requests returned 200, increased the design version by one and preserved
the unrelated diagram elements. Both edits persisted after restart in
each edition. The tagged panel extended 15 pixels beyond the right
edge at both widths. The Lite panel fit within the viewport and the
connection type control was visible in all four cases. A02, A04 and A62
remain partial across the wider inventory, behavior and navigation.
[Contextual controls replay](inventory/r5-contextual-controls-viewports.json).

### Core test paths and native Code Traceability declarations

The current A04 review examined 44 changed Core test files classified
under M01/R07. Seventeen had identical Python structure after applying
the namespace relocation and resolving equivalent Core source
paths. The comparison kept the test assertions, decorators and
selectors intact. Changing an assertion or pointing Lite back to the
old checkout depth failed the focused comparison.

Another test file changes a native Code Traceability catalog assertion
from 21 to 26. The installed tagged and Lite runtimes both registered
the same 26 native names, and both omitted the retired legacy mutation.
The 17 path-qualified files and this targeted registration test passed
131 Lite checkout cases. A04 remains partial for the wider file deltas.
[Core test source review](inventory/r5-core-test-source-path-review.json).

### Current pinned file inputs and REST unit-of-work fixtures

The strict replay at `c839a684` covers 5,338 files from the two tags.
It retains the same 820 rows of differences and matches 182 dedicated
file reviews. The two updated candidate blobs in those rows are the CI
overlay inventory checks and the generated F16 counts in the README.
The verifier checks every replay input against the current checkout and
rejected the older report after those inputs changed.

The three Card, Ideation and Refinement files retain their pinned
assertions after applying the namespace rewrite and the exact test
fixture adaptation. Their client fixture wraps the session in the
registered unit of work. All 42 retained cases passed. Both installed
editions bound the native dependency on the same 68 routes across the
three routers. The source verifier rejected a changed CRUD status
assertion. A04 remains partial for the wider behavioral review.
[Strict file comparison](inventory/r5-product-file-authority.json) ·
[REST fixture evidence](inventory/r5-core-uow-test-fixture-review.json).

### Remaining Core distribution test deltas

The review accounts for all 44 Core Python test files classified
M01/R07 with changes beyond namespace relocation and without a prior
whole-file review. Earlier evidence qualifies 21 files. The 23 other
files include the checkout helper and 22 executed test modules. The
source comparison identifies 38 edited test declarations, three new
declarations and one renamed counterpart. The renamed test exercises the
same isolated Core import through the single Lite wheel.

Pytest collected 277 variants. The initial run passed 276; the skipped
resource token-budget case passed when rerun with the locked tokenizer
version. The tests covered both checkout layouts, malformed source scans,
the pinned standalone Core wheel and a fresh Lite wheel. The verifier
checks every recorded test selector and rejects missing variants. The
wider A04 behavioral review remains partial.
[Core distribution test delta evidence](inventory/r5-core-distribution-test-deltas.json).

### Pinned Pytest selector replacements

The audit compared declarations in all 381 changed pinned Python test
files that contain Pytest cases. The Lite source retains 3,831 selector
names. All 47 absent names have explicit MODIFY authority and a mapped
counterpart. The report reconciles the 18 prior mappings and records the
other 29. The counterparts exercise the authorized changes to same-actor
Q&A, reviewer attribution, Mermaid authoring, Spec admission, historical
Guideline metrics and unified packaging.

There are 49 counterpart selectors. Fresh execution passed 43 Core and
37 Community variants in the Lite checkout, including the Community
clean-wheel test. The remaining selector uses the passing isolated Core
install from the distribution replay, with the same candidate test blob.
The verifier checks the exact collected variant IDs and rejects a
missing selector classified KEEP. A03 and A04 remain partial across
the rest of the preservation review.
[Pytest selector replacement evidence](inventory/r5-replaced-test-selectors.json).

### Distribution boundary files on the installed wheels

The A04 packaging review reconciles the 16 non-test M01/R07 files that
have changes beyond namespace relocation and lacked a prior whole-file
review. For all 15 Python files, the installed bytes matched the wheel
members. The tagged and Lite wheel members matched their Git blobs.
Two Lite files used CRLF line endings. The release wrapper forwarded its
default, relative and absolute output paths and preserved a failing
build's exit status.

The installed gates accepted six valid fixtures and blocked the six
invalid counterparts in each edition. The nine Capstone integration
results matched. The tagged import scan covered the standalone Core
source tree. The Lite import and singleton gates each scanned 900
installed files. The storage-bypass checks blocked on the same 11
fingerprints across both installed packages.
[Distribution boundary evidence](inventory/r5-distribution-boundary-deltas.json).

### Board stage keyboard activation

Both installed editions completed 36 keyboard activations across the
1440- and 390-pixel viewports. Tab and Shift+Tab reached the five Board
views in order. Enter and Space left focus on the activated button and
the native server returned HTTP 200 for every stage. The recorded
workspace revision queries and runtime activation requests also
completed. The Board identity and all five stage counts matched after
navigation and restart.

At 390 pixels in both editions, the focused Specs button's center was
at x=401 after Enter and the focused Ideations button's center was at
x=10 after Space. The visible horizontal interval was x=16 to x=374.
The pinned tag and the Lite wheel have identical JSX for the five view
buttons. The inherited clipping remains open under A62.
[Installed keyboard evidence](inventory/r5-board-stage-keyboard-verification.json).

### Community distribution test deltas

The remaining 18 Community test files complete the M01/R07 review of
78 deltas without earlier whole-file receipts. The other files are 44
Core tests and 16 non-test files. The Community review records seven
replaced test declarations and checks the selected variants against
their exact Git sources and collection results.

The first run passed 273 variants. The architecture inventory still
claimed 1,615 Community-to-Core imports. The native audit returned
1,625 public-contract imports and zero private reach-ins. Commit
`17ddaa9f` corrected the two documented counts. The correction passed
all four documentation tests and the refreshed strict file comparison.
The architecture document is outside the installed Lite wheel payload.

Two readiness cases failed because the test environment lacked
`psutil`. Both passed after installing the locked version 7.2.2 in an
isolated test directory. This accounts for 276 passing variants after
rechecks. Two wheel cases retain passing results at the same test source
blobs. The isolated release E2E result cites its earlier Lite wheel.
A04 remains partial for deltas outside this packaging review.
[Community distribution evidence](inventory/r5-community-distribution-test-deltas.json).
