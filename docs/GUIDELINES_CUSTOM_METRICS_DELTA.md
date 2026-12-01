# Guideline custom metric definitions

[R5-A1](../PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md) A1-13 removes
custom metric authoring from the guideline workflow. A1-12 and A1-15
preserve the guideline catalog, revision and board binding workflows.
The revision editor, revision request, v3 import and board configuration
workflow apply the restriction.

| Surface | v0.4.3 contract | Required R5 delta |
| --- | --- | --- |
| Revision editor | `GuidelineRevisionEditor.tsx` builds custom metric cards and a revision patch through `semanticMetricEditorModel.ts`. | Legacy definitions show the key, ID, title, description, rubric, targets and passing threshold as read-only. Title, body, version selection and revision history use the original workflow. |
| REST | `POST /api/v1/boards/{board_id}/guidelines/{guideline_id}/revisions` accepts `GuidelineRevisionPatchRequest.metrics`. Omitted or null fields are unspecified. An explicit list, including an empty list, requests an edit. | The closed request accepts title, content and tags. Any supplied `metrics` field returns HTTP 400 with `validation_failed`. The revision response still carries existing metric definitions. [Measured OpenAPI diff](../inventory/r5-guideline-revision-schema-diff.json). |
| Domain and storage | `GuidelineRevisionPatch.metrics` and `SemanticGuidelineRevisionRow.metrics` carry versioned definitions and their digest. Bindings, evaluation results and waivers can refer to a revision. | The REST adapter invokes the native patch with the metric field unspecified. The planner carries existing definitions into the new revision. Existing rows, version checks and idempotency use the same persistence path. |
| Transfer | `GuidelinePolicyTransfer.tsx` and the v3 REST import/export envelope carry the complete historical revision, including `GuidelineExportMetricV3`. | The v3 import request accepts an empty metrics array for each revision. A package with definitions returns HTTP 400 before opening the unit of work. The export carries the full history and definitions for audit. [Measured OpenAPI diff](../inventory/r5-guideline-import-schema-diff.json). |
| Board impact preview | `GuidelineImpactDialog.tsx` lets an operator override each metric threshold. The preview request accepts the override map. | The dialog shows read-only effective thresholds and preserves the enforcement and minimum confidence controls. Any override field in the REST preview request returns HTTP 400. The response still contains the sealed effective map. [Measured OpenAPI diff](../inventory/r5-guideline-impact-schema-diff.json). |
| Adoption and project save | An impact receipt seals the proposed thresholds with the revision, binding and impact digests. | REST adoption and Lite MCP project save inherit compatible overrides from an active binding. An old unconsumed receipt that would change these values conflicts. The committed result of an earlier adoption remains replayable. |
| Operational guidance | The Help policy chapter and tools guide include the custom metric editing workflow. | Help describes historical metric definitions and keeps the original policy and metric topics. |

Import validates every selected file before the first request. The server
validates the entire v3 request before either dry-run or commit. An import
of text under an existing guideline ID appends a revision and carries the
local head's metric definitions forward. The original revision and digest
remain available through export. Legacy metric-bearing packages remain
readable as exports and require a context-only package for the active
import workflow.

Native tests exercised mixed-package rejection, an effect-free dry-run,
publication, and readback of unchanged historical definitions after
reconnecting to SQLite.

Existing board overrides carry forward when the same key exists in the
target revision. An override for a removed metric remains in the old
binding and its receipts. New bindings use revision defaults. Preview and
adoption continue to seal enforcement, confidence and the effective
threshold map in their digests.

## Acceptance evidence

**A90 passed.** The tagged and Lite installations completed 38 HTTP
checks using disposable stores. Lite returned the typed HTTP 400 response
for all eight metric authoring requests. Text revisions, native confidence
controls, dry-run and revision history worked across restart. The tagged
control authored and exported a metric and previewed a threshold of 76.
The same review passed 53 frontend and 116 Community tests and the
TypeScript check. It records the SHA-256 of each installed wheel and the
raw HTTP observations.
[Paired installed and source evidence](../inventory/r5-guideline-metric-file-deltas.json).

**A89 passed.** The acceptance register links the preserved catalog,
revision, scope, binding and precedence checks. The paired schema review
covers the retained fields across REST and MCP. The installed semantic
review exercises frozen guideline authority and assessment writes in
Refinement and Spec Review. Its scope is recorded separately from the
aggregate gate criteria.
[Acceptance register](../inventory/acceptance-cases.csv) ·
[Field parity](../inventory/r5-guideline-field-parity.json) ·
[Installed review admission](../inventory/r5-guideline-review-admission-verification.json).
