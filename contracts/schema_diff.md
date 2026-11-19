# MCP contract comparison

[The generated comparison](migration/baseline-schema-diffs.json) has one entry
for every operation in the 0.4.3 MCP transport. It records the registered
input and output schemas, the change authority, the corresponding Lite contract and
the old and new envelope field names. An absent baseline output schema is
recorded as `null`, matching the transport's explicit registration.

The [crosswalk](../MCP_TOOL_CROSSWALK.csv) identifies the target or preservation
obligation for each baseline MCP tool. The crosswalk includes source-level
references to named use cases and REST handlers that reference the same
symbols. The installed listener advertises the 19 paired schemas verbatim.
The comparison records envelope fields and the crosswalk tracks preservation
obligations. Field-level equivalence across every legacy caller remains a
release acceptance item. [Installed listener evidence](../inventory/lite-public-wheel-smoke.json).
