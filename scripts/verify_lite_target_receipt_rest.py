"""Verify the scoped local REST admission for both optional target receipts."""

from collections import Counter
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_code_traceability_rest import AUTHORITY, BOARD, EXECUTION
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json


REPORT = "inventory/r5-target-receipt-rest-admission.json"
RESOLUTION = f"POST:{BOARD}/cards/{{card_id}}/implementation-targets/{{target_id}}/resolution-receipts"
OPERATIONS = {"resolution": RESOLUTION, "execution": EXECUTION}
MODULES = {"pulse_lite/api/auth_deps.py", "pulse_lite/api/code_traceability.py"}
TEST = "tests/test_code_traceability_rest.py"
EXPECTED_MEMBERS = MODULES | {"okto_pulse_lite-0.4.3.dist-info/RECORD"}
CREDENTIALS = {"no_key": 403, "invalid_key": 401, "unassigned_key": 404, "assigned": 200, "repeat": 200}
RETAINED_SUITE = ["test_code_traceability_rest.py", "test_code_traceability_transport_parity.py"]


def check_receipts(raw):
    cases = raw["cases"]
    persisted = raw["checks"]["persisted"]
    for kind, operation in OPERATIONS.items():
        groups = {
            phase: {condition: cases[f"{kind}.{phase}.{condition}"] for condition in CREDENTIALS}
            for phase in ("initial", "restart")
        }
        for records in groups.values():
            for condition, status in CREDENTIALS.items():
                case = records[condition]
                require(case["method"] + ":" + case["route"] == operation and case["status"] == status,
                        f"The optional {kind} receipt credential check differs for {condition}")
            require(records["no_key"]["body"]["detail"]["code"] == "code_investigation_actor_kind_required"
                    and records["unassigned_key"]["body"]["detail"]["code"] == "not_found",
                    f"The optional {kind} receipt lost its identity or Board admission reason")
        first = groups["initial"]["assigned"]["body"]
        replay = {**first, "replayed": True}
        require(first["replayed"] is False and groups["initial"]["repeat"]["body"] == replay
                and all(groups["restart"][condition]["body"] == replay for condition in ("assigned", "repeat")),
                f"The {kind} receipt replay created or changed a record")
        receipt = first["resolution" if kind == "resolution" else "record"]
        row, = persisted[kind]["rows"]
        event, = persisted[kind]["events"]
        identifier = "resolution_id" if kind == "resolution" else "execution_record_id"
        require(row[0] == event[identifier] == receipt["id"] and event["target_id"] == receipt["target_id"]
                and event["payload_sha256"] == receipt["payload_sha256"] and row[-1] == receipt["submitted_by"],
                f"The {kind} event does not bind the persisted receipt")
    conflict = cases["execution.idempotency_conflict"]
    require(conflict["status"] == 409 and "idempotency" in conflict["body"]["detail"]["code"]
            and raw["checks"]["mcp"] == {"public_tools": 19, "receipt_tools_exposed": []},
            "Execution conflict or the optional receipt transport boundary changed")


def verify_target_receipt_rest(root, routes, matrix, entries, *, verify_artifacts):
    report = read_json(root / REPORT)
    previous = read_json(root / "inventory/r5-installed-agent-guidance.json")
    require(report["previous_wheel"] == previous["wheel"] and report["previous_source"] == previous["product_commit"]
            and report["operations"] == OPERATIONS and report["original_stores_used"] is False,
            "The optional receipt replay used the wrong product or scope")
    changes = git("diff", "--name-only", report["previous_source"], report["source_commit"], "--",
                  "src", "tests", "frontend", "contracts", "pyproject.toml", "uv.lock").decode().splitlines()
    require(set(changes) == {f"src/{path}" for path in MODULES} | {TEST},
            "The optional receipt update changed unrelated sources")
    for operation in OPERATIONS.values():
        identity = "api_routes:community:" + operation
        require(routes[identity]["disposition"] == matrix[identity]["disposition"] == "MODIFY"
                and matrix[identity]["authority"] == AUTHORITY and REPORT in entries[identity]["evidence"],
                f"Missing authorization or qualifying replay for {operation}")
    remaining = {identity for identity, row in entries.items()
                 if identity.startswith("api_routes:community:") and set(row["evidence"]) == CONTRACT_REPORTS}
    before = contract_only_operations_at(report["input_commit"])
    expected_remaining = before - {"api_routes:community:" + EXECUTION}
    require(len(before) == 5 and remaining <= expected_remaining
            and report["contract_only_operations_at_replay"] == sorted(expected_remaining),
            "The receipt replay should qualify only its missing positive REST witness")
    require(report["installed_tests"] == 48 and report["credential_cases"] == 20, "Incomplete receipt qualification")
    if verify_artifacts:
        before_path, current = (verify_file(root, report[label]) for label in ("previous_wheel", "wheel"))
        with ZipFile(before_path) as old, ZipFile(current) as new:
            members = set(old.namelist())
            require(members == set(new.namelist()) and len(members) == 1490
                    and {name for name in members if old.read(name) != new.read(name)} == EXPECTED_MEMBERS,
                    "The receipt wheel changed beyond the authorized REST adapter")
        fresh = report.get("qualified_replay")
        captures = fresh["captures"] if fresh else report["captures"]
        runners = [*report["runners"], *fresh["runners"]] if fresh else report["runners"]
        if fresh:
            plan = verify_replayed_test_plan(
                root, fresh["selection"], report["source_commit"], report["wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            require(plan == {"target-tests": RETAINED_SUITE}, "The retained target receipt test selection changed")
        install = read_json(verify_file(root, captures["installation"]))
        require(install["wheel_sha256"] == report["wheel"]["sha256"] and install["installed_member_count"] == 1489,
                "The receipt fixture used the wrong installed wheel")
        raw = read_json(verify_file(root, captures["http"]))
        check_receipts(raw)
        if fresh:
            initial = raw["cases"]["fixture.card.before_target"]["body"]
            final = raw["cases"]["final.card"]["body"]
            require(all(initial[key] == final[key] for key in ("subject_version", "status")),
                    "Writing or replaying the target receipts changed the Task")
        audited = read_json(root / "inventory/r5-current-release-delta-audit.json")
        require(raw["checks"]["openapi_sha256"] == audited["rest"]["canonical_openapi_sha256"],
                "The local credential adaptation changed the published OpenAPI")
        outcomes = observe_junit(verify_file(root, captures["junit"]))
        require(Counter(outcome for result in outcomes.values() for outcome in result) == {"passed": 48},
                "The receipt test run lost cases or contains a failure")
        observed = read_json(verify_file(root, captures["test_routes"]))
        require(observed["exit"] == 0 and (not fresh or observed["suite"] == RETAINED_SUITE) and any(
            case.endswith("::test_code_evidence_rest_authenticates_active_agent_and_checks_board")
            and {row["operation"] for row in rows if row["status"] == 200} >= set(OPERATIONS.values())
            for case, rows in observed["cases"].items()
        ), "The installed credential regression did not reach both receipt handlers")
        for runner in runners:
            verify_file(root, runner)
    return {"credential_cases": report["credential_cases"], "installed_tests": report["installed_tests"],
            "operations_replayed_after_restart": len(OPERATIONS), "remaining_contract_only_operations": len(remaining)}
