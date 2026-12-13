# Knowledge

Use `pulse_knowledge_search` with `board_id` to search one board's canonical
graph. With only `query`, search published canonical digests across your
accessible boards. An entity `scope`, such as `{"type":"spec","id":"spec-id"}`,
searches its effective resources. Reuse the query, board, scope and limit with
the returned cursor.

Check existing decisions before proposing a conflicting design. Use a
scope for effective resources and verify the source IDs in the results.

```json pulse_knowledge_search
{"board_id":"board","query":"save feedback","limit":10}
```

## Explore graph relationships

Use `pulse_knowledge_cypher` after finding a source or when you need an explicit
join, property filter or count. Copy `board_id` and `source_ref.id` from a hit
whose `source_ref.type` is `kg_node`. Use board-scoped search without an entity
`scope` to find these IDs. A scoped resource ID is for `pulse_read` and does
not identify a graph node. The example uses a Decision hit.

```json pulse_knowledge_cypher
{
  "board_id": "<board-id>",
  "cypher": "MATCH (d:Decision)-[r]-(n) WHERE d.id = $id RETURN type(r) AS relation, labels(n) AS labels, n.id AS id, n.title AS title",
  "params": {"id": "<source_ref.id>"},
  "max_rows": 10
}
```

Use labels such as `Decision`, `Requirement` and `Entity`, or inspect an
existing node's neighbors with the example. Give each node an alias and write
each hop explicitly. Return the columns you need. The default is 25 rows,
with a maximum of 100. If `truncated` is true, narrow the query or page with
a stable key such as `n.id` and order by that key. `sanitized_fields` counts removed embedding values.

List Knowledge metadata with `pulse_list`, `entity_type: "resource"` and
`projection: "native"`. Set `filter.parent_type` and `filter.parent_id`.
Use `filter.mime_type` for an exact MIME match.

Read a Knowledge body with `pulse_read`, `target_type: "resource"` and
`profile: "knowledge"`. Pass the Knowledge ID as `target_id` and the
Ideation, Refinement, Spec or Card as `scope_ref`.

Keep each hit's source reference and revision. Use
`pulse_knowledge_propose` to submit a change with its source references.
Use `pulse_read` with target type `knowledge_proposal` and the returned
ID to inspect the pending update and its pinned sources.

For a durable correction, use verified source references from this board.
A proposal remains pending until accepted.

```json pulse_knowledge_propose
{"board_id":"board","request_id":"knowledge-1","scope_ref":{"type":"spec","id":"spec"},"proposal":{"title":"Save feedback","body":"Confirm only after persistence succeeds."},"source_refs":[{"type":"spec","id":"spec"}]}
```
