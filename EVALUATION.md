# R5 evaluation

The installed Pulse Lite listener publishes 19 tools and eight guides.
The smoke measured exact names and schema definitions and authenticated
a project read before restart, after restart and after restoring a backup.
[Installed wheel evidence](inventory/lite-ancestry-wheel-verification.json).

| Measured registry | Upstream 0.4.3 | Pulse Lite |
|---|---:|---:|
| Tools | 290 | 19 |
| Resources | 54 | 8 |
| Input schema JSON bytes | 183,303 | 195,071 |
| Tool name, description and input schema tokens | 50,842 | 48,218 |
| Initialize instruction tokens | 2,744 | 19 |
| Combined catalog and instruction tokens | 53,586 | 48,237 |

The schema size measurement uses compact UTF-8 JSON, sorted by tool and
property name, with the tool name mapped to its input schema. The 19-tool
catalog has about 6.4% more input schema bytes. The metric excludes output
definitions, tool descriptions, instructions and model tokenization.
[Upstream input schemas](inventory/baseline-mcp-schemas.json).
[Lite contracts](contracts/migration).

The catalog token measurements use FastMCP `initialize` and `tools/list`
on the installed distributions and `tiktoken` 0.14.0 with `cl100k_base`.
They encode the tool names and descriptions plus compact input schema JSON.
The combined catalog and instructions take 10.0% fewer tokens. Output
schemas, resource contents and workflow traffic are outside this measurement.

The pinned baseline and installed Lite candidate each passed 18 targeted
Playwright cases. Twenty-six of 32 viewport capture pairs are
pixel-identical. The focused Analytics runs passed 111 frontend tests and
42 backend tests. The upstream frontend suite reported 3,102 passes and
three failures. The full Lite frontend suite passed 3,109 tests across
306 files.
[Baseline evidence](BASELINE_LOCK.md).
[UI evidence](UI_PRESERVATION_REPORT.md).

Tool calls, token cost, model completion, guidance correctness, latency and
error rate remain pending for the three local model scenarios in the plan.
The local preflight loaded the pinned Qwen3.5 4B Q4_K_M model in llama.cpp
on an RTX 3070 Laptop GPU with a 65,536-token context. The model returned
one structured tool call with the expected arguments in 55.25 seconds.
The model server reported 282 prompt and 27 completion tokens for that
request. The preflight covered local inference and tool-call parsing.
[Preflight measurements](inventory/r5-local-model-preflight.json) ·
[Pinned model](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c) ·
[Runtime release](https://github.com/ggml-org/llama.cpp/releases/tag/b12556).
