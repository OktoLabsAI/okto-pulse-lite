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

This records the preparatory state. File and contract changes enter this
report when the corresponding candidate build and tests are available.
