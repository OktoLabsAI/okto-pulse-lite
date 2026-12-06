# Local CI — run the GitHub Actions CI before `git push`

`.github/workflows/ci.yml` could not run for months (org billing). Regressions
reached `main` unchecked: pooled Grafx descriptor/fd exhaustion (fixed in
0.4.4), base-image CVEs that later blocked the release trivy gate (0.4.6), and
several repo gates that had rotted because nothing ever executed them.

`scripts/local-ci.sh` mirrors the CI jobs locally with the repo's own scripts —
offline, no billing, no queued runners — and a `pre-push` hook runs it before
every push.

## Quick start

```bash
# one-time, per clone: install the pre-push hook (runs the fast gate)
scripts/local-ci.sh --install-hook

# manual runs
scripts/local-ci.sh          # fast  (~3 min)  — what the hook runs
scripts/local-ci.sh full     # full  (~1-2 h) — everything ci.yml would run
scripts/local-ci.sh full --docker   # + image build and trivy scan
scripts/local-ci.sh --list   # inventory of checks per mode
```

Bypass a single push (use sparingly — that is how the last bugs slipped):

```bash
LOCAL_CI_SKIP=1 git push     # or: git push --no-verify
```

Remove the hook: `scripts/local-ci.sh --uninstall-hook`.

### Installing the hook

`--install-hook` writes the hook to the repository's **own** hooks directory
(`$(git rev-parse --git-common-dir)/hooks/pre-push`). That is the one location
that works in both git layouts:

- No `core.hooksPath`: git runs `.git/hooks/pre-push` directly.
- `core.hooksPath` set to a chaining system (on this machine the
  `git-guardrails` shims via `~/.gitconfig-oktolabs`): git runs the global
  shim first (P1/P2 push gate), which then chains to the repo's own hook —
  so the guardrails gate and local-ci both run, guardrails first.

The installer **refuses to overwrite** a foreign hook; chain
`scripts/local-ci.sh fast` from your existing hook instead. If your
global hooks path does not chain to the repo hooks dir, the installer prints
a warning and local-ci will not fire on push.

## Tooling choice (research summary, 2026-12-06)

| Option | Verdict |
|--------|---------|
| `act` (run ci.yml in Docker) | Rejected as the gate: ci.yml is 12 matrix shards with heavy setup (foreign-repo checkout, npm, Playwright); `act` adds Docker + network for action images, has partial compatibility with `docker/build-push-action` and matrix semantics, and is far slower than native. Nothing to reuse: the repo's own `scripts/` are already the source of truth for each CI step. |
| `pre-commit` | Wrong granularity: built for fast, file-scoped checks at commit time. Suite-level gates (pytest shards, wheel build + smoke, Docker) fit poorly, and it adds a Python package + config layer on top of the same commands. |
| `lefthook` | Good hook runner, but the binary is an external dependency and its "commands" would still call a custom script — the hard parts (shard classification, known-failure allowlist, per-batch TMPDIR) are custom either way. |
| **Chosen: one bash script + installed hook + text allowlist** | Zero new dependencies (git/uv/node/npm are already required), works offline, bash 3.2 compatible (macOS system bash), reuses every existing CI script, and the ci.yml→check parity map below makes drift visible. |

## What runs, per mode

`fast` (default, pre-push, ~3 min on an M3 Max):

| Check | Mirrors |
|-------|---------|
| `pytest:collect`, `pytest:collect:core` | collection of both suites (`tests/`, `upstream/core/tests`) — catches import/collection breakage across all ~24k tests in ~15s |
| `pytest:fast-subset` | curated high-signal modules (fd handles, SaaS closure, transitions, relational/health schemas, release artifacts) |
| `verify:frontend-dist` | `npm run verify:frontend-dist` (committed SPA matches source) |
| `verify:frontend-inventory`, `verify:ui-overlays`, `verify:ui-declarations`, `verify:frontend-resources`, `verify:rest-consumers` | build-verify node/python inventory gates |
| `wheel:build` … `wheel:smoke` | `uv build --wheel`, fresh 3.12 venv, `uv pip sync --require-hashes`, `pip check`, SKA manifests, `mcp-runtime-ownership`, `saas_closure`, `smoke_lite_wheel.py` (boots the installed wheel and exercises REST/MCP) |

