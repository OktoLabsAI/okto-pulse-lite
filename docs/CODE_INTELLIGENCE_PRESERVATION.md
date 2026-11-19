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

The fingerprint is a declared source observation. The investigation service
validates and persists claims under the Board and request, and lookup returns
the recorded observation and currentness. The service opens no repository.
The manifest entry count is part of the declared source state and appears in
the original Code Evidence panel. The native `SourceContextRoleCountsV2`
projection counts qualifying Evidence as current implementation, existing
scaffold, existing constraint or reference pattern.

Standalone repository lines-of-code and cyclomatic-complexity catalogs
are `NOT_IN_BASELINE` within the checked surfaces. A Git search of both
tags covered Core sources, Community REST and persistence, the frontend
and documentation. The route census found KG, readiness and local
telemetry metrics. The Code Evidence DTOs and investigation service carry
declared source observations and evidence counts. A70 remains open for
broader comparison of the native metrics and their original fixtures.

| Upstream access | R5 destination |
| --- | --- |
| `okto_pulse_start_code_investigation`, `okto_pulse_submit_code_investigation_receipt`, `okto_pulse_get_code_investigation_receipt` | Native REST under `/api/v1/boards/{board_id}`. Investigations start at `POST /code-investigations`, accept optional observations at `POST /code-investigations/{request_id}/receipts` and read persisted receipts at `GET /code-investigation-receipts/{receipt_id}`. |
| `okto_pulse_submit_code_evidence`, `okto_pulse_get_code_evidence`, `okto_pulse_link_code_evidence` | Native REST Code Evidence collection, details and Spec evidence links. |
| Spec and Card project structure | Native GET and PATCH `/api/v1/boards/{board_id}/specs/{spec_id}/project-structure` and GET `/api/v1/boards/{board_id}/cards/{card_id}/project-structure`. |
| `okto_pulse_append_research_decision`, `okto_pulse_list_research_decisions` | Native POST and GET `/api/v1/refinements/{refinement_id}/research-decisions`. The generic `okto_pulse_add_decision` maps separately to `pulse_decision_save`. |

The Code Evidence REST destinations accept `Authorization: Bearer <agent-key>`
for an active local agent assigned to the board. The selected operations cover
investigation and evidence submissions, scoped reads and creation of a Spec
evidence link. Requests without that header continue to use the local operator.
Agent submissions still enforce the original subject, revision and source
checks. An invalid key returns 401 and a board outside the agent's assignment
returns 404. The ten affected OpenAPI operation definitions match the tag.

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

A70–A74 still require broader metrics fixtures, project identification and
structure, Spec links and decision history. The route, tool and symbol
references are in the [addendum crosswalk](../inventory/r5-addendum-crosswalk.csv).
