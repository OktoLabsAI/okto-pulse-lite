# Pulse Lite MCP contracts

The nineteen operation names and their responsibilities are specified in
[PLAN.md](PLAN.md).
Each operation has a Draft 2020-12 input and output schema under
[`contracts/migration`](contracts/migration). The generator derives shared
models from the captured 0.4.3 contracts and records the delta in
[the schema diff](contracts/schema_diff.md). The
[crosswalk](MCP_TOOL_CROSSWALK.csv) traces each baseline tool to its
replacement, retained application surface or authorized removal.

## Verified read operations

- `pulse_read` resolves a board-scoped entity or context and reads versioned
  operational guides. The paginated lineage profile uses the Core lineage
  query. The `dependencies` profile uses the application's lineage overlay
  as a single bounded snapshot and retains edge direction and identity.
- `pulse_list` uses the Core pagination surfaces for board work. Spec
  requirements, criteria, scenarios and decisions require a parent Spec and
  return pages in persisted order. A cursor for a changed collection produces
  a conflict. Project resource pages require a parent entity, use the
  Knowledge Workspace projection and retain provenance and relevance links.

The MCP adapter validates the request before opening a unit of work. It
resolves the credential for the requested board on every HTTP call and
returns structured tool errors for invalid requests, access denials and
changed cursors. Model and transport evidence is in
[`test_lite_mcp_host.py`](tests/test_lite_mcp_host.py) and
[`test_lineage_dependency_graph.py`](tests/test_lineage_dependency_graph.py).

## Spec precedence

`pulse_relation_save` can add and remove a `precedes` edge between Specs in
the same board. Send the prerequisite as `source` and the dependent Spec as
`target`. Read the dependent Spec with `pulse_read` to obtain its `revision`
and `result.edition`. Send those values as `expected_revision` and
`expected_edition`. Removal requires an audit reason. The result returns the
native relation ID and the dependent Spec's new revision.

Use the same `request_id` with the same arguments to retry an add or remove.
The ledger scopes receipts by board, actor and operation. Native authorization
and conflict checks cover both endpoints. The integration test checks replay,
conflicting arguments, concurrent writers, graph direction and tombstones in
SQLite. See [the persistence test](tests/test_skm_spec_dependency_persistence.py).

The wheel ships all 38 schema files. The active listener serves the baseline
catalog during the migration. The
[acceptance report](ACCEPTANCE_REPORT.md) tracks the remaining integration
and operational validation.
