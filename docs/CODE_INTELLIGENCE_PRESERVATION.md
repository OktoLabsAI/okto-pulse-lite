# Code intelligence preservation

[R5-A1](../PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md) items A1-01–A1-04
track code fingerprint, code observations, project structure and decisions
against the pinned [Core and Community 0.4.3 tags](../BASELINE_LOCK.md).

| Baseline model | Fields and scope | Storage and consumer |
| --- | --- | --- |
| `ObservedWorkspaceStateRef`, `CodeInvestigationReceiptSubmission` | Board and investigation request, declared source identity digest and revision, `workspace_state_id`, dirty flag, algorithm, manifest digest, manifest entry count, observation time and reproducibility claim | `code_investigation_receipts`, scoped details in Code Evidence and Receipt Detail |
| `CodeEvidenceSelectorInput`, `CodeEvidenceSubmission` | Typed selector, optional relative path, language, symbol/signature and paired line bounds. Cited content carries source hashes and an investigation receipt. | `code_evidence`, `code_evidence_spec_links` and disposition rows. Code Evidence panel and Spec evidence views. |
| `ProjectStructureNode` | Stable node and parent IDs, name, position, kind, classification, state, status, interpretation limit, Task/Test references and Evidence IDs | Native nullable `Spec.project_structure` JSON and revisioned mutation receipts. Spec structure tab and Card projection. |
| `ResearchDecisionEntry` | Immutable ledger entry, predecessor ID, Board, Refinement and version, authored content, creator and creation time | Research decision ledger and Refinement decisions UI. Supersession appends a new entry. |
| `ResearchDecisionDerivation`, `Decision`, `CodeEvidenceSpecLink` | Frozen decision references from the Refinement version used for derivation, Spec decision rationale and alternatives, predecessor ID, evidence relationship and evidence payload digest | `research_decision_derivations`, the Spec structured decisions, and `code_evidence_spec_links`. Spec Decisions and Code Evidence Matrix. |

The fingerprint is a declared source observation. The investigation service
validates and persists claims under the Board and request, and lookup returns
the recorded observation and currentness. The service opens no repository.
The manifest entry count is declared by the agent and appears in the
original Code Evidence panel. Core
[`active_source_context_role_counts_v2`](../src/core/domain/code_traceability.py)
increments the counter for each active, scoped record according to its role.
The roles are current implementation, existing scaffold, existing constraint
and reference pattern. The total is their sum. The count outside current
implementation is the sum of the three contextual roles. The original
five-record fixture gives one per role, a total of four and three contextual
records. The fifth record is revoked and excluded.

Standalone repository lines-of-code and cyclomatic-complexity catalogs
are `NOT_IN_BASELINE` within the checked surfaces. A Git search of both
tags covered Core sources, Community REST and persistence, the frontend
and documentation. The route census found KG, readiness and local
telemetry metrics. The Code Evidence DTOs and investigation service carry
declared source observations and evidence counts. The 32 original metric
and projection cases passed on the pinned Core and on Lite with relocated
imports. They cover inactive records, profile-stable counts, empty scope and
the original currentness rules. [Pinned fixtures and checksums](../inventory/r5-brownfield-decision-verification.json).

| Upstream access | R5 destination |
| --- | --- |
| `okto_pulse_start_code_investigation`, `okto_pulse_submit_code_investigation_receipt`, `okto_pulse_get_code_investigation_receipt` | Native REST under `/api/v1/boards/{board_id}`. Investigations start at `POST /code-investigations`, accept optional observations at `POST /code-investigations/{request_id}/receipts` and read persisted receipts at `GET /code-investigation-receipts/{receipt_id}`. |
| `okto_pulse_submit_code_evidence`, `okto_pulse_get_code_evidence`, `okto_pulse_link_code_evidence` | Native REST Code Evidence collection, details and Spec evidence links. |
| Spec and Card project structure | Native GET and PATCH `/api/v1/boards/{board_id}/specs/{spec_id}/project-structure` and GET `/api/v1/boards/{board_id}/cards/{card_id}/project-structure`. |
| `okto_pulse_append_research_decision`, `okto_pulse_list_research_decisions` | Native POST and GET `/api/v1/refinements/{refinement_id}/research-decisions`. The generic `okto_pulse_add_decision` maps separately to `pulse_decision_save`. |
| Code Evidence links to structured decisions | Native POST `/api/v1/boards/{board_id}/specs/{spec_id}/code-evidence-links` and GET the board's `code-traceability-projection` using the current Spec version. |

REST research decisions accept the native cursor and explicit Refinement
version fence. REST Spec derivation accepts the native resource selectors
and preserves the governed Knowledge receipt.
[Planning and derivation evidence](../inventory/r5-planning-derivation-field-parity.json).

