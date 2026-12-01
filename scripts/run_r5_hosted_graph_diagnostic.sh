#!/usr/bin/env bash
set -euo pipefail

workspace="$GITHUB_WORKSPACE"
root=$(mktemp -d "$RUNNER_TEMP/lite-pytest.XXXXXXXX")
mv -- "$workspace/.ci/grafx" "$root/grafx"
mv -- "$workspace/.ci/tagged-core" "$root/tagged-core"
mv -- "$workspace/.ci/tagged-community" "$root/tagged-community"
export OKTO_E2E_GRAFX_REPO="$root/grafx"

python -m pip install --no-cache-dir uv
UV_PROJECT_ENVIRONMENT="$root/venv" uv sync --no-cache --locked --extra dev
df -h "$root"
python="$root/venv/bin/python"
"$python" -B -c 'import importlib.metadata as m, sys; print(sys.version); print("Grafx", m.version("okto-grafx"), "pytest", m.version("pytest"))'

run_probe() {
  local label=$1 repo=$2 package=$3 source_paths=$4
  shift 4
  local session
  session=$(mktemp -d "$root/session.XXXXXXXX")
  local trace="$root/$label.jsonl"
  printf '\n=== %s ===\n' "$label"
  local result=0
  (
    cd -- "$repo"
    TMPDIR="$session" PYTHONPATH="$workspace/scripts:$source_paths" \
      PULSE_R5_GRAPH_CORE_PACKAGE="$package" PULSE_R5_GRAPH_RESULTS="$trace" \
      "$python" -B -m pytest -p no:cacheprovider -p ci_r5_graph_diagnostic \
      -v --tb=short -m 'not e2e and not stress' \
      -o tmp_path_retention_policy=failed "$@"
  ) || result=$?
  rm -rf -- "$session"
  if [[ ! -s "$trace" ]]; then
    echo "::error::No Graph Health response was observed for $label"
    return 1
  fi
  cat -- "$trace"
  printf '%s pytest exit: %s\n' "$label" "$result"
  return "$result"
}

candidate=upstream/core/tests
case_name='test_kg_closeout_ownership_regression.py::test_allowed_cognitive_candidates_still_commit'
status=0
run_probe lite-isolated "$workspace" core "$workspace/src" "$candidate/$case_name" || status=$?
OKTO_PULSE_CORE_REPO="$root/tagged-core" OKTO_PULSE_COMMUNITY_REPO="$root/tagged-community" \
  run_probe tagged-isolated "$root/tagged-core" okto_pulse.core \
    "$root/tagged-core/src:$root/tagged-community/src" "tests/$case_name" || status=$?
run_probe lite-ci-order "$workspace" core "$workspace/src" \
  "$candidate/test_fcc01c_me_presets_rest_uow.py" \
  "$candidate/test_fcc07c_packaging_gate.py" \
  "$candidate/test_fcc07e_orchestrator.py" \
  "$candidate/test_get_board_design_system_block.py" \
  "$candidate/test_global_outbox_dead_letter_health.py" \
  "$candidate/test_governed_queue_worker_card4.py" \
  "$candidate/test_health_graph_metrics_availability.py" \
  "$candidate/test_human_validation_cycle_regressions.py" \
  "$candidate/test_impl4_fr4_fr5.py" \
  "$candidate/test_kg_03a_1_decision_enumeration.py" \
  "$candidate/test_kg_async_mutation_offload.py" \
  "$candidate/test_kg_board_source_store_hashes.py" \
  "$candidate/test_kg_closeout_ownership_regression.py" \
  "$candidate/test_kg_config_guard_endpoint.py" \
  "$candidate/test_kg_cognitive_items.py" \
  "$candidate/test_kg_cursor_timestamp_pagination.py" || status=$?
exit "$status"
