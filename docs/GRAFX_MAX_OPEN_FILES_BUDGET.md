# Grafx descriptor-cache budget (max open files)

Community accepts `KG_GRAFX_MAX_OPEN_FILES` in the environment or `.env`, or
`CommunitySettings(kg_grafx_max_open_files=128)`. The unit is cached file
descriptors per Grafx handle. The default is **96**; the Grafx engine default
is 256. Values must be positive integers. Restart Pulse after changing this
startup setting; it is not hot-reloaded. The persisted deployment-settings
allowlist carries `kg_grafx_max_open_files` like the other restart-required
Grafx knobs.

## Why Pulse caps below the engine default

The budget is **per database handle**, not a process-wide descriptor limit. The
routed Community composition opens independent handles that each cache the same
working set on their own:

| Handle | Pool | When it opens |
|---|---|---|
| Board writer | shared writer pool | first board write/read/lifecycle open |
| Board read lanes (×`KG_GRAFX_READ_PARTICIPANTS`, default 2) | dedicated read-only pools | first foreground reads |
| Board query lanes (×2) | dedicated read-only pools with foreground limits | lifecycle reader preparation |
| Global writer | shared writer pool | first Global Discovery use |
| Global reader lanes (×2) | dedicated pools | first Global reads |

That is up to eight concurrent handles for one resident Board plus Global. At
the engine's 256-descriptor default the worst-case graph budget is roughly
8 × 256 = 2048 descriptors. A greenfield single-Board deployment measured
~946 open graph files within ten minutes of use — most of them index files
under `boards/<id>/grafx/generation-1/index/`, several files open 2–4× each,
once per caching handle — and then failed `socket.accept()` with
`OSError: [Errno 24] Too many open files` against the container's stock 1024
descriptor limit (issues #14 and okto-pulse-core#141).

With the Pulse default of 96 the worst-case routed-composition graph budget is
roughly 8 × 96 = 768 descriptors, leaving room below the stock limit for
SQLite, sockets, the serve lock and the embedding-model runtime. The shipped
compose files and the Docker quick start also raise the container limit
(`ulimits.nofile` / `--ulimit nofile=65536:65536`), which is the durable fix
for larger deployments; this cap is the application-level bound that keeps a
single process honest on any host.

Multiply again by the number of resident Board paths: every additional Board
adds its own writer, read-lane and query-lane handles. Temporary recovery or
restore handles opened through the pool use the same ceiling while open.
Independently constructed logical-transfer candidates keep their own
`connect_options` and are outside this cap; they live for one transfer, not for
the server lifetime.

## Precedence and failure behavior

- An explicit `max_open_files` in `kg_grafx_options` (the operator constructor
  menu) wins over the pool default, so a deployment can pin one value without
  touching the setting.
- A cap equal to the Grafx engine default (256) is not forwarded: the connector
  call surface stays historical and the engine enforces its own ceiling.
- The cap is forwarded to every pooled open, including unpooled recovery and
  restore opens. A custom connector that does not accept `max_open_files`
  fails the open with a typed `pool_open_failed` refusal; the handle is not
  cached and the budget is never silently discarded.
- A shared pool reused across compositions must carry the same cap as the
  composition's settings, like the buffer budget.

The descriptor cache evicts least-recently-used entries at the ceiling, so a
cap below the working set trades reopen work for descriptors — it never changes
correctness. This setting does not change persisted geometry, snapshots, writer
participation, WAL, durability, or the engine default. Select a value above 96
only from measurements and the intended deployment's descriptor ulimit.

The regression guard is `tests/test_kg_file_handles.py` (a port of the removed
Kùzu-era `okto-pulse-core` `tests/test_kg_file_handles.py`): it asserts the
open-file footprint under the graph root stays bounded by
`handles × cap` across concurrent lane loads and borrow/read cycles, and that
`close_all()` releases every descriptor.