# Recovery

| What happened | What to do |
| --- | --- |
| Timeout or uncertain delivery of a write | Retry the identical request with the original `request_id`. |
| Revision conflict | Read the current entity or validation report, inspect the changes, and submit against the fresh revision with a new `request_id`. |

For an archived entity, read with `profile: "lifecycle"`. Use that
revision with `pulse_retire` to restore the Story or parent tree.

For an incompatible store, choose a fresh home. Back up SQLite before
maintenance. Stop Pulse Lite and use `storage backup --full` to include
graphs and files. Use `storage restore-copy` to verify the backup and
restore it to a new home.
