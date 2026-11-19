# R5 acceptance report

This report tracks completion against [PLAN.md](PLAN.md). Evidence applies to
the exact upstream tags in [BASELINE_LOCK.md](BASELINE_LOCK.md). The R5
implementation and final acceptance run are pending.

| Scope | Evidence | Result |
|---|---|---|
| A01 | Both tag objects, commit IDs and tree hashes resolved from the upstream repositories | Pass |
| A02–A05 | Git file census, runtime MCP and REST inventories, TypeScript AST census, board settings and gate contract census, change matrix and crosswalk | Partial. Complete behavioral inventory and evidence of the applied delta remain pending. |
| A06–A32 | Build, upstream suites and preservation spec against the disposable Community baseline | Baseline evidence collected. Candidate verification pending. |
| A33–A40 | Single Python project and wheel, installed startup, SQLite, recovery | Pending |
| A41–A47 | Baseline MCP and REST schemas, 19 proposed inputs and outputs, crosswalk and schema diffs | Candidate bindings, final validation and concurrency evidence pending. |
| A48–A58 | Lifecycle, deterministic gates, independent progress, corrects and atomic reports | Pending |
| A59–A65 | Baseline screenshots and Playwright smoke | Candidate screenshots, visual comparison, persistence and wheel verification pending. |
| A66 | Inventory probes and test server explicitly use new directories | Baseline probes isolated. Verification of the final candidate remains pending. |
| A67–A68 | External installation, test evidence and preservation coverage | Pending |

The source change matrix and coverage file track DEFAULT KEEP. A row with
empty evidence records a pending verification. The stock baseline Vitest run
reported 3 failures and 3,102 passes. Baseline runtime introspection did not
execute any tool or open an application store.
