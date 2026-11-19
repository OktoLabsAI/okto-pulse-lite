# Recovery

After a timeout, retry the identical write with its original request ID. For
a revision conflict, reread the current entity, compare its changes and
submit a new patch against the current revision. Keep repair operations
explicit and preserve the source record and audit history.

For an archived entity, read with `profile: "lifecycle"`. Use that
revision with `pulse_retire` to restore the Story or parent tree.

For an incompatible store, choose a fresh home. Back up SQLite before
maintenance. Stop Pulse Lite and use `storage backup --full` to include
graphs and files. Use `storage restore-copy` to verify the backup and
restore it to a new home.