`full` adds (~1–2 h):

| Check | Mirrors |
|-------|---------|
| `verify:inventory`, `verify:file-delta`, `verify:declarations` | build-verify preservation gates |
| `wheel:plan-contracts` | `lite_plan_contracts.py --check` (pulse_transition et al.) |
| `frontend:npm-ci` (skipped when node_modules satisfies the lockfile), `frontend:build` | build.sh frontend half + `npm run build` |
| `frontend:test` | `npm --prefix frontend test` with the CI's R4 legacy-path setup replicated (upstream worktrees + `frontend/D:` symlink) |
| `pytest:suite:tests`, `pytest:suite:upstream-core-tests` | the ci.yml python-tests matrix, sharded `--jobs N` (default ncpu, cap 8): round-robin module split, batches of 16, private `TMPDIR` per batch, isolated module first, clean-db module on its own run, `LC_ALL=C` |

`--docker` adds: `docker:build` (image-verify job) + `docker:trivy`
(release.yml gate: HIGH/CRITICAL, `--ignore-unfixed`, `.trivyignore`).

Not mirrored locally (deliberate):

- The CI `rtk` download for `tests/test_digest_reconciliation_acceptance.py`
  is a pinned **linux** artifact; on macOS the module is excluded with a
  warning when `rtk` is not on PATH (`brew install rtk` to include it).
- The cosign/GHCR push steps of release.yml (they publish; local CI must not).
- `ruff`/`pyright`: in the dev extra but **not run by ci.yml** (and the repo
  has no committed ruff config), so local-ci does not block on them either.

## Known-failure allowlist

`scripts/local-ci-known-failures.txt` lists gates that **already fail on
`main`** (recorded at commit `5983bf30`/`5bd0c164`, verified 2026-12-06):
six static gates, ten vitest titles, and 499 pytest nodeids from the two
full-mode suite enumerations — `tests/` (167 + 1 already-listed; 133/168
plain AssertionErrors; hotspots `test_test_card_creation_surfaces` ×36,
`test_spec_planning_*_parity` ×43) and `upstream/core/tests` (331; the
vendored upstream v0.4.3 engine tests vs the lite core deltas — 74 TypeErrors
alone are one signature, `read_spec_planning_readiness() got an unexpected
keyword argument 'policy'`, ×75 in `test_spec_planning_readiness`). They
report `KNOWN` (yellow) and do not block. Anything not listed that fails
**blocks the push**. The allowlist is the triage backlog: every entry says
fix-then-delete, and the script flags entries that turn green.

Rules:

- Every entry carries the kind (`check` / `test` / `vitest`), the identifier,
  the commit where the failure was verified, and a reason.
- When an allowlisted check starts **passing**, local-ci says so and asks you
  to delete the entry — do it in the same PR that fixes the gate.
- Never add an entry to silence a failure you did not triage; the point of the
  allowlist is to freeze *known* rot, not to hide *new* rot.

The six static gates failed because ci.yml never ran: e.g.
`verify_lite_inventory.py` rejects the `require_execution_contract_ready`
refactor (2026-12-01) because the gate inventory has no approved dispatch for
it; `lite_plan_contracts.py --check` finds six `contracts/migration` schemas
(including the `pulse_transition*` set) that differ from regeneration. Fixing
those is governance work, tracked separately from this script.

## Environment notes and gotchas

