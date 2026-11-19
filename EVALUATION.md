# R5 evaluation

The evaluation targets the workflow behavior in [PLAN.md](PLAN.md). At this
checkpoint the rebuilt distribution still serves the original MCP catalog.
The three local model scenarios depend on the final Lite tool bindings and
gates, so comparative model measurements remain pending.

The upstream baseline registered 290 tools and 54 resources. The exact
transplant matched those counts and returned byte-equal HTML and equivalent
OpenAPI. The baseline and R02 candidate each passed 16 targeted Playwright
cases. The original frontend suite reported 3,102 Vitest passes and 3 failures.
See [baseline evidence](BASELINE_LOCK.md) and
[UI evidence](UI_PRESERVATION_REPORT.md).

Tool calls, token cost, model completion, guidance correctness, latency and
error rate need paired runs against the same fixture before they can support
a conclusion about the Lite workflow.
