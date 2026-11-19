# Guideline custom metric definitions

[R5-A1](../PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md) A1-13 removes
custom metric authoring from the guideline workflow. A1-12 and A1-15
preserve the guideline catalog, revision and board binding workflows.
The implementation and compatibility tests are pending.

| Surface | v0.4.3 contract | Required R5 delta |
| --- | --- | --- |
| Revision editor | `GuidelineRevisionEditor.tsx` builds custom metric cards and a revision patch through `semanticMetricEditorModel.ts`. | Remove metric definition controls and leave the original title, content, tags and revision workflow. |
| REST | `POST /api/v1/boards/{board_id}/guidelines/{guideline_id}/revisions` accepts `GuidelineRevisionPatchRequest.metrics`. Omitted or null fields are unspecified. An explicit list, including an empty list, requests an edit. | Omit metric definition from the active authoring schema. Reject a supplied definition or replacement explicitly. Preserve title, content and tags with the original expected revision and idempotency behavior. |
| Domain and storage | `GuidelineRevisionPatch.metrics` and `SemanticGuidelineRevisionRow.metrics` carry versioned definitions and their digest. Bindings, evaluation results and waivers can refer to a revision. | Preserve stored definitions and dependent history. An unrelated partial patch must retain legacy metadata. Preserve applicable evaluation and audit paths for existing data. |
| Transfer | `GuidelinePolicyTransfer.tsx` and the v3 REST import/export envelope carry the complete historical revision, including `GuidelineExportMetricV3`. | Keep historical export. Determine compatibility for importing existing definitions and distinguish historical preservation from authoring a new definition. Cover validation and rejection without dropping data. |
| Operational guidance | The Help policy chapter and tools guide include the custom metric editing workflow. | Update the authoring instructions and preserve the original Help entry point and historical explanations. |

The revision endpoint, transfer path and shared metric validation need
separate tests. The acceptance must cover absence of the editor controls,
the authoring request schema, an existing guideline edited through a
partial patch, rollback of an invalid request and readback of historical
metrics after restart. Existing confidence, Code Evidence and Delivery
metrics remain under their original contracts.