- **Python**: tests run in the repo `.venv` via `uv sync --locked --extra dev`
  (locally that is Python 3.14; CI uses 3.12). The *wheel qualification* venv
  is created with `LOCAL_CI_WHEEL_PYTHON` (default **3.12**, CI parity). If a
  check passes locally but fails in CI (or vice versa), suspect the interpreter
  first.
- **Node**: CI uses Node 24. On Node ≥ 25 vitest 4 + jsdom lose
  `window.localStorage` unless Node's own experimental store is enabled, so
  the script exports `NODE_OPTIONS=--localstorage-file=…` automatically
  (verified 2026-12-06: 155 vitest failures → 12). `brew`'s `node@24` on this
  machine is broken (simdjson dylib), so Node-24 parity could not be
  re-verified; the ten allowlisted vitest titles may be environment artifacts.
- **`@techridy/okto-portal-bar`** is a `file:../../omni_flow_portal_bar`
  dependency that resolves *outside* this checkout (the sibling does not exist
  on this machine; `frontend/node_modules` still links to it). `npm ci` would
  fail on a clean machine, so full mode skips `npm ci` when
  `frontend/node_modules/.package-lock.json` is newer than the lockfile. To
  force a clean install, provide the sibling directory first.
- **Docker/trivy**: the local image build is arch-native (arm64 on Apple
  Silicon); the release pipeline scans amd64. Trivy findings can differ by
  arch. First trivy run downloads the vulnerability DB.
- **Upstream tags**: `upstream/core/v0.4.3` and `upstream/community/v0.4.3`
  must exist locally (CI fetches them shallow from GitHub). The script fetches
  them once if missing; the R4 vitest setup is skipped (with a warning) when
  offline.
- **Smoke test ports**: `smoke_lite_wheel.py` binds ephemeral loopback ports;
  no fixed-port conflicts with a running `okto-pulse serve`.

## Keeping local-ci in sync with ci.yml

The parity map is the table in this file and the header of
`scripts/local-ci.sh`. When a CI job or step changes:

1. Update the matching check (or add one) in `scripts/local-ci.sh`.
2. Update the parity table here and in the script header.
3. If a step cannot run locally (network-pinned artifacts, publish actions),
   add it to the "Not mirrored locally" list with the reason.

## Verification record (2026-12-06, commit `5983bf30`)

- `scripts/local-ci.sh fast` on untouched `main`: **PASS 13, KNOWN 2, FAIL 0**
  in 184s (340s under load), also via the real `pre-push` chain
  (git-guardrails shim → repo hook) on `git push -u origin feat/local-ci`.
- `full` mode `tests/` suite (8 shards, ~26 min): 168 failures on untouched
  main — all but one pre-date this branch; 167 joined the allowlist, the 1
  README-drift nodeid was already allowlisted and matched during the run
  (classification verified end-to-end).
- `full` mode `upstream/core/tests` suite (8 shards, ~55 min): 331 failures
  on untouched main, all pre-existing; all 331 joined the allowlist.
- `full` mode frontend path: `frontend:build` PASS (20s, tree stays clean —
  the build is deterministic), R4 worktree setup created and cleaned
  automatically, vitest 8 failures — all 8 matched the allowlist exactly
  (2 of the 10 recorded titles did not reproduce: flaky under load).
- Deliberate-break test: corrupting `frontend/scripts/sync-frontend-dist.mjs`
  makes `verify:frontend-dist` fail, the run exits **1** (the pre-push hook
  blocks the push) and reports `Blocked by:verify:frontend-dist`; after
  `git checkout --` the same run is green again (exit **0**).
- `docker build --target local-runtime` + trivy HIGH/CRITICAL scan: clean.
- Wheel path verified end-to-end: build → 3.12 venv → `pip check` → SKA
  manifests → `mcp-runtime-ownership` → `saas_closure` → `smoke_lite_wheel`
  (boots, REST/MCP contract, exit 0 in ~71s).
- R4 replication: `r4ScopeGuard.test.ts` passes only with the worktree +
  `frontend/D:` setup — which full mode creates automatically.