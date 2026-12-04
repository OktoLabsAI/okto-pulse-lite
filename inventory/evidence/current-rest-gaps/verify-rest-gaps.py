"""Recheck native REST evidence without treating frontend references as runtime results."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys

repo, output = map(Path, sys.argv[1:3])
sys.path.insert(0, str(repo / "scripts"))
from lite_baseline_inventory import git
from verify_lite_human_delivery_rebase_rest import APPLY
from verify_lite_rest_regressions import (
    CONTRACT_REPORTS,
    REST_CONSUMER_REFERENCES,
    current_contract_only_operations,
)
from verify_lite_semantic_exceptions_rest import FAULTS

prefix = "api_routes:community:"
with (repo / "inventory/api_routes.csv").open(encoding="utf-8", newline="") as stream:
    native = {row["id"] for row in csv.DictReader(stream) if row["repository"] == "community"}
coverage = json.loads((repo / "inventory/feature-preservation-coverage.json").read_bytes())["surfaces"]
gaps = current_contract_only_operations(coverage)
assert gaps == {prefix + operation for operation in FAULTS | {APPLY}} <= native
legacy = {identity for identity in native if set(coverage[identity]["evidence"]) == CONTRACT_REPORTS}
assert legacy == {prefix + APPLY}
assert all(REST_CONSUMER_REFERENCES in coverage[identity]["evidence"] for identity in gaps - legacy)

control = deepcopy({identity: coverage[identity] for identity in gaps})
identity = min(gaps)
control[identity]["evidence"].remove(REST_CONSUMER_REFERENCES)
assert current_contract_only_operations(control) == gaps
behavior_path = "inventory/r5-semantic-exceptions-rest-replay.json"
control[identity]["evidence"].append(behavior_path)
assert current_contract_only_operations(control) == gaps - {identity}
control["api_routes:lite:" + identity.removeprefix(prefix)] = {"evidence": sorted(CONTRACT_REPORTS)}
assert current_contract_only_operations(control) == gaps - {identity}
result = {
    "basis": git("rev-parse", "HEAD").decode().strip(),
    "coverage_git_blob": git("rev-parse", "HEAD:inventory/feature-preservation-coverage.json").decode().strip(),
    "native_routes": len(native),
    "matching_exact_contract_references_only": sorted(legacy),
    "contract_or_frontend_references_only": {
        identity: coverage[identity]["evidence"] for identity in sorted(gaps)
    },
    "controls": {
        "frontend_reference_never_changes_gap": True,
        "behavioral_reference_removes_gap": True,
        "lite_only_route_is_outside_native_census": True,
    },
}
output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"{len(gaps)} native REST gaps across {len(native)} application registrations")

