"""Verify installed REST regression witnesses and the paired preset replay."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-rest-regression-and-preset-evidence.json")
PERMISSION_AUTHORITY = "files:core:src/okto_pulse/core/domain/permissions.py"
TRANSITION_PRESETS = {
    "ideation.move.draft_to_evaluating": "Spec",
    "ideation.move.evaluating_to_draft": "Spec",
    "refinement.move.review_to_done": "Spec",
    "spec.move.done_to_in_progress": None,
    "spec.move.review_to_in_progress": None,
    "spec.move.review_to_validated": "Validator",
}
PRESET_OPERATIONS = {
    "GET:/api/v1/presets",
    "POST:/api/v1/presets",
    "GET:/api/v1/presets/export",
    "POST:/api/v1/presets/import",
    "GET:/api/v1/presets/{preset_id}/export",
    "POST:/api/v1/presets/{preset_id}/clone",
    "PUT:/api/v1/presets/{preset_id}",
    "DELETE:/api/v1/presets/{preset_id}",
}
IMPORTED_FIXTURE = "r5-fixture-imported-preset"
CONTRACT_REPORTS = {
    "inventory/r5-a92-installed-rest-contract.json",
    "inventory/r5-current-rest-wire-contracts.json",
}


def preset_case_fingerprints(raw, identifiers, *, lite, normalize):
    observations = deepcopy(raw)
    for case in observations.values():
        body = case["body"]
        if isinstance(body, dict) and "exported_at" in body:
            stamp = datetime.fromisoformat(body["exported_at"])
            if stamp.utcoffset() is None:
                raise ValueError("Preset export timestamps must be timezone-aware")
            body["exported_at"] = {"generated_timestamp": True, "aware": True}
            presets = body["items"]
        elif isinstance(body, list):
            presets = body
        elif isinstance(body, dict) and "flags" in body:
            presets = [body]
        else:
            continue
        for preset in presets:
            for leaf, allowed in TRANSITION_PRESETS.items():
                entity, operation, key = leaf.split(".")
                moves = preset["flags"][entity][operation]
                if lite:
                    expected = bool(preset["is_builtin"] and preset["name"] in {"Full Control", allowed})
                    if moves.pop(key) is not expected:
                        raise ValueError(f"Unexpected Lite grant for {preset['name']}: {leaf}")
                elif key in moves:
                    raise ValueError(f"The pinned preset already declares {leaf}")
    return {
        name: {
            "operation": f"{case['method']}:{case['route']}",
            "status": case["status"],
            "body_sha256": sha256(json.dumps(
                case["body"], sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            ).encode()).hexdigest(),
        }
        for name, case in normalize(observations, identifiers).items()
    }


def verify_preset_restart(raw):
    readbacks = {name for name in raw if name.endswith(".restart")}
    expected = {
        "list.final.restart", "export.catalog.restart", "export.imported.restart",
        "export.replaced.restart", "export.child_absent.restart",
    }
    if readbacks != expected:
        raise ValueError("Preset replay did not reopen all five persisted reads")
    for name in readbacks:
        before, after = (deepcopy(raw[key]) for key in (name.removesuffix(".restart"), name))
        for record in (before, after):
            body = record["body"]
            if isinstance(body, dict) and "exported_at" in body:
                datetime.fromisoformat(body.pop("exported_at"))
        if name == "list.final.restart":
            timestamps = []
            for record in (before, after):
                imported, = (row for row in record["body"] if row["id"] == IMPORTED_FIXTURE)
                timestamps.append(datetime.fromisoformat(imported.pop("updated_at")))
            if timestamps[1] <= timestamps[0]:
                raise ValueError("The shared imported preset refresh was not observed")
        if before != after:
            raise ValueError(f"Preset state changed after restart: {name}")


def verify_rest_regressions(root, routes, entries, matrix, normalize, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-story-intake-rest-replay.json").read_bytes())
    for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel"):
        if report[key] != preceding[key]:
            raise ValueError(f"REST regression wheel provenance differs: {key}")
    authorization = matrix[PERMISSION_AUTHORITY]
    if authorization["disposition"] != "MODIFY" or authorization["authority"] != "M03/M04/R01/A1-06":
        raise ValueError("Preset lifecycle permission authorization differs from the release matrix")
    presets = report["preset_replay"]
    cases = presets["cases"]
    if (set(presets["observations"]) != {"tagged", "lite"}
            or {case["operation"] for case in cases.values()} != PRESET_OPERATIONS
            or len(cases) != 33 or presets["transition_permissions"] != TRANSITION_PRESETS):
        raise ValueError("Preset replay does not cover the eight retained operations")
    manifest = presets["manifest_findings"]
    if (manifest["authority"] != PERMISSION_AUTHORITY or manifest["preset"] != "Spec"
            or set(manifest["declared_but_not_projected"]) != {
                leaf for leaf, preset in TRANSITION_PRESETS.items() if preset is None
            }):
        raise ValueError("The installed grant differences must remain explicit in the preset report")
    if any(cases[name]["status"] != status for name, status in {
        "import.invalid_leaf_tagged_defect": 500, "export.absent_after_invalid_leaf": 404,
        "import.reject_unknown_field": 400, "import.preview": 200, "export.absent_after_preview": 404,
        "import.confirm_replace": 200, "delete.inherited_parent": 403, "delete.child": 204,
    }.items()):
        raise ValueError("Preset replay omitted one of the observed write or rejection outcomes")
    installed = report["installed_witnesses"]
    links = {f"api_routes:community:{operation}" for operation in set(installed) | PRESET_OPERATIONS}
    actual_links = {key for key, row in entries.items() if EVIDENCE.as_posix() in row["evidence"]}
    coverage = report["coverage"]
    if links != actual_links or not links <= routes.keys() or sorted(links) != coverage["linked_operations"]:
        raise ValueError("REST regression coverage links do not match the pinned routes")
    audited = set(coverage["previously_contract_only"])
    if not audited <= links or any(set(entries[key]["evidence"]) - {EVIDENCE.as_posix()} != CONTRACT_REPORTS
                                  for key in audited):
        raise ValueError("REST regression report overstates newly covered operations")
    previously_contract_only = preceding["coverage"]["remaining_contract_only_total"]
    if (coverage["initial_contract_only_total"] != previously_contract_only
            or coverage["remaining_contract_only_total"] != previously_contract_only - len(audited)):
        raise ValueError("REST regression gap counts do not reconcile with the prior audit")
    if verify_artifacts:
        for proof in (report["lite_wheel"], *report["tagged_wheels"].values(), *presets["runners"]):
            verify_file(root, proof)
        for edition, artifacts in presets["observations"].items():
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            identifiers = json.loads(verify_file(root, artifacts["identifiers"]).read_bytes())
            if preset_case_fingerprints(raw, identifiers, lite=edition == "lite", normalize=normalize) != cases:
                raise ValueError(f"Preset response fingerprints differ for {edition}")
            verify_preset_restart(raw)
            error_log = verify_file(root, artifacts["invalid_leaf_log"]).read_bytes()
            if b"TypeError: Object of type ValueError is not JSON serializable" not in error_log:
                raise ValueError(f"Shared preset validation failure is absent for {edition}")
        suites = {}
        for group, artifacts in report["installed_suites"].items():
            verify_file(root, artifacts["runner"])
            outcomes = observe_junit(verify_file(root, artifacts["junit"]))
            raw = json.loads(verify_file(root, artifacts["observations"]).read_bytes())
            if raw["exit"] != 0 or len(outcomes) != artifacts["passed"] or any(
                result != ["passed"] for result in outcomes.values()
            ):
                raise ValueError(f"REST regression installed test outcomes differ for {group}")
            suites[group] = (outcomes, raw["cases"])
        for operation, witness in installed.items():
            verify_file(root, witness["test_source"])
            outcomes, observed = suites[witness["group"]]
            module, name = witness["case"].split("::", 1)
            statuses = Counter(row["status"] for row in observed[witness["case"]]
                               if row["operation"] == operation and row["requests"] > 0)
            if outcomes.get((f"tests.{module}", name)) != ["passed"] or sorted(statuses) != witness["statuses"]:
                raise ValueError(f"Installed test did not witness the recorded REST behavior: {operation}")
    return {
        "installed_operations": len(installed), "paired_preset_operations": len(PRESET_OPERATIONS),
        "paired_preset_cases": len(cases), "newly_qualified_operations": len(audited),
        "remaining_contract_only_operations": coverage["remaining_contract_only_total"],
        "installed_tests_passed": sum(row["passed"] for row in report["installed_suites"].values()),
    }
