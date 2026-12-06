#!/usr/bin/env bash
# =============================================================================
# local-ci.sh — run the GitHub Actions CI locally, before git push.
#
# Why: .github/workflows/ci.yml could not run (org billing), so regressions
# reached main unchecked (fd exhaustion, base-image CVEs, stale gates). This
# script mirrors the CI jobs with the repo's own scripts and fails the same
# way — offline, no billing, no queued runners.
#
# Parity map (ci.yml -> local check id). Keep this table in sync when ci.yml
# changes:
#
#   ci.yml job/step                                   local check id
#   ----------------                                   ----------------
#   python-tests: pytest collection (both suites)      pytest:collect
#   python-tests: curated fast modules (subset)        pytest:fast-subset
#   python-tests: full sharded suites                  pytest:suite:* (full, --jobs)
#   build-verify: npm run verify:frontend-dist         verify:frontend-dist
#   build-verify: verify_lite_frontend_inventory.py    verify:frontend-inventory
#   build-verify: verify_lite_ui_overlays.mjs          verify:ui-overlays
#   build-verify: verify_lite_ui_declarations.mjs      verify:ui-declarations
#   build-verify: verify_lite_frontend_resources.mjs   verify:frontend-resources
#   build-verify: verify_lite_frontend_rest_consumers  verify:rest-consumers
#   build-verify: verify_lite_file_delta.py --check    verify:file-delta      (full)
#   build-verify: audit_lite_declarations.py --check   verify:declarations    (full)
#   build-verify: verify_lite_inventory.py             verify:inventory       (full)
#   build-verify: bash build.sh (frontend half)        frontend:build         (full)
#   build-verify: npm --prefix frontend test           frontend:test          (full)
#   build-verify: uv build --wheel                     wheel:build
#   build-verify: venv install + uv pip check          wheel:install
#   build-verify: lite_plan_contracts.py --check       wheel:plan-contracts   (full)
#   build-verify: core...cli mcp-runtime-ownership     wheel:mcp-ownership
#   build-verify: core.mcp.ska_*_manifest --check      wheel:ska-manifests
#   build-verify: pulse_lite.saas_closure              wheel:saas-closure
#   build-verify: smoke_lite_wheel.py                  wheel:smoke
#   image-verify: docker build local-runtime           docker:build           (--docker)
#   (release parity: trivy HIGH/CRITICAL gate)         docker:trivy           (--docker)
#
# Checks that already fail on main are listed in
# scripts/local-ci-known-failures.txt. They report KNOWN (yellow) and do not
# block. When one starts passing, the script says so and asks you to delete
# its entry. Anything new and red blocks the push.
#
# Usage:
#   scripts/local-ci.sh [fast|full] [options]
#   scripts/local-ci.sh --install-hook | --uninstall-hook | --list
#
# Options:
#   --jobs N          pytest shard parallelism (default: ncpu, capped at 8)
#   --docker          also run docker:build + docker:trivy (image-verify job)
#   --no-smoke        skip the wheel smoke test (wheel:smoke)
#   --skip-frontend   skip frontend checks
#   --skip-python     skip pytest checks
#   --skip-wheel      skip wheel build/qualification
#   --fail-fast       stop at the first unexpected failure
#   --keep-workdir    keep the temp work dir (per-check logs in <workdir>/logs)
#   --list            list the checks of the selected mode and exit
#
# Environment:
#   LOCAL_CI_SKIP=1        escape hatch honored by the pre-push hook
#   LOCAL_CI_JOBS=N        default shard count
#   LOCAL_CI_NODE=path     node binary (default: node on PATH; CI uses Node 24)
#   LOCAL_CI_WHEEL_PYTHON  python version for the wheel venv (default 3.12)
#   LOCAL_CI_KEEP=1        same as --keep-workdir
#
# Bash 3.2 compatible (macOS system bash).
# =============================================================================
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)" || exit 1
cd "$ROOT" || exit 1

MODE="fast"
JOBS="${LOCAL_CI_JOBS:-}"
WITH_DOCKER=0
NO_SMOKE=0
SKIP_FRONTEND=0
SKIP_PYTHON=0
SKIP_WHEEL=0
FAIL_FAST=0
KEEP_WORKDIR="${LOCAL_CI_KEEP:-0}"
LIST_ONLY=0
HOOK_ACTION=""

