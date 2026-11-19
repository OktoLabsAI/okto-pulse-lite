# Guideline custom metric definitions

[R5-A1](../PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md) A1-13 removes
custom metric authoring from the guideline workflow. A1-12 and A1-15
preserve the guideline catalog, revision and board binding workflows.
The revision editor and revision request now apply the restriction. This
checkpoint leaves import and board-level override authoring for separate
changes under A1-13.

| Surface | v0.4.3 contract | Required R5 delta |
| --- | --- | --- |
| Revision editor | `GuidelineRevisionEditor.tsx` builds custom metric cards and a revision patch through `semanticMetricEditorModel.ts`. | Legacy definitions show the key, ID, title, description, rubric, targets and passing threshold as read-only. Title, body, version selection and revision history use the original workflow. |
| REST | `POST /api/v1/boards/{board_id}/guidelines/{guideline_id}/revisions` accepts `GuidelineRevisionPatchRequest.metrics`. Omitted or null fields are unspecified. An explicit list, including an empty list, requests an edit. | The closed request accepts title, content and tags. Any supplied `metrics` field returns HTTP 400 with `validation_failed`. The revision response still carries existing metric definitions. [Measured OpenAPI diff](../inventory/r5-guideline-revision-schema-diff.json). |
| Domain and storage | `GuidelineRevisionPatch.metrics` and `SemanticGuidelineRevisionRow.metrics` carry versioned definitions and their digest. Bindings, evaluation results and waivers can refer to a revision. | The REST adapter invokes the native patch with the metric field unspecified. The planner carries existing definitions into the new revision. Existing rows, version checks and idempotency use the same persistence path. |
| Transfer | `GuidelinePolicyTransfer.tsx` and the v3 REST import/export envelope carry the complete historical revision, including `GuidelineExportMetricV3`. | Keep historical export. Determine compatibility for importing existing definitions and distinguish historical preservation from authoring a new definition. Cover validation and rejection without dropping data. |
| Operational guidance | The Help policy chapter and tools guide include the custom metric editing workflow. | Help describes historical metric definitions and keeps the original policy and metric topics. |

The revision checkpoint covers the editor, request validation, a title-only
edit on a legacy guideline and readback after reconnecting to SQLite.
The export schema and legacy metric key validation remain available for
history. Import and existing board-level threshold overrides still need
authoring restrictions and compatibility tests. Adoption and replay of
legacy configuration require special care because their digests include
the effective threshold map.
