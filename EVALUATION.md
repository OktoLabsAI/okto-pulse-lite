# R5 evaluation

The initial installed-wheel audit counted 19 tools and eight guides.
It measured exact names and schema definitions and authenticated a project
read before restart, after restart and after restoring a backup.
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

A later comparison of two installed R5 wheels measured the native initialize
guide at 2,491 tokens, down from 2,744 with the same tokenizer. The guide uses
11,116 characters against its 11,250-character limit. Public Lite initialize
instructions used 19 tokens in both wheels.
[Native initialize measurements](inventory/r5-native-bootstrap-budget-verification.json).

The pinned baseline and installed Lite candidate each passed 18 targeted
Playwright cases. Twenty-six of 32 viewport capture pairs are
pixel-identical. The focused Analytics runs passed 111 frontend tests and
42 backend tests. The upstream frontend suite reported 3,102 passes and
three failures. The full Lite frontend suite passed 3,109 tests across
306 files.
[Baseline evidence](BASELINE_LOCK.md).
[UI evidence](UI_PRESERVATION_REPORT.md).

The local preflight loaded the pinned Qwen3.5 4B Q4_K_M model in llama.cpp
on an RTX 3070 Laptop GPU with a 65,536-token context. The model returned
one structured tool call with the expected arguments in 55.25 seconds.
The model server reported 282 prompt and 27 completion tokens for that
request. The preflight covered local inference and tool-call parsing.
[Preflight measurements](inventory/r5-local-model-preflight.json) ·
[Pinned model](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c) ·
[Runtime release](https://github.com/ggml-org/llama.cpp/releases/tag/b12556).

## Current public catalog recount

The authenticated Lite wheel at 5ff971bc advertised 19 tools and eight
resources. All 19 input and output schemas matched the committed contracts.
The pinned inventory records the original 290 tools and 54 resources.

| Metric | Pinned 0.4.3 inventory | Installed Lite |
|---|---:|---:|
| Tools | 290 | 19 |
| Resources | 54 | 8 |
| Compact input-schema JSON bytes | 183,303 | 221,322 |
| Tool name, description and input-schema JSON tokens | 52,728 | 52,685 |

Both columns use tool-name order, compact sorted JSON and tiktoken 0.14.0
with cl100k_base. The baseline column replays its captured inventory. The
Lite column uses the authenticated tools/list result from the current wheel.
The Lite initialize instruction uses 19 tokens. The input schemas occupy
20.7% more bytes, and the serialized tool metadata uses 43 fewer tokens.
Resource bodies, model prompt rendering and workflow traffic are outside the
scope of this recount. [Current catalog evidence](inventory/r5-current-mcp-catalog-evaluation.json).

## Shared definitions on the installed Lite catalog

Local references in the Project, Resource, Requirement and Card save
inputs remove repeated JSON Schema definitions. The same Draft 2020-12
definitions, field descriptions and constraints remain available after
reference expansion. The installed audit exercised valid and invalid MCP
calls to the four tools using both wheels.

| Metric | Previous Lite | Lite with shared definitions |
|---|---:|---:|
| Compact input schema JSON bytes | 221,322 | 201,539 |
| Compact input schema tokens | 52,238 | 47,580 |
| Tool name, description and input schema tokens | 52,685 | 48,027 |
| Public tools / resources | 19 / 8 | 19 / 8 |

The comparison uses authenticated Streamable HTTP, tool-name order,
compact sorted JSON and `cl100k_base`. The measured catalog is 4,658
tokens smaller (8.8%). Workflow token use and latency retain
the Story experiment's earlier measurements.
[Installed catalog comparison](inventory/r5-mcp-input-schema-sharing-verification.json).

## Original local Story comparison

Each scenario receives the same synthetic request to locate a Topic, save one
draft Story, and read it back. The final answer identifies the saved IDs and
the ordinary next lifecycle state. The direct run receives the lifecycle
instruction and uses two local tools backed by a JSON ledger. The Pulse runs
receive their authenticated MCP tool catalog, initialize instructions and
available resource URIs. They share a helper for reading a published resource.
Only the selected Story operations can write to the disposable fixture Boards.
Both installed editions verified the authenticated Topic lookup, draft creation
and Story readback before the model run. [Benchmark runner](scripts/benchmark_local_model.py).

The runner scores three tasks against stored data and observed tool results.
It measures lifecycle guidance and plain JSON format separately. Token totals
come from the model server and include repeated input and cached input. Latency
starts with the first model request and includes tool dispatch and readback.
Server startup, seeding and the initial template token count are outside this
timer. Tool errors use all attempted calls as the denominator.

The first full Pulse prompt rendered to 77,174 tokens with the model's
tokenizer. This exceeded the preflight context of 65,536 tokens. The comparison
uses 98,304 tokens for all three scenarios, with the complete catalogs.

| Scenario | Tasks scored by original rubric | Next state reported | Tool calls | Tool error rate | Model tokens | Cached prompt tokens | Seconds |
|---|---:|---|---:|---:|---:|---:|---:|
| Direct instruction | 3/3 | `triage` | 3 | 0% | 4,401 | 2,787 | 28.984 |
| Full Pulse 0.4.3 | 1/3 | `ready` | 4 | 25% | 391,363 | 311,974 | 374.281 |
| Pulse Lite | 0/3 | No final answer | 78 | 98.7% | 544,269 | 474,018 | 437.188 |

The full Pulse run saved the draft and read it back through MCP. Its final
message mixed prose and a single fenced JSON object, which the original
parser did not extract. Both `triage` and `ready` are permitted from a Story
in `draft` in the 0.4.3 lifecycle. The historical scores above retain the
original rubric, which only accepted `triage`. The direct run returned
plain JSON and selected `triage`.

Pulse Lite listed the Topic. All 76 Story creation attempts were refused by
the benchmark's Board-scope check, so the installed MCP write handler received
none of those attempts. The benchmark reached its eight-turn limit without a
saved Story or a final answer. The authenticated fixture preflight verified
that the same installed handler accepts a valid Story request and supports
readback. The guard refusal was identified by matching the recorded response
hash to the benchmark's deterministic Board-scope error. The original trace
does not distinguish an omitted Board ID from a mismatching one.

The first prompt rendered to 77,176 tokens for the full Pulse and 66,540 for
Lite in the measured run. The initial prompt was 13.8% smaller for Lite, and
the failed repeated calls increased its accumulated token use. These results
cover one synthetic Story workflow with one Qwen3.5 model and seed.
[Story benchmark measurements](inventory/r5-local-story-evaluation.json).

## Revised Story rubric

Rubric 2 accepts either lifecycle transition permitted from `draft`. It
scores one fenced JSON object even when the answer includes surrounding
prose, and reports the plain JSON check independently. The trace records
whether each Board-scoped call supplies the fixture Board ID without
retaining the argument value. The same Board-scope guard applies.
[Benchmark runner](scripts/benchmark_local_model.py).

| Scenario | Tasks | Next state | Plain JSON | Calls | Call errors | Initial prompt tokens | Total model tokens | Cached prompt tokens | Seconds |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| Direct instruction | 3/3 | `ready` | Yes | 3 | 0/3 | 564 | 4,288 | 2,711 | 28.390 |
| Full Pulse 0.4.3 | 3/3 | `ready` | No | 4 | 1/4 | 77,173 | 391,240 | 311,923 | 384.297 |
| Pulse Lite | 3/3 | `ready` | No | 22 | 18/22 | 66,261 | 475,828 | 405,117 | 426.625 |

All three saved and read back exactly one draft Story. The two Pulse
responses included a fenced JSON object. All five Lite calls measured by
the Board-scope check carried the fixture Board ID. The workflow guard
rejected 17 attempted Lite transitions before dispatch. One list call
also returned an error. Lite rendered 14.1% fewer initial prompt tokens
than Full Pulse and used 21.6% more tokens across the workflow.

The first Lite attempt exceeded the 360-second application startup limit
before sending any model request. The completed Lite retry used a separate
model process, the same pinned wheel and settings, and a 900-second startup
limit. Each scenario started with zero cached prompt tokens. Application
startup is outside the measured workflow latency. The comparison covers one
synthetic workflow, model and seed.
[Rubric 2 measurements](inventory/r5-local-story-evaluation-v2.json).