# Curated fast pytest subset: high-signal modules for the regression classes
# this repo has actually shipped (fd exhaustion, transitions, contracts,
# closure, release gates). Measured ~60s total. Keep every entry under ~30s
# so `fast` stays a pre-push gate.
FAST_TEST_MODULES=(
  tests/test_kg_file_handles.py
  tests/test_f16_saas_closure.py
  tests/test_lite_mcp_allowed_transitions.py
  tests/test_lite_lifecycle_transition_transport.py
  tests/test_current_relational_schema.py
  tests/test_health_schema_1_1_contract.py
  tests/test_execution_contract_adoption.py
  tests/test_release_artifact_gate.py
  tests/test_lite_release_artifact.py
)

# Modules the CI shards run with special handling (ci.yml python-tests job).
ISOLATED_MODULE="test_cognitive_effectiveness_inventory_rkg01.py"
CLEAN_DB_MODULE="test_refinement_cognitive_done_integration.py"
RTK_MODULE="tests/test_digest_reconciliation_acceptance.py"

while [ $# -gt 0 ]; do
  case "$1" in
    fast|full) MODE="$1" ;;
    --jobs) JOBS="${2:-}"; shift ;;
    --docker) WITH_DOCKER=1 ;;
    --no-smoke) NO_SMOKE=1 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    --skip-python) SKIP_PYTHON=1 ;;
    --skip-wheel) SKIP_WHEEL=1 ;;
    --fail-fast) FAIL_FAST=1 ;;
    --keep-workdir) KEEP_WORKDIR=1 ;;
    --list) LIST_ONLY=1 ;;
    --install-hook) HOOK_ACTION="install" ;;
    --uninstall-hook) HOOK_ACTION="uninstall" ;;
    -h|--help) sed -n '2,80p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "local-ci: unknown argument '$1' (see --help)" >&2; exit 2 ;;
  esac
  shift
done

# --- work dir ----------------------------------------------------------------
WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/local-ci.XXXXXXXX")"
LOGDIR="$WORKDIR/logs"
mkdir -p "$LOGDIR"
R4_LINK=""
R4_WT_1=""
R4_WT_2=""
cleanup() {
  status=$?
  if [ -n "$R4_LINK" ] && [ -L "$R4_LINK" ]; then rm -f "$R4_LINK"; fi
  for wt in "$R4_WT_1" "$R4_WT_2"; do
    if [ -n "$wt" ]; then git worktree remove --force "$wt" >/dev/null 2>&1; fi
  done
  if [ "$KEEP_WORKDIR" = "1" ]; then
    echo "local-ci: workdir kept at $WORKDIR"
  else
    rm -rf "$WORKDIR"
  fi
  return $status
}
trap cleanup EXIT

# --- result accounting ---------------------------------------------------------
PASS=0; FAIL=0; KNOWN=0; SKIPPED=0
FAILED_IDS=""
FIXED_IDS=""

# Known-failure allowlist: one entry per line,
#   <kind>:<identifier>|<recorded-at-commit>|<reason>
# kinds: check (command-level), test (pytest nodeid), vitest (file > title).
ALLOWLIST_FILE="$ROOT/scripts/local-ci-known-failures.txt"

known_entry() { # kind identifier -> allowlist line (empty when absent)
  [ -f "$ALLOWLIST_FILE" ] || return 0
  awk -F'|' -v key="$1:$2" '$1 == key { print; exit }' "$ALLOWLIST_FILE" 2>/dev/null
}

c_red()   { printf '\033[31m%s\033[0m' "$1"; }
c_green() { printf '\033[32m%s\033[0m' "$1"; }
c_yel()   { printf '\033[33m%s\033[0m' "$1"; }
c_dim()   { printf '\033[2m%s\033[0m' "$1"; }

tail_log() { # name -> show the tail of a failing check log
  log="$LOGDIR/$1.log"
  [ -f "$log" ] || return 0
  echo "  ---- last 25 lines of $1.log ----"
  tail -25 "$log" | sed 's/^/  /'
  echo "  --------------------------------"
}

summary() {
  echo
  echo "==================================================================="
  printf 'local-ci[%s]: %s %d   %s %d   %s %d   %s %d\n' \
    "$MODE" "$(c_green PASS)" "$PASS" "$(c_yel KNOWN)" "$KNOWN" \
    "$(c_red FAIL)" "$FAIL" "$(c_dim SKIP)" "$SKIPPED"
  if [ -n "$FIXED_IDS" ]; then
    echo "Now passing but still allowlisted (remove the entries): $FIXED_IDS"
  fi
  if [ "$FAIL" -gt 0 ]; then
    echo "$(c_red "Blocked by:$FAILED_IDS")"
    echo "These are NOT in scripts/local-ci-known-failures.txt. Fix them, or"
    echo "allowlist them deliberately with the commit where you verified them."
  elif [ "$KNOWN" -gt 0 ]; then
    echo "$(c_yel "Green with known failures — scripts/local-ci-known-failures.txt")"
  else
    echo "$(c_green "All checks green.")"
  fi
  echo "==================================================================="
  if [ "$FAIL" -gt 0 ]; then return 1; fi
  return 0
}

