# Discovery

Use Stories, Ideations and Refinements. Keep source links. One actor can create, evaluate and revise. Return to Draft for material changes.

List Topics with `pulse_list`. Put Board ID at root, Topic ID in `patch`.

Use `projection: "native"` for Board lists with link and derivation filters.
Put a Story's Topic ID or a Refinement's Ideation ID in `filter.parent_id`.

```json
{"board_id":"board","kind":"story","request_id":"req","patch":{"title":"Retries","description":"Show retries","topic_id":"topic"}}
```

`pulse_discovery_save` also accepts `ideation` and `refinement`. Edits need `entity_id`. Get `expected_revision` from `pulse_next.transition_revision`. Stories can move from Draft to triage or ready.

Assess Refinement ambiguity in Review or Approved.

For `pulse_message_post` answers, use the question ID as `reply_to` and `expected_revision` from `pulse_read` (`profile: "questions"`).

Read an Ideation or Refinement's consolidated context with `pulse_read` and
`profile: "context"`. Use `context.profile: "summary"` for orientation or
`"detail"` for selected content. The default `"full"` includes native references.

Use `pulse_read` with `profile: "history"` to see ordered changes.
Page with integer `limit` and `offset`, and follow `next_offset`.
