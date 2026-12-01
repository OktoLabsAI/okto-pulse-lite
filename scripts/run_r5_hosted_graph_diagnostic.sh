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

case_names=(
  'test_kg_closeout_ownership_regression.py::test_allowed_cognitive_candidates_still_commit'
  'test_kg_cognitive_source_commit.py::test_commit_appends_durable_record_before_success'
  'test_kg_cognitive_source_commit.py::test_commit_uses_ambient_uow_and_batches_on_event_loop'
  'test_kg_cognitive_source_commit.py::test_explicit_supersede_replay_repairs_missing_durable_record'
  'test_kg_cognitive_source_commit.py::test_explicit_update_repairs_missing_durable_record'
  'test_kg_cognitive_source_commit.py::test_fresh_identity_replay_repairs_missing_generation_zero_record'
  'test_kg_cognitive_source_commit.py::test_nc8_reuse_derives_revision_from_post_update_attestation'
  'test_kg_cognitive_source_commit.py::test_nc8_reuse_repairs_missing_generation_zero_record'
  'test_kg_cognitive_source_commit.py::test_store_outage_aborts_commit_fail_closed_then_retry_works'
  'test_kg_cognitive_source_commit.py::test_unexpected_store_failure_keeps_stable_error_and_compensates'
  'test_kg_deterministic_identity.py::test_fresh_create_mints_deterministic_recipe_id'
  'test_kg_deterministic_identity.py::test_replay_reuses_already_materialized_deterministic_id'
  'test_kg_deterministic_identity.py::test_supersede_mints_generation_plus_one_deterministically'
  'test_kg_deterministic_identity.py::test_supersede_missing_source_stays_blocked'
  'test_kg_deterministic_identity.py::test_title_revision_supersedes_with_deterministic_trail'
  'test_kg_nc8_supersede_trail.py::test_s7_case_and_unicode_variants_do_not_supersede'
  'test_kg_nc8_supersede_trail.py::test_s7_replay_uses_active_successor_without_duplicate_pk'
  'test_kg_nc8_supersede_trail.py::test_s7_same_title_content_change_stays_inplace_update'
  'test_kg_nc8_supersede_trail.py::test_s7_title_change_supersedes_with_trail'
  'test_kg_subtype_write_path.py::test_s3_absent_kind_of_keeps_current_flow'
  'test_kg_subtype_write_path.py::test_s3_declared_kind_of_persists'
)
current_cases=()
tagged_cases=()
for name in "${case_names[@]}"; do
  current_cases+=("upstream/core/tests/$name")
  tagged_cases+=("tests/$name")
done

status=0
run_probe lite-isolated "$workspace" core "$workspace/src" "${current_cases[@]}" || status=$?
OKTO_PULSE_CORE_REPO="$root/tagged-core" OKTO_PULSE_COMMUNITY_REPO="$root/tagged-community" \
  run_probe tagged-isolated "$root/tagged-core" okto_pulse.core \
    "$root/tagged-core/src:$root/tagged-community/src" "${tagged_cases[@]}" || status=$?
exit "$status"