record_fail() { # id
  FAIL=$((FAIL + 1))
  if [ -n "$FAILED_IDS" ]; then FAILED_IDS="$FAILED_IDS $1"; else FAILED_IDS="$1"; fi
}

# run_check <id> <cmd...> — run one command-level check, classify vs allowlist.
run_check() {
  id="$1"; shift
  safe="$(echo "$id" | tr ':' '_')"
  log="$LOGDIR/$safe.log"
  t0=$SECONDS
  printf '%-28s ' "$id"
  if "$@" > "$log" 2>&1; then
    dt=$((SECONDS - t0))
    entry="$(known_entry check "$id")"
    if [ -n "$entry" ]; then
      echo "$(c_yel "KNOWN-FAIL now PASSES (${dt}s)")"
      echo "  -> '$id' is allowlisted but passed; remove its entry from"
      echo "     scripts/local-ci-known-failures.txt"
      if [ -n "$FIXED_IDS" ]; then FIXED_IDS="$FIXED_IDS $id"; else FIXED_IDS="$id"; fi
      KNOWN=$((KNOWN + 1))
    else
      echo "$(c_green "PASS (${dt}s)")"
      PASS=$((PASS + 1))
    fi
  else
    dt=$((SECONDS - t0))
    entry="$(known_entry check "$id")"
    if [ -n "$entry" ]; then
      echo "$(c_yel "KNOWN-FAIL (${dt}s) — allowlisted, not blocking")"
      tail_log "$safe"
      KNOWN=$((KNOWN + 1))
    else
      echo "$(c_red "FAIL (${dt}s)")"
      tail_log "$safe"
      record_fail "$id"
      if [ "$FAIL_FAST" = "1" ]; then
        echo "local-ci: --fail-fast: aborting" >&2
        summary
        exit 1
      fi
    fi
  fi
}

skip_check() { # id reason
  printf '%-28s %s\n' "$1" "$(c_dim "SKIP — $2")"
  SKIPPED=$((SKIPPED + 1))
}

# --- environment ----------------------------------------------------------------
require() {
  command -v "$1" >/dev/null 2>&1 || { echo "local-ci: missing required tool '$1'" >&2; exit 2; }
}
require git
require uv

PY=""
setup_python() {
  [ -n "$PY" ] && return 0
  require uv
  t0=$SECONDS
  if ! uv sync --locked --extra dev > "$LOGDIR/uv-sync.log" 2>&1; then
    printf '%-28s %s\n' "env:uv-sync" "$(c_red FAIL)"
    tail_log uv-sync
    record_fail env:uv-sync
    summary
    exit 1
  fi
  PY="$ROOT/.venv/bin/python"
  if [ ! -x "$PY" ]; then
    echo "local-ci: .venv/bin/python missing after uv sync" >&2
    exit 2
  fi
  echo "$(c_dim "python env ready ($(($SECONDS - t0))s): $("$PY" --version 2>&1)")"
}
ensure_py() { [ -n "$PY" ] || setup_python; }

NODE_BIN="node"
setup_node() {
  require node
  require npm
  NODE_BIN="${LOCAL_CI_NODE:-node}"
  command -v "$NODE_BIN" >/dev/null 2>&1 || { echo "local-ci: LOCAL_CI_NODE='$NODE_BIN' not found" >&2; exit 2; }
  major="$("$NODE_BIN" -p 'process.versions.node.split(".")[0]' 2>/dev/null)"
  case "$major" in ''|*[!0-9]*) major=0 ;; esac
  # vitest 4 + jsdom lose window.localStorage on Node >= 25 unless Node's own
  # experimental localStorage is enabled (CI runs Node 24). Verified 2026-12-06.
  if [ "$major" -ge 25 ]; then
    case "${NODE_OPTIONS:-}" in
      *localstorage-file*) ;;
      *) export NODE_OPTIONS="${NODE_OPTIONS:-} --localstorage-file=$WORKDIR/node-localstorage.json"
         echo "$(c_dim "node $major >= 25: NODE_OPTIONS --localstorage-file enabled for vitest (CI parity: Node 24)")" ;;
    esac
  fi
}

