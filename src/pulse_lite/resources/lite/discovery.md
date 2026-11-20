# Discovery

Capture needs in Stories, explore in Ideation and resolve in Refinement. Keep source links. One actor can create, evaluate and revise. Return to Draft for material changes.

Use `pulse_list` for Topics. In `pulse_discovery_save`, put Board ID at root and Topic ID in `patch`.

```json
{"board_id":"board","kind":"story","request_id":"req","patch":{"title":"Retries","description":"Show retries","topic_id":"topic"}}
```

Also use `ideation` and `refinement`. Edits need `entity_id`. For edits and transitions, take `expected_revision` from `pulse_next.transition_revision`. Draft can go to triage or ready.

For Q&A, use `pulse_message_post`. Answers use the question ID as `reply_to` and `expected_revision` from `pulse_read` (`profile: "questions"`).
