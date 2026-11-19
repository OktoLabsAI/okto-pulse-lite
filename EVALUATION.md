# R5 evaluation

The installed Pulse Lite listener publishes 19 tools and eight guides.
The smoke measured exact names and schema definitions and authenticated
a project read before restart, after restart and after restoring a backup.
[Installed wheel evidence](inventory/lite-public-wheel-smoke.json).

| Measured registry | Upstream 0.4.3 | Pulse Lite |
|---|---:|---:|
| Tools | 290 | 19 |
| Resources | 54 | 8 |
| Input schema JSON bytes | 183,303 | 195,615 |

The schema size measurement uses compact UTF-8 JSON, sorted by tool and
property name, with the tool name mapped to its input schema. The 19-tool
catalog has about 6.7% more input schema bytes. The metric excludes output
definitions, tool descriptions, instructions and model tokenization.
[Upstream input schemas](inventory/baseline-mcp-schemas.json).
[Lite contracts](contracts/migration).

The baseline and R02 candidate each passed 16 targeted Playwright cases.
The upstream frontend suite reported 3,102 passes and three failures.
[Baseline evidence](BASELINE_LOCK.md).
[UI evidence](UI_PRESERVATION_REPORT.md).

Tool calls, token cost, model completion, guidance correctness, latency and
error rate remain pending for the three local model scenarios in the plan.