# --- frontend checks (build-verify job, fast half) --------------------------------
check_frontend_fast() {
  ensure_py
  setup_node
  run_check verify:frontend-dist bash -c "npm --prefix frontend run verify:frontend-dist"
  run_check verify:frontend-inventory "$PY" -B scripts/verify_lite_frontend_inventory.py
  run_check verify:ui-overlays bash -c \
    "$NODE_BIN scripts/verify_lite_ui_overlays.mjs --verify && $NODE_BIN scripts/verify_lite_ui_overlays.mjs --verify-renderers"
  run_check verify:ui-declarations "$NODE_BIN" scripts/verify_lite_ui_declarations.mjs HEAD
  run_check verify:frontend-resources "$NODE_BIN" scripts/verify_lite_frontend_resources.mjs HEAD
  run_check verify:rest-consumers "$NODE_BIN" scripts/verify_lite_frontend_rest_consumers.mjs
}

# --- pytest: collection + curated fast subset -------------------------------------
check_collect_fast() {
  run_check pytest:collect "$PY" -m pytest --collect-only -q tests
  run_check pytest:collect:core "$PY" -m pytest --collect-only -q -m "not e2e and not stress" upstream/core/tests
}

check_fast_tests() {
  mkdir -p "$WORKDIR/pytest-session"
  run_check pytest:fast-subset env TMPDIR="$WORKDIR/pytest-session" \
    "$PY" -m pytest -q --tb=short -rf -m "not e2e and not stress" \
    -o tmp_path_retention_policy=failed "${FAST_TEST_MODULES[@]}"
}

# --- wheel qualification (build-verify + release parity) ----------------------------
check_wheel() {
  setup_python
  run_check wheel:build bash -c "uv build --wheel --out-dir '$WORKDIR/dist'"
  whl="$(find "$WORKDIR/dist" -maxdepth 1 -name '*.whl' -print 2>/dev/null | head -1)"
  if [ -z "$whl" ]; then
    skip_check wheel:install "wheel build failed"
    skip_check wheel:ska-manifests "wheel build failed"
    skip_check wheel:mcp-ownership "wheel build failed"
    skip_check wheel:saas-closure "wheel build failed"
    [ "$MODE" = "full" ] && skip_check wheel:plan-contracts "wheel build failed"
    skip_check wheel:smoke "wheel build failed"
    return 0
  fi
  venv="$WORKDIR/installed"
  pyver="${LOCAL_CI_WHEEL_PYTHON:-3.12}"
  run_check wheel:install bash -c "
    set -e
    uv venv --python '$pyver' '$venv' >/dev/null
    uv export --locked --no-dev --no-emit-project -o '$WORKDIR/runtime.txt' >/dev/null
    uv pip sync --require-hashes --python '$venv/bin/python' '$WORKDIR/runtime.txt'
    uv pip install --no-deps --python '$venv/bin/python' '$whl'
    uv pip check --python '$venv/bin/python'
  "
  inst="$venv/bin/python"
  run_check wheel:ska-manifests bash -c "
    '$inst' -I -m core.mcp.ska_resource_manifest --check &&
    '$inst' -I -m core.mcp.ska_tool_manifest --check
  "
  run_check wheel:mcp-ownership "$inst" -I -m core.application.boundary.cli \
    mcp-runtime-ownership --repo-root "$ROOT" --wheel-metadata "$whl" --format json
  run_check wheel:saas-closure "$inst" -I -m pulse_lite.saas_closure \
    --core-repo "$ROOT" --community-repo "$ROOT" --lite-wheel "$whl"
  if [ "$MODE" = "full" ]; then
    run_check wheel:plan-contracts "$inst" -B scripts/lite_plan_contracts.py --check
  fi
  if [ "$NO_SMOKE" = "1" ]; then
    skip_check wheel:smoke "--no-smoke"
  else
    run_check wheel:smoke "$PY" -B scripts/smoke_lite_wheel.py \
      --python "$inst" --wheel "$whl" \
      --workdir "$WORKDIR/smoke" --startup-timeout 240
  fi
}

# --- full: static CI gates ----------------------------------------------------------
check_static_full() {
  run_check verify:inventory "$PY" -B scripts/verify_lite_inventory.py
  run_check verify:file-delta "$PY" -B scripts/verify_lite_file_delta.py --candidate HEAD --check
  run_check verify:declarations "$PY" -B scripts/audit_lite_declarations.py --candidate HEAD --check
}

# --- full: frontend build + vitest (with the CI R4 legacy-path setup) -----------------
ensure_upstream_tags() {
  if ! git rev-parse -q --verify refs/tags/upstream/core/v0.4.3 >/dev/null; then
    git fetch --no-tags --depth=1 https://github.com/OktoLabsAI/okto-pulse-core.git \
      refs/tags/v0.4.3:refs/tags/upstream/core/v0.4.3 >/dev/null 2>&1 || return 1
  fi
  if ! git rev-parse -q --verify refs/tags/upstream/community/v0.4.3 >/dev/null; then
    git fetch --no-tags --depth=1 https://github.com/OktoLabsAI/okto-pulse.git \
      refs/tags/v0.4.3:refs/tags/upstream/community/v0.4.3 >/dev/null 2>&1 || return 1
  fi
  return 0
}

