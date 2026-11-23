# Knowledge

Use `pulse_knowledge_search` with a board ID for canonical graph search.
An entity `scope`, such as `{"type":"spec","id":"spec-id"}`, searches its
effective resources. With only a query, search canonical digests in boards
you can access. Reuse the query, scope and limit with the returned cursor.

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
