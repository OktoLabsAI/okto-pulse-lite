# MCP context cost

Pulse Lite advertises 20 tools and eight guides. Guides are available on demand. Use the resource URI or the board-scoped `pulse_read` fallback.

## Catalog size

The table counts UTF-8 bytes in compact JSON for the schemas served by `tools/list`. It excludes the JSON-RPC envelope, tool descriptions and tool results. Bytes measure transport size. Model context depends on what the client loads and on its tokenizer.

| Payload | Before this cleanup | Current |
| --- | ---: | ---: |
| Input schemas | 212,178 B | 205,833 B |
| Output schemas | 625,060 B | 528,651 B |
| Total schemas | 837,238 B | 734,484 B |
| Body of all eight guides | 37,327 B | 39,637 B |

The largest output schemas are `pulse_read` and `pulse_list`. Guides can be fetched individually instead of loading the whole collection. The extra guide content includes tested Q&A and Mermaid requests and scoring anchors for Discovery.

## Keep a session focused

- Start with `pulse_next` on the relevant Spec, Task or Bug. Consult the matching guide when you need an example or rubric.
- In planning, use `validation_report.remaining_work` and `review_scope`. Read the details of the affected entities when those details determine a score or repair.
- In execution, use `next_work` and `work.reporting`. A progress write returns `next` with updated revisions and pending work.
- Use narrow filters and page sizes for discovery. Fetch complete entity details when reviewing the actual work or evidence.
- Reuse a guide already loaded at the same revision and checksum.

Measure token cost and call counts with the actual client and model when comparing workflows.

[Back to README](../README.md)