# classify_vitest <rc> <dt> — parse the vitest log, split failures into
# allowlisted (vitest:<file> > <title>) and unexpected; print one status line.
classify_vitest() {
  rc="$1"; dt="$2"
  esc="$(printf '\033')"
  sed "s/${esc}\[[0-9;]*m//g" "$LOGDIR/frontend_test.log" 2>/dev/null \
    | grep -E '^ *FAIL ' | sed -E 's/^ *FAIL +//; s/ +$//' | sort -u \
    > "$WORKDIR/vitest-failures.txt"
  n_fail="$(grep -c '' "$WORKDIR/vitest-failures.txt")"
  known=0; unexpected=0
  if [ -s "$WORKDIR/vitest-failures.txt" ]; then
    while IFS= read -r title; do
      [ -z "$title" ] && continue
      if [ -n "$(known_entry vitest "$title")" ]; then
        known=$((known + 1))
      else
        unexpected=$((unexpected + 1))
      fi
    done < "$WORKDIR/vitest-failures.txt"
  fi
  if [ "$rc" = "0" ] && [ "$n_fail" = "0" ]; then
    printf '%-28s %s\n' "frontend:test" "$(c_green "PASS (${dt}s)")"
    PASS=$((PASS + 1))
    return 0
  fi
  if [ "$known" -gt 0 ]; then KNOWN=$((KNOWN + known)); fi
  if [ "$unexpected" -gt 0 ]; then
    printf '%-28s %s\n' "frontend:test" "$(c_red "FAIL (${dt}s, ${unexpected} unexpected, ${known} known)")"
    echo "  UNEXPECTED vitest failure(s):"
    while IFS= read -r t; do
      [ -z "$t" ] && continue
      [ -z "$(known_entry vitest "$t")" ] && echo "    $t"
    done < "$WORKDIR/vitest-failures.txt"
    record_fail "frontend:test"
    return 1
  fi
  if [ "$rc" != "0" ] && [ "$n_fail" = "0" ]; then
    printf '%-28s %s\n' "frontend:test" "$(c_red "FAIL (${dt}s, vitest exited $rc without parseable failures)")"
    tail_log frontend_test
    record_fail "frontend:test"
    return 1
  fi
  printf '%-28s %s\n' "frontend:test" "$(c_yel "KNOWN-FAIL (${dt}s) — allowlisted, not blocking")"
  KNOWN=$((KNOWN + 1))
  return 0
}

check_frontend_full() {
  setup_node
  # build.sh = npm ci + frontend build + uv build wheel. The wheel half is
  # wheel:build; the frontend half runs here. npm ci is skipped when
  # node_modules already satisfies the lockfile: the repo's file: dependency
  # @techridy/okto-portal-bar resolves outside this checkout, so a fresh
  # npm ci needs that sibling (see docs/LOCAL_CI.md).
  lock_marker="frontend/node_modules/.package-lock.json"
  if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt "$lock_marker" ]; then
    run_check frontend:npm-ci bash -c "npm --prefix frontend ci --ignore-scripts --prefer-offline --no-audit --no-fund"
  else
    skip_check frontend:npm-ci "node_modules satisfies package-lock.json"
  fi
  run_check frontend:build bash -c "npm --prefix frontend run build && npm --prefix frontend run verify:frontend-dist"

  # CI replicates the retained R4 tests' original Windows checkout paths with
  # two upstream worktrees plus a frontend/D: symlink. Mirror it so
  # r4ScopeGuard.test.ts can run off Windows.
  if ensure_upstream_tags; then
    r4root="$WORKDIR/r4-paths/Projetos/Techridy"
    mkdir -p "$r4root"
    if git worktree add --detach "$r4root/okto_labs_pulse_core" \
        refs/tags/upstream/core/v0.4.3 > "$LOGDIR/r4-worktree.log" 2>&1; then
      R4_WT_1="$r4root/okto_labs_pulse_core"
    fi
    if git worktree add --detach "$r4root/okto_labs_pulse_community" \
        refs/tags/upstream/community/v0.4.3 >> "$LOGDIR/r4-worktree.log" 2>&1; then
      R4_WT_2="$r4root/okto_labs_pulse_community"
    fi
    if [ -n "$R4_WT_1" ] && [ -n "$R4_WT_2" ]; then
      R4_LINK="$ROOT/frontend/D:"
      rm -f "$R4_LINK"
      ln -s "$WORKDIR/r4-paths" "$R4_LINK" 2>/dev/null || R4_LINK=""
    fi
  else
    echo "$(c_dim 'upstream tags unavailable (need network once) — R4 paths skipped; r4ScopeGuard may fail')"
  fi
  t0=$SECONDS
  (cd frontend && npm test) > "$LOGDIR/frontend_test.log" 2>&1 && rc=0 || rc=$?
  dt=$((SECONDS - t0))
  classify_vitest "$rc" "$dt"
  if [ -n "$R4_LINK" ]; then rm -f "$R4_LINK"; R4_LINK=""; fi
}

