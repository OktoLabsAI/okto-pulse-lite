# Pulse Lite R5 upstream baseline

Both annotated tags were resolved against the repositories' GitHub remotes with
`git ls-remote <origin> 'refs/tags/v0.4.3*'`. Local tag objects and peeled commits
matched both responses. The source census verified analyzed source bytes against
the corresponding Git blob IDs.

| Repository | Annotated tag object | Commit | Tree |
|---|---|---|---|
| OktoLabsAI/okto-pulse-core | `5fffe10ea295e871036f23db35d917c749b89a2a` | `58d9f64b18e46951eb86aecd2df38d7c6c5a99f5` | `f6b6b93c9809271aa3b4970cabcaf1e3962be857` |
| OktoLabsAI/okto-pulse | `eadf46123dbeb1017e33b213cc9e2febeae83239` | `d2bfa4d235dfc4e522fcb94588fe9640c2795cad` | `57b9a204414dbbaf015e63895bf7bdad27fb12ef` |

The local refs are `refs/tags/upstream/core/v0.4.3` and
`refs/tags/upstream/community/v0.4.3`. The R5 worktree starts at the Community
commit. The R4 worktree, including pending tracked and untracked source files,
was captured in `archive/pulse-lite-r4-before-r5` at
`6b88dcb4b267b16637ce4778e429a9c62ead5266`. The original working tree and index
were preserved. All probes use isolated stores.

The preservation matrix check confirms that the current branch descends from
the transplant at `4fa92dea` and rechecks all 5,338 tagged blobs at that
commit. The Core tag is its second parent. The original Community frontend
source tree matches the tag through the transplant verification commit
`459cfe51`, before the Lite distribution changes.
[Transplant blob evidence](inventory/transplant-blob-coverage.json).

[R5-A1](PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md) uses the same two
tags. The supplied source has SHA-256
`1e14c53467af2b57d7c4df9535d84b28ee08725457347636f0752e5e68feec0f`.
[Addendum crosswalk](inventory/r5-addendum-crosswalk.csv).

## Dependencies

Both upstream Python distributions report `0.4.3` and require Python 3.11 or
later. [baseline-identity.json](inventory/baseline-identity.json) records the
dependency constraints and SHA-256 of the project manifests and lockfiles. The
Core lock contains 159 entries and the Community lock contains 156. The
Community frontend reports `0.4.3` and uses npm lockfile format 3. The exact
frontend sources compiled with Node 24.15.0 after `npm ci`.

## Measured upstream v0.4.3 inventory

| Evidence | Count | Source |
|---|---:|---|
| Core Git blobs | 2,649 | Recursive Git tree |
| Community Git blobs | 2,689 | Recursive Git tree |
| Upstream MCP tools | 290 | Core registry and materialized Community transport, with equal name sets |
| Upstream MCP resources | 54 | Materialized Community transport |
| HTTP method/route pairs | 433 | Community application registrations with OpenAPI cross-check |
| Relational models and tables | 168 | SQLAlchemy registry and in-memory SQLite schema |
| Spec planning components | 17 | Pinned Core `PLANNING_COMPONENTS` declaration |
| Python test declarations | 14,763 | Python source AST, before pytest parametrization and collection |
| Frontend test files | 330 | Pinned file manifest |
| Frontend test/group declarations | 2,614 | TypeScript source AST, before runner parametrization and collection |

The Pulse Lite public MCP endpoint exposes 19 tools and eight resources.
The [MCP tool crosswalk](MCP_TOOL_CROSSWALK.csv) records the disposition
of all 290 upstream tools.

The MCP and REST inventories were extracted with Python 3.11.14, Pydantic
2.13.3, FastAPI 0.136.1, FastMCP 2.14.7 and MCP 1.27.0. The probe constructs the
Community application without running its lifespan and records whether each
transport tool publishes an output schema. The counts reflect the registries
before request-time authorization filters. The HTTP total contains 425
application registrations and eight GET or HEAD bindings for the four
FastAPI documentation paths.

