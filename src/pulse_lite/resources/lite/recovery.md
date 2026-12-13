# Recovery

| What happened | What to do |
| --- | --- |
| Timeout or uncertain delivery of a write | Retry the identical request with the original `request_id`. |
| Revision conflict | Read the current entity or validation report, inspect the changes, and submit against the fresh revision with a new `request_id`. |

For an archived entity, read with `profile: "lifecycle"`. Use that
revision with `pulse_retire` to restore the Story or parent tree.

Restore only when explicitly authorized. Use the actual lifecycle revision.

```json pulse_retire
{"board_id":"board","entity_ref":{"type":"story","id":"story"},"request_id":"restore-story-1","expected_revision":4,"action":"restore"}
```

For an unavailable capability, report the specific prerequisite and affected
item. For a storage error, preserve the error code and request operator
recovery. Keep using MCP for Pulse operations. Recheck the target with
`pulse_next` after recovery and continue independent work when possible.
