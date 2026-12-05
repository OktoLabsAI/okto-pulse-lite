# Pulse Lite

This branch contains the R5 reconstruction from both Okto Pulse 0.4.3
releases. See [local installation](docs/INSTALL_LITE.md), the
[baseline lock](BASELINE_LOCK.md) and the [acceptance report](ACCEPTANCE_REPORT.md).
Pulse Lite exposes **20 MCP tools and eight resources**. The 290-tool
catalog from the pinned Core and Community releases is documented in the
[MCP tool crosswalk](MCP_TOOL_CROSSWALK.csv).
Sections that refer to the upstream Community edition describe the reference implementation.

<div align="center">
  <h3><em>Spec-driven project management for AI-assisted development.</em></h3>
</div>

<p align="center">
  <strong>Okto Pulse turns ideas, refinements, specs, tasks, tests and bugs into a governed SDLC board that AI agents can operate through MCP.</strong>
</p>

<p align="center">
  <strong>Ship with AI. Stay in control.</strong>
</p>

<p align="center">
  <a href="https://pypi.org/project/okto-pulse/"><img src="https://img.shields.io/pypi/v/okto-pulse" alt="PyPI version"></a>
  <a href="https://pypi.org/project/okto-pulse/"><img src="https://img.shields.io/pypi/pyversions/okto-pulse" alt="Python versions"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-Elastic%202.0-blue" alt="License"></a>
  <a href="https://github.com/OktoLabsAI/okto-pulse-core"><img src="https://img.shields.io/badge/core-okto--pulse--core-6f42c1" alt="Core repository"></a>
</p>

---

## Table of Contents