# --- full: sharded pytest suites (mirrors the ci.yml python-tests job) ----------------
# run_pytest_shard <suite> <suite_key> <job> <shards>
run_pytest_shard() {
  suite="$1"; suite_key="$2"; job="$3"; shards="$4"
  status=0
  log="$WORKDIR/shard-$suite_key-$job.log"
  isolated="$suite/$ISOLATED_MODULE"
  run_tests() {
    session="$(mktemp -d "$WORKDIR/pytest-session.XXXXXXXX")"
    TMPDIR="$session" "$PY" -m pytest -q --tb=short -rf -m "not e2e and not stress" \
      -o tmp_path_retention_policy=failed "$@" >> "$log" 2>&1 || status=$?
    rm -rf -- "$session"
  }
  run_tests_from_file() { # batch file -> run_tests with one arg per line
    args=()
    while IFS= read -r line; do
      [ -n "$line" ] && args+=("$line")
    done < "$1"
    if [ "${#args[@]}" -gt 0 ]; then
      run_tests "${args[@]}"
    fi
  }
  # Isolated module first: it reuses fixed Card IDs in the session database.
  if [ -f "$isolated" ]; then
    run_tests "$isolated"
  fi
  # Collect modules (deterministic order), excluding the isolated one and the
  # rtk module when the rtk binary is unavailable (CI downloads a pinned linux
  # build; macOS needs `brew install rtk` — never auto-download here).
  modules_list="$WORKDIR/modules-$suite_key-$job.txt"
  find "$suite" -type f \( -name 'test_*.py' -o -name '*_test.py' \) \
      ! -name "$ISOLATED_MODULE" -print 2>/dev/null | LC_ALL=C sort > "$modules_list"
  have_rtk=1
  command -v rtk >/dev/null 2>&1 || have_rtk=0
  if [ "$suite" = "tests" ] && [ "$have_rtk" = "0" ] && [ -f "$RTK_MODULE" ]; then
    echo "WARNING: rtk missing — excluding $RTK_MODULE (brew install rtk)" >> "$log"
    grep -v -F "$RTK_MODULE" "$modules_list" > "$modules_list.f" && mv "$modules_list.f" "$modules_list"
  fi
  selected="$WORKDIR/selected-$suite_key-$job.txt"
  awk -v job="$job" -v shards="$shards" '(NR-1) % shards == job' "$modules_list" > "$selected"
  if [ ! -s "$selected" ]; then
    echo "shard $job: no modules" >> "$log"
    return 0
  fi
  # Batches of 16 modules, each with a private TMPDIR (CI releases fds per
  # batch). The clean-db integration module asserts zero Specs/Cards across
  # its database: give it its own run inside the batch (CI does the same).
  batch_size=16
  total="$(grep -c '' "$selected")"
  offset=0
  while [ "$offset" -lt "$total" ]; do
    batch="$WORKDIR/batch-$suite_key-$job-$offset.txt"
    sed -n "$((offset + 1)),$((offset + batch_size))p" "$selected" > "$batch"
    n_batch="$(grep -c '' "$batch")"
    clean_line="$(grep -n -F "$CLEAN_DB_MODULE" "$batch" | head -1 | cut -d: -f1)"
    if [ -n "$clean_line" ]; then
      if [ "$clean_line" -gt 1 ]; then
        head -n $((clean_line - 1)) "$batch" > "$batch.pre"
        run_tests_from_file "$batch.pre"
      fi
      run_tests "$(sed -n "${clean_line}p" "$batch")"
      remaining=$((n_batch - clean_line))
      if [ "$remaining" -gt 0 ]; then
        tail -n +$((clean_line + 1)) "$batch" > "$batch.post"
        run_tests_from_file "$batch.post"
      fi
    else
      run_tests_from_file "$batch"
    fi
    offset=$((offset + batch_size))
  done
  return $status
}

