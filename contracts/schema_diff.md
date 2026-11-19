# MCP contract comparison

[The generated comparison](migration/baseline-schema-diffs.json) has one entry
for every operation in the 0.4.3 MCP transport. It records the registered
input and output schemas, the change authority, the proposed Lite contract and
the old and new envelope field names. An absent baseline output schema is
recorded as `null`, matching the transport's explicit registration.

The [crosswalk](../MCP_TOOL_CROSSWALK.csv) identifies the target or preservation
obligation for each baseline MCP tool. The crosswalk includes source-level
references to named use cases and REST handlers that reference the same
symbols. Actual service delegation and
field-level equivalence still require an implementation and acceptance tests.
The JSON Schema 2020-12 documents under [migration](migration) are the proposed
Lite wire contracts for that work.
