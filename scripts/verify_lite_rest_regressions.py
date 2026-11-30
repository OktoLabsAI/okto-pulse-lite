"""Verify installed REST regression witnesses and the paired preset replay."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


EVIDENCE = Path("inventory/r5-rest-regression-and-preset-evidence.json")
PRESET_MANIFEST_EVIDENCE = Path("inventory/r5-spec-preset-manifest-verification.json")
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
REST_CONSUMER_REFERENCES = "inventory/r5-frontend-rest-consumer-bindings.json"


def current_contract_only_operations(entries):
    """List current native routes supported only by contracts or frontend call sites."""
    without_behavior = CONTRACT_REPORTS | {REST_CONSUMER_REFERENCES}
    return {
        identity for identity, row in entries.items()
        if identity.startswith("api_routes:community:")
        and CONTRACT_REPORTS <= set(row["evidence"]) <= without_behavior
    }


def contract_only_operations_at(commit):
    snapshot = json.loads(git("show", f"{commit}:inventory/feature-preservation-coverage.json"))
    return {key for key, row in snapshot["surfaces"].items()
            if key.startswith("api_routes:community:") and set(row["evidence"]) == CONTRACT_REPORTS}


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


def verify_rest_witness_control(root, report):
    control = report["qualified_rest_witnesses"]
    verify_file(root, control["runner"])
    verify_file(root, report["lite_wheel"])
    witnesses = report["installed_witnesses"]
    runs = control["runs"]
    if set(runs) != {witness["group"] for witness in witnesses.values()}:
        raise ValueError("Missing groups in the installed REST witness replay")
    installed = 0
    commit = report["lite_source_commit"]
    for group, artifacts in runs.items():
        selected = {operation: witness for operation, witness in witnesses.items() if witness["group"] == group}
        nodes = {f"{witness['test_source']['path']}::{witness['case'].partition('::')[2]}"
                 for witness in selected.values()}
        verify_file(root, artifacts["log"])
        raw = json.loads(verify_file(root, artifacts["observations"]).read_bytes())
        results = observe_junit(verify_file(root, artifacts["junit"]))
        if (raw["group"] != group or raw["exit"] != 0 or set(raw["selectors"]) != nodes
                or results != {junit_identity(node): ["passed"] for node in nodes}):
            raise ValueError(f"The installed REST witness selection changed for {group}")
        installed += len(results)
        for operation, witness in selected.items():
            proof = witness["test_source"]
            source = git("show", f"{commit}:{proof['path']}").replace(b"\r\n", b"\n")
            if proof["sha256"] not in {sha256(source).hexdigest(), sha256(source.replace(b"\n", b"\r\n")).hexdigest()}:
                raise ValueError(f"The pinned REST witness source differs for {operation}")
            statuses = sorted(row["status"] for row in raw["cases"][witness["case"]]
                              if row["operation"] == operation and row["requests"] > 0)
            if statuses != witness["statuses"]:
                raise ValueError(f"The installed REST witness responses differ for {operation}")
    return {"operations": len(witnesses), "installed_tests": installed}


def installed_members(root, proofs):
    result = []
    for proof in proofs:
        with ZipFile(verify_file(root, proof)) as wheel:
            members = sum(not item.is_dir() and not item.filename.endswith(".dist-info/RECORD") for item in wheel.infolist())
        result.append({"wheel_sha256": proof["sha256"], "package_members": members})
    return result


def verify_replayed_test_plan(root, proof, commit, wheel, *, selector_key, relative_to_tests=False):
    plan = json.loads(verify_file(root, proof).read_bytes())
    if plan["source_commit"] != commit or plan["installed"] != installed_members(root, (wheel,)):
        raise ValueError("The replay used an unexpected source or installed package")
    source_paths = {("tests/" if relative_to_tests else "") + selector.partition("::")[0]
                    for selectors in plan[selector_key].values() for selector in selectors}
    if set(plan["inputs"]) != source_paths:
        raise ValueError("The replay sources do not cover every selected test file")
    inputs = plan["inputs"] | plan.get("supplemental_sources", {})
    for path, proof in inputs.items():
        blob = git("rev-parse", f"{commit}:{path}").decode().strip()
        data = git("cat-file", "blob", blob).replace(b"\r\n", b"\n")
        if proof != {"git_blob": blob, "sha256_lf": sha256(data).hexdigest()}:
            raise ValueError(f"The replay test file differs from Git: {path}")
    return plan[selector_key]


def verify_qualified_preset_pair(root, report, normalize):
    presets = report["preset_replay"]
    qualified = presets["qualified_replay"]
    verify_file(root, qualified["runner"])
    wheels = {"tagged": list(report["tagged_wheels"].values()), "lite": [report["lite_wheel"]]}
    if qualified["observations"].keys() != wheels.keys():
        raise ValueError("The preset replay must include both installed editions")
    expected = {name: (record["operation"], record["status"]) for name, record in presets["cases"].items()}
    fingerprints = {}
    for edition, artifacts in qualified["observations"].items():
        raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
        ids = json.loads(verify_file(root, artifacts["identifiers"]).read_bytes())
        metadata = json.loads(verify_file(root, artifacts["runtime"]).read_bytes())
        if metadata != {"edition": edition, "installed": installed_members(root, wheels[edition]),
                        "original_stores_used": False, "sqlite_integrity": "ok"}:
            raise ValueError(f"Unexpected installed preset runtime for {edition}")
        verify_preset_restart(raw)
        for name, row in raw.items():
            route = row["route"].removeprefix("/api/v1")
            pattern = re.escape(route).replace(r"\{preset_id\}", "[a-z0-9-]+")
            if not re.fullmatch(pattern, row["request_path"].partition("?")[0]):
                raise ValueError(f"Preset replay sent a different path for {edition} {name}")
        log = verify_file(root, artifacts["invalid_leaf_log"]).read_bytes()
        if b"TypeError: Object of type ValueError is not JSON serializable" not in log:
            raise ValueError(f"The inherited import validation response is missing for {edition}")
        result = preset_case_fingerprints(raw, ids, lite=edition == "lite", normalize=normalize)
        if {name: (record["operation"], record["status"]) for name, record in result.items()} != expected:
            raise ValueError(f"Preset replay case coverage differs for {edition}")
        fingerprints[edition] = result
    if fingerprints["tagged"] != fingerprints["lite"]:
        raise ValueError("The installed preset response bodies differ across editions")


def verify_qualified_rest_suite_plan(root, report):
    qualified = report["qualified_installed_suites"]
    historical = qualified["historical_runner"]
    if historical["sha256"] != report["installed_suites"]["planning"]["runner"]["sha256"]:
        raise ValueError("The exact historical REST test observer is missing")
    verify_file(root, historical)
    plan = verify_replayed_test_plan(root, qualified["selection"], report["lite_source_commit"], report["lite_wheel"],
                                    selector_key="selectors", relative_to_tests=True)
    if plan.keys() != report["installed_suites"].keys() or qualified["runs"].keys() != plan.keys():
        raise ValueError("The full REST test replay omitted an original group")
    for group, artifacts in qualified["runs"].items():
        verify_file(root, artifacts["log"])
        raw = json.loads(verify_file(root, artifacts["observations"]).read_bytes())
        outcomes = observe_junit(verify_file(root, artifacts["junit"]))
        modules = {junit_identity(f"tests/{selector}")[0] for selector in plan[group]}
        if raw["suite"] != plan[group] or {module for module, _ in outcomes} != modules:
            raise ValueError(f"The full REST test replay changed the selection for {group}")


def verify_static_rest_recheck(root, group, artifacts, raw, outcomes):
    selector = "test_code_traceability_rest.py::test_code_traceability_community_modules_have_no_source_acquisition"
    node = junit_identity(f"tests/{selector}")
    recheck = artifacts["static_recheck"]
    log = re.sub(r"[\\/]+", "/", verify_file(root, artifacts["log"]).read_text(encoding="utf-8"))
    retry = json.loads(verify_file(root, recheck["observations"]).read_bytes())
    verify_file(root, recheck["log"])
    passing = observe_junit(verify_file(root, recheck["junit"]))
    if (group != "supplemental" or raw["exit"] != 1 or outcomes.get(node) != ["failure"]
            or "FileNotFoundError" not in log or "/source-suite/src/pulse_lite/cli.py" not in log
            or retry["suite"] != [selector] or retry["exit"] != 0 or retry["cases"] or passing != {node: ["passed"]}):
        raise ValueError("The REST suite recheck did not resolve the recorded missing static source file")
    return {**outcomes, **passing}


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
    prior_gaps = contract_only_operations_at(coverage["input_commit"])
    if audited != links & prior_gaps:
        raise ValueError("REST regression report overstates newly covered operations")
    previously_contract_only = preceding["coverage"]["remaining_contract_only_total"]
    if (coverage["initial_contract_only_total"] != previously_contract_only or len(prior_gaps) != previously_contract_only
            or coverage["remaining_contract_only_total"] != previously_contract_only - len(audited)):
        raise ValueError("REST regression gap counts do not reconcile with the prior audit")
    if verify_artifacts:
        if "qualified_rest_witnesses" in report:
            verify_rest_witness_control(root, report)
        if "qualified_replay" in presets:
            verify_qualified_preset_pair(root, report, normalize)
        else:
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
        artifacts_by_group = report["installed_suites"]
        if "qualified_installed_suites" in report:
            verify_qualified_rest_suite_plan(root, report)
            artifacts_by_group = report["qualified_installed_suites"]["runs"]
        for group, artifacts in artifacts_by_group.items():
            verify_file(root, artifacts["runner"])
            outcomes = observe_junit(verify_file(root, artifacts["junit"]))
            raw = json.loads(verify_file(root, artifacts["observations"]).read_bytes())
            if "static_recheck" in artifacts:
                outcomes = verify_static_rest_recheck(root, group, artifacts, raw, outcomes)
            elif raw["exit"] != 0:
                raise ValueError(f"REST regression installed suite failed for {group}")
            if len(outcomes) != report["installed_suites"][group]["passed"] or any(
                result != ["passed"] for result in outcomes.values()
            ):
                raise ValueError(f"REST regression installed test outcomes differ for {group}")
            suites[group] = (outcomes, raw["cases"])
        for operation, witness in installed.items():
            if "qualified_installed_suites" not in report:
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


def spec_preset_wire_observations(raw, identifiers, normalize):
    cases = deepcopy(raw)
    export = cases["export"]["body"]
    if datetime.fromisoformat(export.pop("exported_at")).utcoffset() is None:
        raise ValueError("The installed preset export lost its timezone")
    return normalize(cases, identifiers)


def verify_spec_preset_control(root, report):
    control = report["qualified_manifest_regression"]
    observed = json.loads(verify_file(root, control["observed"]).read_bytes())
    commit = report["candidate_commit"]
    path = "tests/test_lite_preset_introduction_grants.py"
    blob = git("rev-parse", f"{commit}:{path}").decode().strip()
    source = git("cat-file", "blob", blob).replace(b"\r\n", b"\n")
    expected = {"source_commit": commit, "source_path": path, "git_blob": blob,
                "source_sha256_lf": sha256(source).hexdigest()}
    if any(observed.get(field) != value for field, value in expected.items()):
        raise ValueError("Spec preset control did not use the pinned regression test")
    for edition in ("before", "after"):
        proof = control[edition]
        verify_file(root, proof["log"])
        results = observe_junit(verify_file(root, proof["junit"]))
        suffixes = ("reopen", "start", "review-validation")
        outcomes = {f"test_spec_transition_manifest_matches_published_catalog[{suffix}]": [
            "failure" if edition == "before" and suffix != "review-validation" else "passed"
        ] for suffix in suffixes}
        expected_outcome = {"wheel_sha256": report["wheels"][edition]["sha256"],
                            "exit": 1 if edition == "before" else 0,
                            "passed": 1 if edition == "before" else 3,
                            "failed": 2 if edition == "before" else 0}
        if (len(results) != 3 or {name: result for (_, name), result in results.items()} != outcomes
                or observed["outcomes"][edition] != expected_outcome):
            raise ValueError(f"Unexpected installed regression outcomes on the {edition} Spec preset wheel")


def verify_spec_preset_qualified_suites(root, report):
    qualified = report["qualified_suites"]
    verify_file(root, qualified["runner"])
    selection = verify_replayed_test_plan(root, qualified["selection"], report["candidate_commit"],
                                          report["wheels"]["after"], selector_key="suites")
    if set(selection) != {"source", "installed"} or selection.keys() != qualified["runs"].keys():
        raise ValueError("The Spec preset test replay missed an original suite")
    for mode, artifacts in qualified["runs"].items():
        verify_file(root, artifacts["log"])
        recorded = observe_junit(verify_file(root, artifacts["junit"]))
        modules = {junit_identity(path)[0] for path in selection[mode]}
        if ({module for module, _ in recorded} != modules
                or verify_file(root, artifacts["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError(f"The Spec preset test replay changed the {mode} selection")
    return qualified["runs"]


def spec_qualified_wire_inputs(root, report):
    replay = report["qualified_wire"]
    verify_file(root, replay["runner"])
    if replay["observations"].keys() != report["wheels"].keys():
        raise ValueError("The Spec preset wire replay needs both original wheels")
    data = {}
    for stage, proofs in replay["observations"].items():
        metadata = json.loads(verify_file(root, proofs["runtime"]).read_bytes())
        if metadata != {"stage": stage, "installed": installed_members(root, (report["wheels"][stage],)),
                        "original_stores_used": False, "sqlite_integrity": "ok"}:
            raise ValueError(f"Unexpected Spec preset wire runtime for {stage}")
        data[stage] = {key: json.loads(verify_file(root, proofs[key]).read_bytes())
                       for key in ("rest", "ids", "permissions", "openapi")}
        rest = data[stage]["rest"]
        board = rest["fixture.board"]["body"]["id"]
        expected = {"list": "/presets", "export": "/presets/export", "board_permissions": f"/me/permissions?board_id={board}"}
        if {name: (row["method"], row["status"], row["request_path"]) for name, row in rest.items() if row["route"]} != {
            name: ("GET", 200, path) for name, path in expected.items()
        }:
            raise ValueError(f"Unexpected Spec preset wire requests for {stage}")
    return data


def verify_spec_preset_manifest(root, entries, normalize, *, verify_artifacts):
    evidence = PRESET_MANIFEST_EVIDENCE.as_posix()
    report = json.loads((root / evidence).read_bytes())
    preceding = json.loads((root / EVIDENCE).read_bytes())
    if report["authority"] != PERMISSION_AUTHORITY or report["wheels"]["before"] != preceding["lite_wheel"]:
        raise ValueError("Spec preset correction provenance differs from the preceding catalog replay")
    routes = {
        "api_routes:community:GET:/api/v1/presets", "api_routes:community:GET:/api/v1/presets/export",
        "api_routes:community:GET:/api/v1/me/permissions",
    }
    linked = {identity for identity, row in entries.items() if evidence in row["evidence"]}
    coverage = report["coverage"]
    prior_gaps = contract_only_operations_at(coverage["input_commit"])
    if (linked != routes | {PERMISSION_AUTHORITY} or coverage["linked_operations"] != sorted(routes)
            or routes & prior_gaps != {coverage["previously_contract_only"]}
            or coverage["previously_contract_only"] != "api_routes:community:GET:/api/v1/me/permissions"
            or len(prior_gaps) != preceding["coverage"]["remaining_contract_only_total"]
            or coverage["remaining_contract_only_total"] != len(prior_gaps) - 1):
        raise ValueError("Spec preset correction witnesses are not bound to their observed routes")
    expected_manifests = {
        "LITE-SPEC-REOPEN/v1": "spec.move.done_to_in_progress",
        "LITE-SPEC-START/v1": "spec.move.review_to_in_progress",
    }
    if report["corrected_manifests"] != expected_manifests:
        raise ValueError("Spec preset correction has undocumented permission changes")
    suite_expectations = {"before": (1, 2), "source": (28, 0), "installed": (25, 0)}
    members = {"core/domain/permissions.py", "okto_pulse_lite-0.4.3.dist-info/RECORD"}
    if (set(report["wheel_delta"]["changed_members"]) != members or report["wheel_delta"]["total_members"] != 1490
            or report["installed_wheel_provenance"]["wheel_sha256"] != report["wheels"]["after"]["sha256"]):
        raise ValueError("Spec preset package member delta is outside its approved scope")
    if verify_artifacts:
        control = report.get("qualified_manifest_regression")
        if control:
            verify_spec_preset_control(root, report)
        files = json.loads(verify_file(root, report["pinned_file_check"]).read_bytes())
        if files["candidate_commit"] != report["candidate_commit"] or any(files[key] for key in (
            "keep_files_requiring_review", "m01_files_requiring_review_beyond_namespace_rewrite", "stale_file_review_ids",
        )):
            raise ValueError("The pinned-file audit does not qualify the Spec preset correction")
        old, new = (verify_file(root, report["wheels"][edition]) for edition in ("before", "after"))
        with ZipFile(old) as before, ZipFile(new) as after:
            names = set(before.namelist())
            if (names != set(after.namelist()) or len(names) != report["wheel_delta"]["total_members"]
                    or {name for name in names if before.read(name) != after.read(name)} != members):
                raise ValueError("The installed Spec permission wheel contains an unexplained member delta")
        qualified_suites = {}
        if "qualified_suites" in report:
            qualified_suites = verify_spec_preset_qualified_suites(root, report)
        else:
            verify_file(root, report["installed_test_runner"])
        for name, (passed, failed) in suite_expectations.items():
            suite = report["tests"][name]
            if name == "before" and control:
                junit = control["before"]["junit"]
            else:
                junit = qualified_suites.get(name, suite)["junit"]
            observations = observe_junit(verify_file(root, junit))
            if Counter(outcome for result in observations.values() for outcome in result) != {
                key: count for key, count in (("passed", passed), ("failure", failed)) if count
            } or suite["passed"] != passed or suite["failed"] != failed:
                raise ValueError(f"Unexpected Spec preset test outcomes: {name}")
        if "qualified_wire" in report:
            data = spec_qualified_wire_inputs(root, report)
        else:
            verify_file(root, report["runner"])
            data = {edition: {key: json.loads(verify_file(root, proof).read_bytes()) for key, proof in proofs.items()}
                    for edition, proofs in report["observations"].items()}
        manifests_before = deepcopy(data["before"]["permissions"])
        for version, leaf in expected_manifests.items():
            manifest = manifests_before[version]
            role = manifest["roles"]["Spec"]
            if manifest["leaf"] != leaf or role != {"declared": True, "effective": False, "historical": False}:
                raise ValueError(f"The preceding installed manifest did not exhibit the recorded divergence: {version}")
            role["declared"] = False
        if manifests_before != data["after"]["permissions"]:
            raise ValueError("The installed correction changed historical or effective permissions")
        wire = {edition: spec_preset_wire_observations(raw["rest"], raw["ids"], normalize)
                for edition, raw in data.items()}
        if wire["before"] != wire["after"] or {case["route"] for case in wire["after"].values()} != {
            key.removeprefix("api_routes:community:GET:") for key in routes
        }:
            raise ValueError("The corrected package changed an observed preset or permission response")
        document = data["after"]["openapi"]
        if data["before"]["openapi"] != document or sum(
            "operationId" in operation for path in document["paths"].values() for operation in path.values()
        ) != report["openapi_operations"]:
            raise ValueError("The corrected package changed the REST document")
    return {
        "corrected_manifests": len(expected_manifests), "observed_rest_operations": len(routes),
        "openapi_operations": report["openapi_operations"], "newly_qualified_operations": 1,
        "remaining_contract_only_operations": report["coverage"]["remaining_contract_only_total"],
    }
