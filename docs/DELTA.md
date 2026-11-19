# Pulse Lite R5 delta

The baseline is the two pinned upstream 0.4.3 tags in
[BASELINE_LOCK.md](../BASELINE_LOCK.md). The authorized deltas come from
[PLAN.md](../PLAN.md) and the generated [change matrix](../CHANGE_MATRIX.csv).

| Surface | Upstream | R5 evidence |
|---|---|---|
| Frontend | Community source and packaged assets | Baseline build and preservation captures in [UI_PRESERVATION_REPORT.md](../UI_PRESERVATION_REPORT.md). |
| MCP | 290 tools and 54 resources registered | Tool dispositions and proposed contracts in [MCP_TOOL_CROSSWALK.csv](../MCP_TOOL_CROSSWALK.csv) and [schema_diff.md](../contracts/schema_diff.md). |
| REST | Registered routes, request/response schemas and frontend references | [api_routes.csv](../inventory/api_routes.csv) and [baseline-openapi.json](../inventory/baseline-openapi.json). |
| Board policy | Typed settings and gate decision contracts | [GATE_MATRIX.csv](../GATE_MATRIX.csv) and source references. |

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