The HTTP inventory binds the method and path of every documented operation
to its OpenAPI parameters, request body and responses. The recorded routes
also carry their registered dependency callables and explicit status when
supplied. The excluded registrations comprise the framework bindings and
the 202 delivery-readiness requeue. The UI capture catalog links reviewed
declarations to tagged screenshots and their recorded checksums.
[HTTP inventory](inventory/api_routes.csv) ·
[UI capture catalog](inventory/ui-baseline-captures.json) ·
[Pinned inventory replay](inventory/r5-baseline-inventory-replay-verification.json).

The handler catalog uses those same route IDs to bind all 425 application
registrations to tagged functions. It checks 410 method decorators and
reconstructs the other 15 registered names and paths from the Quality and
Validation Cycle factories. It records the declared HTTP success statuses,
direct project calls, inline HTTP exception statuses and the reachable
local helpers. CI regenerates and compares the catalog against the tag.
[REST handler bindings](inventory/baseline-rest-handler-bindings.json).

The relational inventory binds the table name of every registered model
to its declaration in `domain.csv`. Its catalog records mapped attributes,
ORM relationships, foreign keys, columns and the materialized SQLite
definitions. The schema fingerprint matches the earlier disposable database
probe. [Relational catalog](inventory/baseline-relational-domain.json) ·
[Installed comparison](inventory/r5-relational-domain-verification.json).

The domain inventory includes 368 module-level standard-library Enum
classes and two Enum factory declarations from the pinned tags. The
comparison checks the declarations against R5, including the approved
REST update audit value and every original member in that enum.
[Domain inventory](inventory/domain.csv) ·
[Current inventory replay](inventory/r5-current-inventory-consistency.json).

The same inventory includes 813 module-level Pydantic and settings
classes and 15 factory declarations. The scanner follows inheritance
and imports across both tagged sources and records each declaration
under its stable domain ID.
[Source and installed OpenAPI comparison](inventory/r5-pydantic-domain-verification.json).

The pinned Python sources also declare 1,726 module-level standard-library
dataclasses. The inventory adds 1,039 distinct domain IDs and identifies
687 previously listed classes as dataclasses. The replay checks whole
files or exact declarations after package relocation and records the
11 changes against their matrix entries.
[Dataclass comparison](inventory/r5-dataclass-domain-verification.json).

The tagged Python typing census records 280 Protocols, 31 explicit type
aliases, 12 TypedDicts and one named tuple. The inventory adds 254 domain
identities and identifies 70 existing entries with their typing kinds.
[Typing contract comparison](inventory/r5-typing-domain-verification.json).

The native graph contract records the ordered node and relationship names,
directed endpoint pairs, schema metadata and typed query vocabulary from
the pinned Core. The installed replay preserves each definition and the
resolver decisions for the full endpoint matrix.
[Graph contract inventory](inventory/r5-current-graph-domain-contract.json).

The gate matrix maps all 17 Spec planning components to their source and
evidence. Spec validation, decomposition and Checklist use the existing
contract rows. Requirement Lint, Policy Compliance, Architecture and resource
task coverage have dedicated entries. The native Bug regression gate is
bound to the Board switch, severity threshold and execution predicates.
The matrix has 59 gate contracts and 58 typed Board Settings paths. The
operational gate replay covers 42 Core declarations, including Task validation
thresholds inherited from the Board and overridden by the Spec, the evidence
requirement when writing a Test Scenario, and the Board's scenario limit for
Test Card creation and link changes.
[Gate matrix](GATE_MATRIX.csv).

## Reproduction

Create byte-preserving source archives with
`git -c core.autocrlf=false archive` using the two local upstream refs.
Extract them into sibling directories named `okto-pulse-core` and
`okto-pulse`. Run the following from the R5 worktree. For the contract probe
install the paired v0.4.3 Core and Community wheel metadata in the Community
lock's dependency environment. The probe imports the application callbacks
from the Git archives.