- [What is Okto Pulse?](#what-is-okto-pulse)
- [Platform Surface](#platform-surface)
- [Get Started](#get-started)
- [Connect an AI Coding Agent](#connect-an-ai-coding-agent)
- [Token Usage](#token-usage)
- [Core Workflow](#core-workflow)
- [Governance Gates](#governance-gates)
- [Knowledge Graph](#knowledge-graph)
- [Architecture](#architecture)
- [CLI Reference](#cli-reference)
- [Run with Docker](#run-with-docker)
- [Data Storage](#data-storage)
- [From Source](#from-source)
- [Troubleshooting](#troubleshooting)
- [Release Notes](#release-notes)
- [License](#license)

**Reference documents**

| Document | Contents |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Dependency owner matrix, adapter source map and the **port → adapter matrix** |
| [`docs/RELEASE-NOTES.md`](docs/RELEASE-NOTES.md) | Full changeset per version |
| [`docs/TOKEN-USAGE.md`](docs/TOKEN-USAGE.md) | Measured MCP context cost for agents |
| [`docs/kg-health.md`](docs/kg-health.md) | Knowledge Graph health signals and triage |
| [`docs/KG_SOURCE_NAVIGATION.md`](docs/KG_SOURCE_NAVIGATION.md) | Open owning artifacts from KG nodes and Global Discovery; provenance resolution, permissions and read-only API |
| [`docs/DIAGRAM_CANVAS_AND_LINEAGE_UI.md`](docs/DIAGRAM_CANVAS_AND_LINEAGE_UI.md) | Architecture canvas margins, explicit lineage connection handles, status colors and isolated browser validation |
| [`docs/GRAFX_V005_ADOPTION.md`](docs/GRAFX_V005_ADOPTION.md) | Grafx 0.0.5 adoption, optional capability boundary, Settings and validation checkpoint |
| [`docs/GRAFX_ADVANCED_ADOPTION_0_0_6.md`](docs/GRAFX_ADVANCED_ADOPTION_0_0_6.md) | Grafx 0.0.6 adoption: composed reads, ranked search, independent Global readers, history/provenance and analytics; API/configuration contracts and validation evidence |
| [`docs/GRAFX_RECOVERY_BATCHING.md`](docs/GRAFX_RECOVERY_BATCHING.md) | Bounded Global recovery writes, rollback/fencing guarantees and remaining batch opportunities |

## What is Okto Pulse?

Okto Pulse is a local-first SDLC workbench built for teams that use AI coding agents but still want traceability, quality gates and durable project memory.

Instead of sending an agent straight from a prompt to code, Okto Pulse keeps the work explicit:

```text
Stories -> Ideation -> Refinement -> Spec -> Tasks / Tests / Bugs
```

Every stage has structured artifacts, lineage, status transitions and validation rules. Agents can create and update those artifacts through MCP tools, while humans can inspect and steer the same work in the web UI.

## Platform Surface

| Surface | Count |
| --- | ---: |
| MCP tools exposed by `pulse-lite serve` | 20 |
| MCP resources exposed by `pulse-lite serve` | 8 |
| Internal Core MCP command entries | 290 |

The crosswalk records the public Lite tools, retained internal or REST
capabilities, and authorized removals for all [290 upstream tools](BASELINE_LOCK.md).

## Get Started

### 1. Install

```bash
pip install /path/to/okto_pulse_lite-0.4.3-py3-none-any.whl
```

Pulse Lite requires Python 3.11 or later. Build the wheel with the
[installation instructions](docs/INSTALL_LITE.md).

> [!NOTE]
> On first run, Okto Pulse downloads the `all-MiniLM-L6-v2` sentence-transformers model into the Hugging Face cache. This powers semantic search in the Knowledge Graph. If the model cannot be downloaded, the app still starts in deterministic stub mode and the Settings view reports that semantic search is disabled.

### 2. Initialize a workspace

The first `pulse-lite serve` initializes an empty data home under
`~/.pulse-lite` by default. For offline initialization, run
`pulse-lite init --home /path/to/new/pulse-lite-home`.

### 3. Start the app

```bash
pulse-lite serve
```

Default endpoints:

| Endpoint | URL |
| --- | --- |
| Web UI + API | `http://localhost:8100` |
| MCP server | `http://localhost:8101/mcp` |

Both listeners run in one Python process. This keeps the embedded graph database under a single writer while still exposing independent API/UI and MCP ports.

### 4. Open the UI

Go to `http://localhost:8100`, select the default board and start with either:

- a **Story**, when you want lightweight pre-ideation context grouped by topic
- an **Ideation**, when the feature or problem is already ready to be discussed

## Connect an AI Coding Agent

Most agent tools can discover the generated `.mcp.json` automatically when they run from the same directory.

Agents use the Lite MCP catalog and their assigned board access. Start with the relevant workflow guide or call `pulse_next` for the target. Clients can retrieve a guide by URI or with `pulse_read`.

| Agent or tool | Setup |
| --- | --- |
| Claude Code | Run it from the directory that contains `.mcp.json`. |
| Claude Desktop | Copy the generated MCP server block into Claude Desktop settings. |
| Codex | In **Menu → Agents**, create an agent or regenerate its key, then click **Codex (CLI)** and run the copied command in your terminal. |
| Cursor | Add the MCP server URL in Cursor MCP settings. |
| VS Code | Copy the server block into `.vscode/mcp.json`. |
| Windsurf / Cline | Use the generated `.mcp.json` when supported. |

The **Codex (CLI)** button copies `codex mcp add okto-pulse --url "<Pulse MCP URL with agent key>"`,
using the runtime MCP address and the newly revealed API key. Install Codex CLI
first. After rotating the key, copy and run the new command, then restart the
Codex session; the old key stops working. Configuration copying is disabled when
the reveal-once key is hidden. Keep the copied command private: it contains the
key and can be saved in shell history and Codex's configuration. The command
configures a connection; board access still needs to be granted in Pulse.
See the [official Codex MCP documentation](https://developers.openai.com/codex/mcp/).

Generated shape:

```json
{
  "mcpServers": {
    "okto-pulse": {
      "url": "http://localhost:8101/mcp?api_key=dash_..."
    }
  }
}
```

If you change the MCP port, regenerate the file using the same Lite home:

```bash
pulse-lite init --home /path/to/pulse-lite-home --agents
```

## Token Usage

Connecting an agent over MCP has a fixed context cost (the tool catalogue) plus a variable cost
(tool responses). Response projections — `summary`, `detail`, `full` — let you trade detail for
tokens.

**→ [Measured token usage](docs/TOKEN-USAGE.md)** — fixed cost per connection, on-demand resources,
variable response cost and ballpark session profiles.

## Core Workflow

Okto Pulse is intentionally workflow-first. Each stage answers a different question.

| Stage | Purpose |
| --- | --- |
| **Stories** | Optional lightweight user-story inputs, grouped by topic, that can feed one or more ideations. |
| **Ideation** | Capture the problem, assess ambiguity and collect Q&A before committing to a solution path. |
| **Refinement** | Investigate code, constraints, prior decisions, mockups, architecture and knowledge entries. |
| **Spec** | Define acceptance criteria, functional requirements, business rules, API contracts, tests and decisions. |
| **Sprint** | Slice approved specs into reviewable implementation batches when the work is large. |
| **Tasks / Bugs** | Execute implementation with linked tests, bug evidence, validation and conclusions. |

The lineage graph keeps these relationships inspectable, including story-to-ideation and Task-to-scenario and Bug-to-Task relationships.

## Governance Gates

Okto Pulse protects the workflow with checks that run on status transitions.

- Check and submit Spec planning through a single validation. The report shows actionable links, qualitative dimensions, findings and any blocking board checklist. Requirement lint runs automatically and supplies advisory findings.
- Define tests as Spec scenarios. Tasks see the scenarios for their criteria and record real verification evidence during execution.
- Tasks use checkpoints for resumable progress and a completion report with completeness, drift and justifications. Use `pulse_next` to confirm the current state.
- Project resources are optional. Resolve contradictions and supersessions surfaced during Spec validation.

Board settings configure applicable checks and thresholds.

## Knowledge Graph

Okto Pulse maintains an embedded per-board Knowledge Graph for durable project memory.

Agents use the graph to:

- find related prior decisions
- detect contradictions and superseded context
- reuse lessons from previous bugs
- query global discovery context across boards
- review conflicts and possible supersessions when validating a Spec

Operational health is visible through:

- the in-product KG view
- dead-letter and queue metrics
- graph database runtime settings in the board settings panel

GET /health is a constant-time liveness endpoint: it performs no storage
scan and returns HTTP 200 with status "healthy" while the process can answer
requests. Use application workflows or a verified backup/restore procedure
for recovery; direct SQL repair is unsupported.

## Architecture

Pulse Lite ships one Python wheel. The internal `core` package owns the
SDLC domain, governance gates and Knowledge Graph contracts. The internal
`pulse_lite` package supplies the SQLite and Grafx adapters, filesystem,
scheduler, telemetry state, REST app and MCP host.

Core defines the ports and the Lite adapters fill them at startup. An
unfilled slot fails closed.

**→ [Architecture in full](docs/ARCHITECTURE.md)** — dependency owner matrix (AF-05/AF40),
registration flow, the adapter source map, and the **port → adapter matrix** showing which core
contract each adapter module implements.

## CLI Reference

| Command | Description |
| --- | --- |
| `pulse-lite init` | Initialize local data, seed the default board and generate `.mcp.json`. |
| `pulse-lite init --agents` | Regenerate MCP agent configuration. |
| `pulse-lite serve --accept-terms` | Accept terms non-interactively on startup. The environment variable `OKTO_PULSE_TERMS_ACCEPTED=1` also works. |
| `pulse-lite serve` | Initialize an empty Lite home and start API/UI and MCP in one Python process. |
| `pulse-lite serve --api-port N --mcp-port M` | Override API/UI and MCP ports. |
| `pulse-lite status` | Show service status, database path, size and board counts. |
| `pulse-lite status --json` | Emit one status object. SQLite errors return exit 1. |
| `pulse-lite code-traceability requests <board_id>` | List persisted code-investigation requests. |
| `pulse-lite code-traceability receipts <board_id>` | List agent-attested execution receipts. |
| `pulse-lite code-traceability inspect <board_id> <kind> <record_id>` | Inspect one persisted request or receipt. |
| `pulse-lite code-traceability diagnose <board_id>` | Validate the persisted Code Traceability schema and board policy. |
| `pulse-lite metrics status [--window-days N]` | Show local metrics state and aggregates. N is 1–400 and defaults to 30. |
| `pulse-lite metrics enable-beacon --policy-version VERSION --yes` | Opt in to anonymous hourly aggregate metrics. |
| `pulse-lite metrics disable` | Turn metrics off. |
| `pulse-lite metrics export [--output PATH]` | Export local metrics as JSONL. |
| `pulse-lite metrics purge-local --yes` | Delete local metrics files after explicit confirmation. |
| `pulse-lite api-key --handoff-file PATH` | Atomically consume a reveal-once bootstrap API-key handoff. |

The former `reset`, `verify-pipeline` and `kg` command group are no longer accepted,
including their help/options. The CLI returns the standard unknown-command
error (exit 2) before accessing data. Use `status` for local observation; it
does not certify KG health or perform recovery. See [health observations](docs/kg-health.md)
and the [historical CLI corrections](docs/CLI_ISSUE_CLOSEOUT_20260913.md).

## Run with Docker

### Published image

```bash
docker run -d --name pulse-lite \
  --ulimit nofile=65536:65536 \
  -e HOST=0.0.0.0 \
  -e MCP_HOST=0.0.0.0 \
  -e DATA_DIR=/data \
  -p 127.0.0.1:8100:8100 \
  -p 127.0.0.1:8101:8101 \
  -v pulse-lite-data:/data \
  ghcr.io/oktolabsai/okto-pulse-lite:latest
```

Then open `http://localhost:8100`. The first startup prints the newly created
bootstrap API key once. Persisted keys cannot be recovered; regenerate a key
through the UI/API if needed. Automation can use `init --bootstrap-key-handoff`
and consume that explicit file with `api-key --handoff-file`.

### Compose

Use the production compose file once the selected Lite version is available on PyPI:

```bash
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
```

Use the local compose file to build the Lite image from this checkout:

```bash
docker compose build
docker compose up -d
```

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | API/UI bind host. Use `0.0.0.0` in containers. |
| `MCP_HOST` | `127.0.0.1` | MCP bind host. Use `0.0.0.0` in containers. |
| `DATA_DIR` | `~/.pulse-lite` | SQLite database, uploads, graph storage and terms-acceptance root. Resolved from `--home`, the environment or dotenv. |
| `CORS_ORIGINS` | `*` | Comma-separated allowed browser origins, e.g. `https://one.example,https://two.example`. Explicit values are preserved. Not authentication or a firewall. |
| `KG_BASE_DIR` | derived from `DATA_DIR` | Per-board graph database location. |
| `KG_GRAFX_DESCRIPTOR_REVALIDATION` | `generation` | Grafx process-local descriptor policy: `generation` or `strict`. |
| `KG_GRAFX_MAX_OPEN_FILES` | `96` | Per-handle descriptor-cache ceiling for the pooled Grafx lanes. Bounds the process file-descriptor footprint of Board + Global graph handles; restart required. Raise only together with the container `nofile` ulimit. |
| `HF_HOME` | `~/.cache/huggingface` | Sentence-transformers model cache. |
| `MCP_TRACE_ENABLED` | unset | Set to `1` to record MCP calls for replay testing. |
| `MCP_TRACE_DIR` | `${KG_BASE_DIR}/mcp_traces` | Trace output directory when tracing is enabled; falls back to `./mcp_traces` when `KG_BASE_DIR` is unset. |
| `MCP_ADMISSION_MAX_ACTIVE` | `4` | Maximum concurrent MCP tool calls. REST/UI and MCP session/stream transport stay outside this gate. |
| `MCP_ADMISSION_MAX_ACTIVE_PER_SESSION` | `2` | Maximum concurrent MCP tool calls owned by one session. |
| `MCP_ADMISSION_MAX_ACTIVE_WRITERS` | `1` | Fixed single-writer lane; values other than `1` are rejected to preserve embedded persistence ownership. |
| `MCP_ADMISSION_MAX_QUEUED` | `16` | Maximum short-wait MCP tool calls across all sessions. |
| `MCP_ADMISSION_MAX_QUEUED_PER_SESSION` | `4` | Maximum queued MCP tool calls owned by one session. |
| `MCP_ADMISSION_WAIT_TIMEOUT_MS` | `250` | Maximum queue wait before a fail-fast saturation result. Set to `0` to reject instead of waiting. |
| `MCP_ADMISSION_RETRY_AFTER_MS` | `500` | Retry delay advertised by a retryable `mcp_admission_saturated` result. |

For Grafx, `generation` is the Pulse default. Pulse owns each managed generation directory and
performs restore/generation replacement only with its handles closed, satisfying this policy's
closed lifecycle. It amortizes descriptor identity proofs only for Grafx's canonical heap, catalog,
index and WAL names; control and unknown names remain strict. This removes repeated namespace
system calls from page-heavy graph reads without changing Grafx locking, WAL, OCC or snapshot
rules. Keep it for the ordinary local Pulse runtime where no other tool mutates the live generation.

`strict` proves the physical identity behind every cached descriptor hit. Select it when external
tools may touch the database directory, during manual maintenance or forensics with uncertain
directory provenance, on mixed-trust hosts, with live file replacement/replication that swaps
names, or on an unsupported shared filesystem. Its advantage is detecting an out-of-protocol path
replacement at the next physical operation; its cost is repeated namespace/descriptor calls on hot
files. Conversely, `generation` can defer detection of that unsupported mutation until directed
invalidation, generation advance or reopen. The policy is process-local and not persisted; it does
not alter OCC, WAL, durability or multiwriter/multireader guarantees. Pulse fixes one policy per
Grafx pool and refuses a handle whose observed effective mode differs from configuration. The full
whitelist and transition matrix are specified in Okto Grafx's
`docs/architecture/ST2_DESCRIPTOR_REVALIDATION.md`.

MCP admission is intentionally scoped to tool execution. Saturated calls receive
a bounded, retryable outcome with `next_action.rel=retry_after`; initialization,
streaming, resources, prompts, and the API/UI listener do not enter this queue.

## Data Storage

Pulse Lite stores its default local state under `~/.pulse-lite/`. Use
`--home` or `DATA_DIR` to select a separate Lite home.

```text
~/.pulse-lite/
|-- data/
|   `-- pulse.db
|-- boards/
|   `-- {board-id}/
|       |-- graph_backend_binding.json
|       `-- grafx/
|           `-- {generation}/
|-- global/
|   |-- graph_backend_binding.json
|   `-- grafx/
|       `-- {generation}/
|-- uploads/
|   `-- {board-id}/
`-- mcp_traces/
```

> [!WARNING]
> Keep the existing Community data directory for the Community installation.
> Use a new Lite home for a fresh installation and use KG Health to diagnose
> graph errors. Follow the documented copy procedure for compatible stores.
> [Backup and migration instructions](docs/INSTALL_LITE.md).

## From Source

Clone the Lite repository and run the build from its root.

```bash
git clone https://github.com/OktoLabsAI/okto-pulse-lite.git
cd okto-pulse-lite
```

Build the frontend and single Python wheel, then install the wheel and
serve it from a new Lite home. [Build and install commands](docs/INSTALL_LITE.md).

## Troubleshooting

<details>
<summary>Embedding model did not download</summary>

Restore network access and restart:

```bash
pulse-lite serve --home /path/to/pulse-lite-home
```

</details>

<details>
<summary>AI agent cannot connect to MCP</summary>

Check that the MCP port in `.mcp.json` matches the running server:

```bash
pulse-lite serve --home /path/to/pulse-lite-home --api-port 8100 --mcp-port 8101
pulse-lite init --home /path/to/pulse-lite-home --agents
```

If running in Docker, expose the MCP listener with `MCP_HOST=0.0.0.0` and publish the port.

</details>

<details>
<summary>Grafx reports lock, WAL or page-geometry errors</summary>

First confirm that only one `pulse-lite serve` process is using the same
data directory. Then open board settings and check the following.

- configured Board and Global Discovery providers
- Grafx page size (fixed for each existing generation)
- Grafx descriptor revalidation mode (`generation` for Pulse-managed paths;
  `strict` for forensic or externally shared paths)
- KG health and dead-letter metrics

The DLQ Inspector in **Settings → Event Queue** can redrive an individual row or
all accessible rows after their root cause is fixed. `Redrive all` requires an
explicit UI confirmation and drains the board DLQ through bounded 200-row
transactions. Both modes are permission-gated, idempotent and wake the
consolidation worker.

Use the contextual error message as the source of truth when reporting an issue.

</details>

<details>
<summary>Server stops accepting requests: "Too many open files"</summary>

The graph runtime caches file descriptors per pooled lane handle
(`KG_GRAFX_MAX_OPEN_FILES`, default 96 per handle), but the process also holds
SQLite, socket and embedding-model descriptors. On a stock container limit
(often 1024) a busy Board plus Global Discovery can still exhaust the process
file-descriptor budget: `socket.accept()` starts failing with
`OSError: [Errno 24] Too many open files` and board creation stops working.

Give the container more room and restart. The shipped compose files already set
`ulimits.nofile` to 65536; a plain `docker run` needs the flag:

```bash
docker run -d --name pulse-lite --ulimit nofile=65536:65536 \
  -e HOST=0.0.0.0 -e MCP_HOST=0.0.0.0 -e DATA_DIR=/data \
  -p 127.0.0.1:8100:8100 -p 127.0.0.1:8101:8101 \
  -v pulse-lite-data:/data \
  ghcr.io/oktolabsai/okto-pulse-lite:latest
```

**Stale serve lock after a crash.** A server that dies hard can leave
`<data-dir>/.okto-pulse-serve.lock` behind. Normally the lock self-heals: the
owner refreshes a heartbeat every 30 s, and a peer takes over once the
heartbeat is older than 120 s **and** the recorded PID is dead. If startup
still refuses with `ServeAlreadyRunningError`, inspect the lock and remove it
only when the recorded PID is provably not a live Pulse Lite server:

```bash
cat /data/.okto-pulse-serve.lock        # JSON payload; note "pid"
kill -0 <pid>                           # fails => PID is dead; safe to remove
rm /data/.okto-pulse-serve.lock
```

A recycled PID owned by an unrelated process also counts as dead for this
purpose — verify with `ps -p <pid>` that it is not `pulse-lite serve` against
the same data directory. Never remove the lock while a server may still be
running against that directory: two writers on one graph directory corrupt the
WAL contract.

</details>

## Release Notes

**In development: 0.4.5.** Supersedes the `v0.4.4` tag, which was tagged but
never published while organization GitHub Actions were billing-blocked; no
image or wheel qualification was ever produced for it. The release bounds the
graph runtime's file-descriptor footprint: every pooled Grafx lane handle now
carries an explicit per-handle descriptor cap (`KG_GRAFX_MAX_OPEN_FILES`,
default 96) instead of inheriting the engine's 256 per handle, and Docker
deployments get an explicit `nofile` ulimit. This fixes the "Too many open
files" exhaustion seen on stock 1024-descriptor containers with one Board
plus Global Discovery. 0.4.5 also closes the two release-gate findings that
blocked the 0.4.4 qualification: the `pulse_transition` MCP contract now pins
the public projection of the accepted schema, and the F16 SaaS closure audit
reports zero findings. Startup continues to require the exact storage format;
it never silently converts an existing database.

A supported predecessor database can be converted one schema at a time
into **new verified copies**. [Supported sequence](docs/INSTALL_LITE.md).

```bash
pulse-lite storage upgrade-copy --source-db ORIGINAL_DB --output-db NEW_DB --json
```

The output file must not exist. The command preserves every source table's rows
and historical receipts, adds the task requirement tables and guards, and advances
the derived freshness fence. Its JSON receipt includes preservation hashes.
The original database and active installation remain unchanged. Keep its associated
graph, uploads and metrics directories; this command copies only SQLite storage.
Unknown or modified formats are refused. The 0.4.0 boundary with pre-0.4.0 storage
remains incompatible; this command does not convert those installations.

**→ [Full release notes](docs/RELEASE-NOTES.md)** — 0.4.0, 0.3.3, 0.3.2, 0.3.1 and 0.3.0 changesets, plus 0.2.6, 0.2.5,
0.2.3, 0.2.2, 0.2.1 and 0.2.0.

## Graph storage

See [Local/remote integration and recovery regression](docs/LOCAL_REMOTE_INTEGRATION_2026_09_14.md)
for the preserved local changes and their integration with the Grafx-only runtime.

See [Open PR review for 0.3.3](docs/PR_REVIEW_2026_09_14.md) for integration decisions,
compatibility evidence and deferred dependency migrations.

See [CLI, configuration and badge-refresh fixes (#84–#88)](docs/ISSUE_CLOSEOUT_84_88.md)
for export error behavior, terms storage, CORS configuration and validation evidence.

See [Delivery evidence: committed code and test-card verification](docs/DELIVERY_EVIDENCE.md)
for the separate Spec completion gate, UI, REST/MCP contracts and audited exemptions.

See [Code Evidence Matrix: associations and coverage](docs/CODE_EVIDENCE_MATRIX_PRESENTATION.md)
for the distinction between contextual references and applicable evidence.

See [Cognitive Action Center: review knowledge gaps](docs/COGNITIVE_ACTION_CENTER.md)
for the human review workflow, waiver effects, failed-processing navigation and permissions.

See [KG Health: observe, diagnose and recover](docs/KG_HEALTH_DASHBOARD.md)
for the operations dashboard, contextual help, action impacts and recovery safeguards.

Community uses **Okto Grafx only**, pinned to the published `okto-grafx[accel]==0.0.8` release. `uv.lock` resolves Grafx from the official PyPI artifacts. See [Grafx-only runtime, settings, retirement and data preservation](docs/GRAFX_ONLY_COMMUNITY.md). The Core remains storage-agnostic.

## SaaS Closure Audit

The executable ownership matrix is generated by `okto-pulse-saas-closure`. Every transitional budget must remain zero; the command fails closed on import, dependency, adapter, wheel, or documentation drift.

<!-- AF33-CAPSTONE-MATRIX:BEGIN -->
| Surface | Core contract | Community/local adapter | SaaS swap target | Executable gates |
| --- | --- | --- | --- | --- |
| Relational runtime | repository/UoW and schema lifecycle ports; no ad-hoc dialect or engine/session factory bypass | SQLite/SQLAlchemy adapters in community.adapters.sqlalchemy_* and relational_schema_lifecycle | SQLite -> Aurora/Postgres | run_relational_residue_gate, audit_dependency_conformance, audit_community_core_import_boundary |
| KG graph runtime | KG interfaces, policies and adapter-neutral schema compatibility helpers | edition-owned graph adapters behind Community routed composition | edition graph adapters -> remote graph provider | audit_dependency_conformance, ImportBoundaryGate, audit_community_core_import_boundary |
| Durable files and artifacts | StorageProvider, RebuildAuditArtifactStore and CognitivePendingWorkProvider contracts | filesystem storage, upload_dir, rebuild audit storage and cognitive-pending providers | filesystem -> S3 | run_rebuild_audit_storage_gate, run_core_settings_defaults_gate, run_public_config_stability_gate |
| Telemetry effects | TelemetryPort contracts, event schema and privacy policy | local JSONL store, state files, beacon sender and product telemetry adapters | local telemetry files/API -> AWS telemetry API | run_telemetry_store_ownership_gate, run_telemetry_sender_ownership_gate, run_telemetry_product_ownership_gate |
| Scheduler/runtime effects | JobSpec, SchedulerControl and KG daily tick policy | APScheduler-backed SingletonSchedulerControl | APScheduler local runtime -> runtime scheduler adapter | SchedulerControlSymbolGate, scheduler_signal_conformance |
| MCP resources and versions | MCP instruction/resource/version provider ports and stable public catalog | Community resource catalog, capability descriptors and package version wiring | local catalog/version reads -> deployment provider | run_public_config_stability_gate, register_instruction_provider, register_package_version_provider |
<!-- AF33-CAPSTONE-MATRIX:END -->

<!-- F16-SAAS-CLOSURE:BEGIN -->
| F16 executable surface | Owner | Observed | Terminal target |
| --- | --- | ---: | ---: |
| Core import rows | Core | 8260 | classified |
| Community-to-Core import rows | Community | 1724 | classified |
| Direct dependency rows | Distribution owner | 30 | classified |
| `import_boundary_baseline` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `singleton_baseline` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `dependency_temporary_exceptions` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `graph_runtime_compatibility` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `rebuild_artifact_compatibility` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `community_private_reach_ins` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `community_adapter_bridges` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
| `af35_relational_residue` budget | `675c43ee-7d91-4cc3-8f87-44eeb293f90c` | 0 | 0 |
<!-- F16-SAAS-CLOSURE:END -->

## License

[Elastic License 2.0](./LICENSE) - free for personal and commercial use. You may not provide this software to third parties as a hosted or managed service.

Copyright 2026 Okto Labs