# run_pytest_suite <suite> <shards>
run_pytest_suite() {
  suite="$1"; shards="$2"
  suite_key="$(echo "$suite" | tr '/' '-')"
  id="pytest:suite:$suite_key"
  log="$LOGDIR/$(echo "$id" | tr ':' '_').log"
  : > "$log"
  t0=$SECONDS
  pids=""
  job=0
  while [ "$job" -lt "$shards" ]; do
    ( export LC_ALL=C OKTO_PULSE_CORE_REPO="$ROOT"
      run_pytest_shard "$suite" "$suite_key" "$job" "$shards" ) &
    pids="$pids $!"
    job=$((job + 1))
  done
  shard_status=0
  for pid in $pids; do
    wait "$pid" || shard_status=1
  done
  for jlog in "$WORKDIR"/shard-$suite_key-*.log; do
    if [ -f "$jlog" ]; then cat "$jlog" >> "$log"; fi
  done
  dt=$((SECONDS - t0))
  # Every FAILED nodeid that is allowlisted => known; anything else is new.
  grep -E '^FAILED ' "$log" 2>/dev/null | sed -E 's/^FAILED +//; s/ .*//' \
    | sort -u > "$WORKDIR/failed-nodes-$suite_key.txt"
  n_failed="$(grep -c '' "$WORKDIR/failed-nodes-$suite_key.txt")"
  if [ "$n_failed" = "0" ] && [ "$shard_status" = "0" ]; then
    printf '%-28s %s\n' "$id" "$(c_green "PASS (${dt}s, $shards shards)")"
    PASS=$((PASS + 1))
    return 0
  fi
  known=0; unexpected=0
  if [ -s "$WORKDIR/failed-nodes-$suite_key.txt" ]; then
    while IFS= read -r node; do
      [ -z "$node" ] && continue
      if [ -n "$(known_entry test "$node")" ]; then
        known=$((known + 1))
      else
        unexpected=$((unexpected + 1))
      fi
    done < "$WORKDIR/failed-nodes-$suite_key.txt"
  fi
  if [ "$known" -gt 0 ]; then KNOWN=$((KNOWN + known)); fi
  if [ "$unexpected" -gt 0 ]; then
    printf '%-28s %s\n' "$id" "$(c_red "FAIL (${dt}s, ${unexpected} unexpected, ${known} known)")"
    echo "  UNEXPECTED test failure(s):"
    while IFS= read -r node; do
      [ -z "$node" ] && continue
      [ -z "$(known_entry test "$node")" ] && echo "    $node"
    done < "$WORKDIR/failed-nodes-$suite_key.txt"
    echo "  full log: $log"
    record_fail "$id"
    return 1
  fi
  if [ "$shard_status" != "0" ]; then
    printf '%-28s %s\n' "$id" "$(c_red "FAIL (${dt}s, shards exited nonzero without FAILED lines)")"
    echo "  inspect $log"
    record_fail "$id"
    return 1
  fi
  printf '%-28s %s\n' "$id" "$(c_yel "KNOWN-FAIL (${dt}s) — allowlisted, not blocking")"
  KNOWN=$((KNOWN + 1))
  return 0
}

# --- docker (image-verify job + release trivy gate) -----------------------------------
check_docker() {
  require docker
  tag="okto-pulse-lite:local-ci-$(git rev-parse --short HEAD)"
  run_check docker:build docker build -f Dockerfile --target local-runtime -t "$tag" .
  if command -v trivy >/dev/null 2>&1; then
    # Same gate as release.yml: HIGH/CRITICAL, ignore-unfixed, .trivyignore.
    # NOTE: a local build is arch-native (arm64 on Apple Silicon); the
    # release pipeline scans amd64. Findings can differ by arch.
    run_check docker:trivy trivy image --severity HIGH,CRITICAL --ignore-unfixed \
      --exit-code 1 --ignorefile .trivyignore "$tag"
  else
    skip_check docker:trivy "trivy not installed (brew install trivy)"
  fi
}

# --- hook management -------------------------------------------------------------------
# Install into the repository's OWN hooks directory ($(git-common-dir)/hooks).
# That is the single location that works both when git uses .git/hooks directly
# and when core.hooksPath points at a chaining system (the git-guardrails
# shims exec _chain.sh, which runs <git-common-dir>/hooks/<name>). Never
# overwrite a foreign hook; never write into a global hooksPath directory.
HOOK_COMMON_DIR="$(CDPATH= cd -- "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd)"
if [ -z "$HOOK_COMMON_DIR" ]; then
  echo "local-ci: cannot resolve the git common dir (run inside a repository)" >&2
  exit 2