The Code Evidence REST destinations accept `Authorization: Bearer <agent-key>`
for an active local agent assigned to the board. The selected operations cover
investigation and evidence submissions, scoped reads and creation of a Spec
evidence link. Requests without that header continue to use the local operator.
Agent submissions still enforce the original subject, revision and source
checks. An invalid key returns 401 and a board outside the agent's assignment
returns 404. The ten affected OpenAPI operation definitions match the tag.

The optional Implementation Target `resolution-receipts` and
`execution-receipts` REST routes use the same local agent keys and verify
Board assignment within the request transaction. The original scope,
receipt provenance and version checks apply. The installed replay
confirmed one audit event per persisted record and exact retry after
restart. The public MCP catalog has 19 tools.
[Assigned-agent receipt evidence](../inventory/r5-target-receipt-rest-admission.json).

The field crosswalk covers the 17 retained investigation, evidence and
implementation-target operations. Evidence writes and supersession put
selector fields under `selector`. Implementation-target writes take those
fields on the request body, and the evidence list filters by `status`.
[Code Traceability field evidence](../inventory/r5-code-traceability-field-parity.json).

The first baseline run used isolated stores. The 78 Core cases cover the
code traceability contracts, Project Structure model and research decisions.
The 50 Community cases cover Code Evidence REST and storage, Project
Structure writes and research decision transport. See the
[suite names and hashes](../inventory/r5-addendum-baseline-tests.json).

The R5 checkout passed 51 focused cases, including a new REST regression for
active and inactive credentials, board assignment and local operator access.
The source-acquisition boundary inspection covers the relocated adapter.

A69 passed using the same synthetic committed Git fixture on both runtimes.
The tagged runtime wrote through the original MCP tools. The installed wheel
wrote through REST and returned the same projection to the enrolled agent
and the local operator. The two persisted observations matched on the
declared revision, source identity, SHA-256 manifest and file digests,
manifest count, receipt currentness and native counts by source role.
Playwright opened the original Code Evidence and receipt panels on both
runtimes. [Runtime evidence](../inventory/r5-code-evidence-verification.json).

| Runtime | Code Evidence | Investigation receipt |
| --- | --- | --- |
| 0.4.3 | [Baseline panel](../output/playwright/r5-code-evidence/baseline/refinement-code-evidence.png) | [Baseline receipt](../output/playwright/r5-code-evidence/baseline/investigation-receipt.png) |
| R5 | [Installed panel](../output/playwright/r5-code-evidence/candidate/refinement-code-evidence.png) | [Installed receipt](../output/playwright/r5-code-evidence/candidate/investigation-receipt.png) |

Both runtimes reopened the same disposable stores after process shutdown.
The board, opaque source reference and declared source identity still resolved
to the same Refinement and file. The derived Spec retained the frozen
brownfield context, the evidence link that motivates its structured decision,
and the typed folder and file nodes. The Task projection returned the file
as its direct reference and the folder as context. A repeated tree batch
returned the original revision. The mounted tree displayed both the Task
and the Code Evidence references.

The Refinement research ledger preserved its immutable predecessor and
current head across retries and restart. A stale predecessor write failed.
The derived Spec retained the frozen reference to that head in SQLite.
The Spec Decisions tab showed the rationale, alternative and superseded
decision ID. The separate architecture classification review suite passed
20 cases on the tag and 20 on the Lite checkout.
[Brownfield and decision evidence](../inventory/r5-brownfield-decision-verification.json).

The current wheel reproduced the 32 original Core cases outside the
checkout. Each of the three fixture files matched the pinned bytes after
the Core import relocation. Eight further installed tests covered native
source-context projection, Project Structure persistence and revision
checks, and immutable research decision replay and supersession.
[Current installed code intelligence results](../inventory/r5-current-installed-code-intelligence.json).

The Board's `receipt_content` policy controls new Code Evidence writes.
`metadata_only` rejects excerpt-bearing submissions and supersessions.
Evidence without an excerpt can use the existing receipt. A new declared
revision of the same source can use a receipt with the reduced capability
set. Previously saved excerpts remain available in the detail projection.
The retained Core reports a conflict when the capability declaration changes
for the same source revision and selector scope.
[REST and SQLite evidence](../inventory/r5-board-traceability-mode-verification.json#receipt_content_policy_verification).

| Runtime | Project structure | Research history | Spec decision |
| --- | --- | --- | --- |
| 0.4.3 | [Structure with references](../output/playwright/r5-brownfield/baseline/brownfield-project-structure.png) | [Immutable revisions](../output/playwright/r5-brownfield/baseline/research-decision-history.png) | [Predecessor and rationale](../output/playwright/r5-brownfield/baseline/spec-decision-supersedence.png) |
| R5 | [Structure with references](../output/playwright/r5-brownfield/candidate/brownfield-project-structure.png) | [Immutable revisions](../output/playwright/r5-brownfield/candidate/research-decision-history.png) | [Predecessor and rationale](../output/playwright/r5-brownfield/candidate/spec-decision-supersedence.png) |

The route, tool and symbol references are in the
[addendum crosswalk](../inventory/r5-addendum-crosswalk.csv).