```sh
python -B scripts/lite_baseline_inventory.py --snapshots <snapshots>
python -B scripts/lite_baseline_contracts.py --snapshots <snapshots>
python -B scripts/lite_relational_domain_inventory.py --snapshots <snapshots> --output inventory/baseline-relational-domain.json
node scripts/lite_baseline_ui.mjs <snapshots>/okto-pulse
python -B scripts/lite_baseline_matrix.py --snapshots <snapshots>
python -B scripts/verify_lite_inventory.py
python -B scripts/lite_baseline_rest_handlers.py --output <file>
python -B scripts/verify_lite_file_delta.py --candidate HEAD --check
python -B scripts/audit_lite_declarations.py --candidate HEAD --check
node scripts/verify_lite_ui_declarations.mjs HEAD
node scripts/verify_lite_frontend_resources.mjs HEAD
```

The matrix generator derives the REST dispositions from the reviewed rules
and writes them to the route inventory. The CI verifier replays the
classifications from the checked-in inventories and compares each row's
disposition, authority and justification.
CI fetches the pinned tags and checks the candidate Git tree for KEEP changes,
unreviewed namespace changes and stale file reviews. The frontend check uses
the locked TypeScript compiler to compare named KEEP declarations within
changed modules. Its scope includes exports, overload order and variable
binding kind.
The check also replays the checked-in per-declaration digests. To regenerate
them after an authorized source change, run
`node scripts/verify_lite_ui_declarations.mjs HEAD --write-evidence <file>`
from the same locked TypeScript environment.
[Declaration source evidence](inventory/r5-ui-declaration-source-evidence.json).

The source census replay uses Python 3.13.1 and the UI census uses TypeScript
5.6.3 from the frontend lock. The Python AST printer varies the formatting of
some generated f-string expressions across Python versions.

From the R5 development environment with frontend dependencies installed, use
`python -B scripts/run_lite_pinned_acceptance.py --list` to list the pinned
unittest scenarios. Run them with `--output-dir <new-directory>` and select a
class with `--suite TaskDeliveryScenarios` or a method with
`--scenario Class.method`. The source runner exercises the monorepo and
records the selected commands and reports. The installed My Board
scenario retains its separate opt-in fixture and runtime verification.

Build the Lite wheel from the candidate. Prepare the dependency wheelhouse
on a connected machine with the target Python version and platform. Run the
verifier from the checkout in an external environment with uv available.
It creates a fresh environment and verifies the runtime using only local
files and the locked hashes.

~~~sh
uv build --wheel --out-dir <artifact-directory>
uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file <runtime-requirements>
python -m pip download --require-hashes --only-binary=:all: --dest <wheelhouse> --requirement <runtime-requirements>
python -B scripts/verify_lite_offline_install.py --wheel <lite-wheel> --wheelhouse <wheelhouse> --output-dir <new-directory>
~~~

The two historical wheels used in the Task Validation and Lineage
comparisons can be reconstructed from the qualified Lite wheel in
`dist/` and the embedded frontend trees in Git. The reconstruction
was verified using Windows CPython 3.14.3 with zlib-ng. It checks all three
original archive digests and writes by SHA-256 under `dist/historical/`.
The strict verifier can resolve those archives by digest.
[Historical wheel checksums](inventory/evidence/historical-wheels/rebuild.json).

~~~sh
python -B scripts/rebuild_lite_historical_wheels.py threshold lineage
~~~

The inventory records declarations and registrations. Runtime test outcomes,
screenshot coverage and tool-by-tool migration evidence are tracked separately.
The pinned Community baseline includes tests of the retirement of Sprint
endpoints, graph nodes and UI stages. Preserve the capabilities present in the
pinned sources and record that upstream condition when evaluating Sprint.

The baseline preservation run uses the same UI source and the
[disposable server evidence](UI_PRESERVATION_REPORT.md). The two upstream
Python suites run from detached checkouts of these same commits.
