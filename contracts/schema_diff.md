# MCP contract comparison

[The generated comparison](migration/baseline-schema-diffs.json) has one entry
for every operation in the 0.4.3 MCP transport. It records the registered
input and output schemas, the change authority, the corresponding Lite contract and
the old and new envelope field names. An absent baseline output schema is
recorded as `null`, matching the transport's explicit registration.

The [crosswalk](../MCP_TOOL_CROSSWALK.csv) identifies the target or preservation
obligation for each baseline MCP tool. The crosswalk includes source-level
references to named use cases and REST handlers that reference the same
symbols. The `rest_verified_routes` field records explicit destinations
confirmed in installed OpenAPI, including actions whose REST and MCP
wrappers use different names. The installed listener advertises the 19
paired schemas verbatim.
The comparison records envelope fields and the crosswalk tracks preservation
obligations. Field-level equivalence across every legacy caller remains a
release acceptance item. [Installed listener evidence](../inventory/lite-public-wheel-smoke.json).

The installed audit matches all 290 legacy tools to the retained native
registry. The only native schema difference is the wording of three fields
in the Delivery report input. The audit lists the precise schema paths and
the legacy rows still missing a REST or UI route candidate.
[Installed crosswalk audit](../inventory/r5-installed-mcp-crosswalk.json).
