# Recovery

After a timeout, retry the identical write with its original request ID. For
a revision conflict, reread the current entity, compare its changes and
submit a new patch against the current revision. Keep repair operations
explicit and preserve the source record and audit history.

For an archived entity, read with `profile: "lifecycle"`. Use that
revision with `pulse_retire` to restore the Story or parent tree.

For an incompatible store, select a fresh Pulse Lite home for new work.
Keep the source directory intact. Use the local storage backup command to
capture a verified SQLite snapshot before maintenance. The native graph and
file stores have separate recovery surfaces.