fi
HOOK_PATH="$HOOK_COMMON_DIR/hooks/pre-push"
HOOK_MARKER="managed by scripts/local-ci.sh"
if [ -n "$HOOK_ACTION" ]; then
  if [ "$HOOK_ACTION" = "install" ]; then
    if [ -e "$HOOK_PATH" ] && ! grep -q "$HOOK_MARKER" "$HOOK_PATH"; then
      echo "local-ci: refusing to overwrite an existing hook at $HOOK_PATH" >&2
      echo "local-ci: chain 'scripts/local-ci.sh fast' from it instead;" >&2
      echo "local-ci: see docs/LOCAL_CI.md (Installing the hook)." >&2
      exit 1
    fi
    mkdir -p "$(dirname "$HOOK_PATH")"
    cat > "$HOOK_PATH" <<'HOOK'
#!/usr/bin/env bash
# pre-push hook managed by scripts/local-ci.sh --install-hook.
# Runs the local CI fast gate before every push. Bypass once with:
#   LOCAL_CI_SKIP=1 git push        (or: git push --no-verify)
# See docs/LOCAL_CI.md.
if [ "${LOCAL_CI_SKIP:-0}" = "1" ]; then
  echo "local-ci: pre-push skipped (LOCAL_CI_SKIP=1)" >&2
  exit 0
fi
exec "$(git rev-parse --show-toplevel)/scripts/local-ci.sh" fast
HOOK
    chmod +x "$HOOK_PATH"
    echo "local-ci: installed pre-push hook at $HOOK_PATH"
    echo "local-ci: bypass a single push with LOCAL_CI_SKIP=1 git push"
    hooks_path_override="$(git config --get core.hooksPath 2>/dev/null || true)"
    if [ -n "$hooks_path_override" ]; then
      echo "local-ci: note: core.hooksPath=$hooks_path_override — git runs that" 
      echo "local-ci: directory's shim first; local-ci fires only if it chains to" 
      echo "local-ci: $HOOK_COMMON_DIR/hooks (the git-guardrails shims do)."
    fi
    exit 0
  else
    if [ -f "$HOOK_PATH" ] && grep -q "$HOOK_MARKER" "$HOOK_PATH"; then
      rm -f "$HOOK_PATH"
      echo "local-ci: removed pre-push hook at $HOOK_PATH"
    else
      echo "local-ci: no managed hook at $HOOK_PATH (nothing to do)"
    fi
    exit 0
  fi
fi

# --- orchestration ----------------------------------------------------------------------
if [ "$LIST_ONLY" = "1" ]; then
  echo "checks for mode '$MODE':"
  echo "  fast: env:uv-sync verify:frontend-dist verify:frontend-inventory"
  echo "        verify:ui-overlays verify:ui-declarations verify:frontend-resources"
  echo "        verify:rest-consumers pytest:collect pytest:collect:core pytest:fast-subset"
  echo "        wheel:build wheel:install wheel:ska-manifests wheel:mcp-ownership"
  echo "        wheel:saas-closure wheel:smoke"
  echo "  full: (all fast checks) + verify:inventory verify:file-delta"
  echo "        verify:declarations wheel:plan-contracts frontend:npm-ci frontend:build"
  echo "        frontend:test pytest:suite:tests pytest:suite:upstream-core-tests"
  echo "  --docker adds: docker:build docker:trivy"
  exit 0
fi

echo "local-ci[$MODE] root=$ROOT"
echo "local-ci workdir=$WORKDIR (per-check logs in $LOGDIR)"
t_start=$SECONDS

if [ "$SKIP_PYTHON" != "1" ]; then
  setup_python
  check_collect_fast
  check_fast_tests
  if [ "$MODE" = "full" ]; then
    check_static_full
    if [ -z "$JOBS" ]; then
      JOBS="$(sysctl -n hw.ncpu 2>/dev/null || echo 4)"
    fi
    case "$JOBS" in ''|*[!0-9]*) JOBS=4 ;; esac
    if [ "$JOBS" -gt 8 ]; then JOBS=8; fi
    run_pytest_suite tests "$JOBS"
    run_pytest_suite upstream/core/tests "$JOBS"
  fi
else
  skip_check env:python "SKIP_PYTHON=1"
fi

if [ "$SKIP_FRONTEND" != "1" ]; then
  check_frontend_fast
  if [ "$MODE" = "full" ]; then
    check_frontend_full
  fi
else
  skip_check frontend "SKIP_FRONTEND=1"
fi

if [ "$SKIP_WHEEL" != "1" ]; then
  check_wheel
else
  skip_check wheel "SKIP_WHEEL=1"
fi

if [ "$WITH_DOCKER" = "1" ]; then
  check_docker
fi

echo "local-ci: total wall time $((SECONDS - t_start))s"
summary