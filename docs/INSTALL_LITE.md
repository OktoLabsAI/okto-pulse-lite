# Install and run Pulse Lite

Build from the repository root with Python 3.11 or later, uv, and Node.js.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run verify:frontend-dist
uv build --wheel
```

Install the resulting `okto_pulse_lite-*.whl` using your Python package
manager. The wheel contains Core, the local adapters and the packaged
frontend. Only the build uses Node.js.

```sh
pulse-lite serve --home /path/to/new/pulse-lite-home
```

`serve` starts the API and UI on loopback port 8100 and MCP on loopback port
8101 in the same process. An empty home initializes on first startup. With
no `--home` or `DATA_DIR`, the default is `~/.pulse-lite`. Use
`pulse-lite init --home /path/to/new/pulse-lite-home` for offline initialization.

Pulse Lite records which SQLite, graph, upload and metrics paths belong to
its home. An existing unmarked store is refused before initialization.
The original `~/.okto-pulse` remains available to its original installation.

To capture a verified SQLite recovery snapshot, supply an existing private
directory and a new snapshot ID.

```sh
pulse-lite storage backup --home /path/to/pulse-lite-home --output /path/to/backups --snapshot-id before-upgrade
```

This command captures SQLite together with its committed WAL state. Stop Pulse
Lite and add `--full` to include the native graph, uploaded files and the rest
of the data home. Use a private output directory outside both product data
homes. The full backup contains configuration and may include credentials.

A full backup includes a `home/` directory and a checksum manifest. Keep the
printed manifest SHA-256 alongside your recovery records. Restore a verified
full backup into a new directory, then serve that directory.

```sh
pulse-lite storage restore-copy --snapshot /path/to/backups/before-upgrade --output-home /path/to/restored-home
pulse-lite serve --home /path/to/restored-home
```

The restore verifies the captured files and updates attachment paths in the
copied SQLite database. For a home with custom storage locations, use the
same relative layout recorded in its store marker.

The SQLite conversion command accepts only supported source schemas and
creates a new database file for each step. For a schema at version 405, run
405 → 406, 406 → 407, 407 → 408, 408 → 409, 409 → 410 and 410 → 411.
Pass the output of each step as
the source of the next step. Keep each output path distinct.

```sh
pulse-lite storage upgrade-copy --source-db /path/to/source.db --output-db /path/to/new-copy.db
```

The 406 → 407 step accepts `--evidence-root` for the source's evidence
directory. Converting a database creates a verified file and leaves store
activation to a separate operation.
