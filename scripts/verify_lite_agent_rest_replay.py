"""Verify native operator administration and the cold Board deletion regression."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import re
from uuid import UUID
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_planning_rest_replay import digest
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, installed_members, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


EVIDENCE = Path("inventory/r5-agent-board-admin-rest-replay.json")
COLD_DELETE_FIX = Path("inventory/r5-cold-board-delete-fix.json")
BOARD_AUTHORITY = "M03/M08/R02/K06/A15"
BOARD_OPERATIONS = {"api_routes:community:GET:/api/v1/boards", "api_routes:community:POST:/api/v1/boards"}
DELETE_OPERATION = "api_routes:community:DELETE:/api/v1/boards/{board_id}"
EXCLUDED_CASES = {"board.delete.control", "board.delete.missing", "board.list.final"}
SHARED_FLAG_REFRESH = {
    "agent.list.catalog.final": {"permission_flags": True},
    "agent.list.work.final": {"permission_flags": True, "permission_overrides": False},
    "agent.get.final": {"permission_flags": True},
    "shares.list.final": {},
}
AUTHENTICATION = {"credential.initial": 200, "credential.old_refused": 401, "credential.new_accepted": 200}


def verify_restart_readbacks(raw, identifiers):
    survivor, = (key for key, label in identifiers.items() if label == "primary-agent")
    for name, layers in SHARED_FLAG_REFRESH.items():
        before, after = (deepcopy(raw[label]) for label in (name, name + ".restart"))
        if layers:
            candidates = after["body"] if isinstance(after["body"], list) else [after["body"]]
            row, = (item for item in candidates if item["id"] == survivor)
            for layer, expected in layers.items():
                if row[layer].pop("card") != {"move": {"in_progress_to_not_started": expected}}:
                    raise ValueError(f"Unexpected published flag migration on restart: {name} {layer}")
        if before != after:
            raise ValueError(f"Administration response changed on restart: {name}")


def normalize_agent_clocks(value):
    if isinstance(value, list):
        for item in value:
            normalize_agent_clocks(item)
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"granted_at", "last_used_at"} and item is not None:
                stamp = datetime.fromisoformat(item)
                value[key] = {"generated_timestamp": True, "aware": stamp.utcoffset() is not None}
            else:
                normalize_agent_clocks(item)


def administration_cases(raw, identifiers, *, lite, normalize):
    verify_restart_readbacks(raw, identifiers)
    cases = deepcopy({name: case for name, case in raw.items() if name not in EXCLUDED_CASES})
    identities = dict(identifiers)
    for name, fixture_name, label in (
        ("agent.list.catalog", "Local Agent", "default-agent"),
        ("board.list.final.restart", "My Board", "default-board"),
    ):
        fixture, = (row for row in cases[name]["body"] if row["name"] == fixture_name)
        UUID(fixture["id"])
        if fixture["id"] in identities:
            raise ValueError(f"The initialized {fixture_name} overlaps an authored fixture")
        identities[fixture["id"]] = label
    for name, case in cases.items():
        body = case["body"]
        normalize_agent_clocks(body)
        if name.startswith("board.create.") or name == "board.list.final.restart":
            for board in body if isinstance(body, list) else [body]:
                defaults = board["settings"]
                if defaults.pop("allow_agent_self_answering") is not lite:
                    raise ValueError("The Board same-author default differs from the authorized R02 replay")
                if board["name"] != "My Board":
                    expected = "warn" if lite else "enforce"
                    if defaults.pop("reviewer_separation_mode") != expected:
                        raise ValueError("The new Board reviewer separation default differs from the matrix")
        if case["route"] and case["method"] == "GET" and isinstance(body, list):
            if any("reveal_once_secret" in row or "api_key" in row or "api_key_hash" in row for row in body):
                raise ValueError(f"Read endpoint revealed a credential: {name}")
    for name in ("agent.create.primary", "agent.create.disposable", "agent.rotate"):
        if cases[name]["body"]["reveal_once_secret"] != "<issued credential>":
            raise ValueError("Reveal-once responses must preserve only the redacted issuance marker")
    return {
        name: {"operation": f"{case['method']}:{case['route']}", "status": case["status"], "response_sha256": digest(case)}
        for name, case in normalize(cases, identities).items()
    }


def verify_qualified_admin_tests(root, report):
    qualified = report.get("qualified_tests")
    if qualified:
        for proof in qualified["runners"].values():
            verify_file(root, proof)
        plan = verify_replayed_test_plan(root, qualified["selection"], report["lite_source_commit"], report["lite_wheel"],
                                         selector_key="suites")
        if plan.keys() != report["tests"].keys() or qualified["test_suites"].keys() != plan.keys():
            raise ValueError("The Agent administration test replay missed an original suite")
        capture = json.loads(verify_file(root, qualified["capture"]).read_bytes())
        if capture["exit"] != 0 or capture["suite"] != [path.removeprefix("tests/") for path in plan["installed"]]:
            raise ValueError("The installed Agent administration observer used different selectors")
    else:
        plan = {}
    test_proofs = qualified["test_suites"] if qualified else report["tests"]
    for name, proof in test_proofs.items():
        outcomes = observe_junit(verify_file(root, proof["junit"]))
        if Counter(outcome for result in outcomes.values() for outcome in result) != {"passed": report["tests"][name]["passed"]}:
            raise ValueError(f"Agent administration test results differ for {name}")
        if not qualified:
            continue
        verify_file(root, proof["log"])
        modules = {junit_identity(selector.partition("::")[0])[0] for selector in plan[name]}
        if ({module for module, _ in outcomes} != modules
                or verify_file(root, proof["terminal"]).read_text(encoding="utf-8-sig").strip() != "0"):
            raise ValueError(f"The Agent administration test replay changed the {name} selection")
        if name == "source_origin" and set(outcomes) != {junit_identity(selector) for selector in plan[name]}:
            raise ValueError("The Agent administration source origin witness changed")


def verify_admin_replay_runtimes(root, report, fresh):
    for proof in fresh["runners"].values():
        verify_file(root, proof)
    wheels = {"tagged": list(report["tagged_wheels"].values()), "lite": [report["lite_wheel"]]}
    if fresh["runtime"].keys() != wheels.keys() or fresh["observations"].keys() != wheels.keys():
        raise ValueError("The Agent administration replay needs both installed editions")
    for edition, proof in fresh["runtime"].items():
        metadata = json.loads(verify_file(root, proof).read_bytes())
        if metadata != {"edition": edition, "installed": installed_members(root, wheels[edition]),
                        "original_stores_used": False, "sqlite_integrity": "ok"}:
            raise ValueError(f"Unexpected Agent administration runtime for {edition}")


def verify_qualified_recovery(root, mode, artifacts, roles):
    metadata = json.loads(verify_file(root, artifacts["schedule"]).read_bytes())
    original, now, due = (datetime.fromisoformat(metadata[field]) for field in ("original", "observed_now", "tested_due"))
    expected = due > now if mode == "before_due" else original == due and due <= now
    if metadata["fixture_copy"] is not True or not expected:
        raise ValueError(f"The Board Graph recovery schedule differs from the controlled fixture: {mode}")
    readbacks = json.loads(verify_file(root, artifacts["readbacks"]).read_bytes())
    if set(readbacks) != {"surviving grant", "surviving share"}:
        raise ValueError(f"Unexpected retained readbacks after the Board Graph recovery: {mode}")
    work = roles["work-board"]
    for name, path, role in (("surviving grant", f"/agents/board/{work}", "primary-agent"),
                             ("surviving share", f"/boards/{work}/shares", "primary-share")):
        observed = readbacks[name]
        item, = observed["body"]
        if (observed["method"], observed["route"], observed["status"], item["id"]) != ("GET", path, 200, roles[role]):
            raise ValueError(f"Unexpected {name} after the Board Graph recovery: {mode}")
        if name == "surviving share" and item["permission"] != "editor":
            raise ValueError(f"Board Graph recovery changed the surviving share: {mode}")


def verify_agent_admin_rest(root, routes, entries, matrix, normalize, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-card-spec-native-rest-replay.json").read_bytes())
    if any(report[key] != preceding[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")):
        raise ValueError("Agent administration uses a different pinned or Lite runtime")
    if any(matrix[key]["disposition"] != "MODIFY" or matrix[key]["authority"] != BOARD_AUTHORITY
           for key in BOARD_OPERATIONS) or matrix[DELETE_OPERATION]["disposition"] != "KEEP":
        raise ValueError("Board administration authority changed")
    cases = report["paired_cases"]
    linked = {"api_routes:community:" + case["operation"] for case in cases.values()}
    actual = {identity for identity, row in entries.items() if EVIDENCE.as_posix() in row["evidence"]}
    prior = contract_only_operations_at(report["coverage"]["input_commit"])
    if (len(cases) != 50 or len(linked) != 16 or linked != actual or not linked <= routes.keys()
            or not linked <= prior or DELETE_OPERATION not in prior or DELETE_OPERATION in linked
            or report["coverage"]["linked_operations"] != sorted(linked)
            or report["coverage"]["remaining_contract_only_total"] != len(prior) - len(linked)):
        raise ValueError("Agent administration evidence did not qualify the intended retained operations")
    if report["lite_credential_statuses"] != AUTHENTICATION:
        raise ValueError("The Lite credential rotation probe did not distinguish the old and new keys")
    if {name: suite["passed"] for name, suite in report["tests"].items()} != {"installed": 65, "source_origin": 1}:
        raise ValueError("The Agent administration test selections do not match the executed suites")
    expected_delete = {
        "tagged": {"status": 204, "board_rows": 0, "pending_jobs": 0, "survivor_rows": 1, "global_binding_exists": True},
        "lite": {"status": 500, "board_rows": 0, "pending_jobs": 1, "survivor_rows": 1, "global_binding_exists": False},
    }
    cold_delete = report["cold_delete"]
    if cold_delete["observed"] != expected_delete or cold_delete["operation"] != DELETE_OPERATION:
        raise ValueError("The cold Board deletion regression must remain visible")
    recovery = cold_delete["explicit_init_recovery"]
    if set(recovery) != {"before_due", "after_due"}:
        raise ValueError("Both scheduled retry observations are required")
    for name, pending in (("before_due", 1), ("after_due", 0)):
        outcome = recovery[name]["result"]
        if (outcome["after_restart"] != {"pending_erasure_jobs": pending, "deleted_board_rows": 0,
                                        "surviving_board_rows": 1}
                or not outcome["global_binding_present"] or not outcome["surviving_agent_and_share_verified"]):
            raise ValueError(f"The explicit initialization recovery result differs: {name}")
    if verify_artifacts:
        for artifact in (report["lite_wheel"], *report["tagged_wheels"].values(), *report["runners"]):
            verify_file(root, artifact)
        verify_qualified_admin_tests(root, report)
        fresh = report.get("qualified_replay")
        if fresh:
            verify_admin_replay_runtimes(root, report, fresh)
            lite_ids = json.loads(verify_file(root, fresh["observations"]["lite"]["ids"]).read_bytes())
            recovery_roles = {label: key for key, label in lite_ids.items()}
        observations = fresh["observations"] if fresh else report["observations"]
        for edition, artifacts in observations.items():
            raw = json.loads(verify_file(root, artifacts["raw"]).read_bytes())
            ids = json.loads(verify_file(root, artifacts["ids"]).read_bytes())
            raw_text = json.dumps(raw)
            if re.search(r"dash_[A-Za-z0-9_-]{12,}", raw_text) or administration_cases(
                raw, ids, lite=edition == "lite", normalize=normalize,
            ) != cases:
                raise ValueError(f"Agent administration captures differ or contain an unredacted credential in {edition}")
            cold = json.loads(verify_file(root, artifacts["cold_delete"]).read_bytes())
            auth = json.loads(verify_file(root, artifacts["auth"]).read_bytes())
            if cold != expected_delete[edition] or raw["board.delete.control"]["status"] != cold["status"]:
                raise ValueError(f"Cold deletion outcome differs from its recorded response in {edition}")
            expected = AUTHENTICATION if edition == "lite" else {}
            if auth != expected or any(raw[name]["status"] != status for name, status in expected.items()):
                raise ValueError(f"Agent key lifecycle outcomes differ in {edition}")
        for name, observation in recovery.items():
            artifacts = fresh["explicit_init_recovery"][name] if fresh else observation
            if fresh:
                verify_qualified_recovery(root, name, artifacts, recovery_roles)
            if json.loads(verify_file(root, artifacts["capture"]).read_bytes()) != observation["result"]:
                raise ValueError(f"Recorded Board Graph recovery differs: {name}")
    return {"paired_cases": len(cases), "newly_qualified_operations": len(linked),
            "remaining_contract_only_operations": report["coverage"]["remaining_contract_only_total"],
            "cold_board_delete_regressions": 1, "installed_test_passes": report["tests"]["installed"]["passed"]}


def verify_cold_board_delete_fix(root, entries, matrix, *, verify_artifacts):
    report = json.loads((root / COLD_DELETE_FIX).read_bytes())
    prior = json.loads((root / EVIDENCE).read_bytes())
    if report["baseline_evidence"] != EVIDENCE.as_posix() or report["tags"] != prior["tags"]:
        raise ValueError("Cold Board deletion must use the same pinned baseline")
    if matrix[DELETE_OPERATION]["disposition"] != "KEEP" or report["qualified_operation"] != DELETE_OPERATION:
        raise ValueError("Cold Board deletion fixes startup without changing the retained operation")
    linked = {identity for identity, row in entries.items() if COLD_DELETE_FIX.as_posix() in row["evidence"]}
    if linked != {DELETE_OPERATION} or DELETE_OPERATION not in contract_only_operations_at(report["input_commit"]):
        raise ValueError("Cold Board deletion evidence must qualify the previously untested operation")
    observations = report["observations"]
    expected = prior["cold_delete"]["observed"]["tagged"]
    deletions = {
        name: {"method": "DELETE", "route": DELETE_OPERATION.split(":", 3)[-1], "status": status, "body": body}
        for name, status, body in (
            ("board.delete", 204, None),
            ("board.delete.missing", 404, {"detail": "Board not found"}),
            ("board.delete.restart", 404, {"detail": "Board not found"}),
        )
    }
    for edition in ("tagged", "lite"):
        result = observations[edition]["result"]
        if result != {
            "explicit_init_before_serve": edition == "tagged",
            "after_delete": expected,
            "deletions": deletions,
            "surviving_board_after_restart": True,
            "global_binding_unchanged_after_restart": True,
        }:
            raise ValueError(f"Cold Board deletion or its restart readback failed in {edition}")
        if verify_artifacts and json.loads(verify_file(root, observations[edition]["capture"]).read_bytes()) != result:
            raise ValueError(f"Cold Board deletion differed from its captured observation in {edition}")
    stale_execution = report["shared_outbox_observation"]
    if stale_execution["occurrences"] != {"tagged": 1, "lite": 1}:
        raise ValueError("The retained outbox warning must be recorded for both editions")
    if verify_artifacts:
        verify_file(root, report["runner"])
        if json.loads(verify_file(root, stale_execution["capture"]).read_bytes()) != stale_execution["occurrences"]:
            raise ValueError("Outbox warning counts differ from the redacted capture")
        with ZipFile(verify_file(root, report["lite_wheel"])) as wheel:
            source = wheel.read("pulse_lite/main.py").replace(b"\r\n", b"\n")
            if source != git("show", f"{report['lite_source_commit']}:src/pulse_lite/main.py"):
                raise ValueError("The installed wheel does not contain the committed startup fix")
        tests = report["installed_tests"]
        junit_proof, smoke_proof = tests["junit"], report["installed_smoke"]
        fresh = report.get("qualified_replay")
        if fresh:
            verify_file(root, fresh["runner"])
            installed = fresh["installed_tests"]
            verify_file(root, installed["runner"])
            plan = verify_replayed_test_plan(
                root, installed["selection"], report["lite_source_commit"], report["lite_wheel"], selector_key="suites"
            )
            observed = json.loads(verify_file(root, installed["observed"]).read_bytes())
            if (plan != {"init-tests": tests["suite"]} or observed["exit"] != 0
                    or observed["suite"] != [Path(path).name for path in tests["suite"]]):
                raise ValueError("The fresh Board deletion replay used an unexpected test selection")
            warning_logs = fresh["outbox"]["phase_one_logs"]
            counts = {
                edition: verify_file(root, warning_logs[edition]).read_bytes().count(stale_execution["message"].encode())
                for edition in ("tagged", "lite")
            }
            if fresh["outbox"]["occurrences"] != counts:
                raise ValueError("Fresh outbox warning counts differ from the runtime logs")
            junit_proof, smoke_proof = installed["junit"], fresh["installed_smoke"]
        junit = observe_junit(verify_file(root, junit_proof))
        if Counter(outcome for result in junit.values() for outcome in result) != {"passed": tests["passed"]}:
            raise ValueError("The installed startup and graph test results differ from the capture")
        smoke = json.loads(verify_file(root, smoke_proof).read_bytes())
        if (smoke["provenance"]["wheel_sha256"] != report["lite_wheel"]["sha256"]
                or not all(smoke[key] for key in ("cold_board_deletion_verified", "restart", "init", "full_backup_restored"))
                or (smoke["runtime"]["tools"], smoke["runtime"]["resources"]) != (19, 8)):
            raise ValueError("The installed release smoke failed or used a different wheel")
    return {
        "paired_delete_cases": len(deletions),
        "installed_test_passes": report["installed_tests"]["passed"],
        "newly_qualified_operations": len(linked),
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(row["evidence"]) == CONTRACT_REPORTS
            for identity, row in entries.items()
        ),
    }
