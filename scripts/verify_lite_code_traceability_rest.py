"""Verify installed traceability mutations, persisted reads, and agent admission."""

from collections import Counter
import json
from pathlib import Path
import re

from lite_operational_gate_inventory import RECEIPT_CONTENT_PAIRED_EVIDENCE
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-code-traceability-rest-replay.json")
BOARD = "/api/v1/boards/{board_id}"
MODIFIED = {
    f"GET:{BOARD}/code-investigation-receipts",
    f"GET:{BOARD}/code-traceability-projection",
    f"POST:{BOARD}/code-investigations/{{request_id}}/receipts",
}
RETAINED = {
    f"DELETE:{BOARD}/specs/{{spec_id}}/code-evidence/{{evidence_id}}/disposition",
    f"GET:{BOARD}/implementation-targets/{{target_id}}",
    f"POST:{BOARD}/code-evidence/{{evidence_id}}/revoke",
    f"POST:{BOARD}/code-investigation-receipts/{{receipt_id}}/revoke",
}
REST_WITNESSES = {
    "disposition.stale": (409, "code_evidence_link_invalid"),
    "disposition.clear": (200, None),
    "disposition.repeat": (409, "code_evidence_link_invalid"),
    "target.get": (200, None),
    "target.peer": (404, "not_found"),
    "evidence.revoke": (200, None),
    "evidence.revoke.replay": (200, None),
    "evidence.peer": (409, "code_evidence_link_invalid"),
    "receipt.revoke": (200, None),
    "receipt.revoke.replay": (200, None),
    "receipt.peer": (409, "code_investigation_request_not_found"),
    "receipts.empty": (200, None),
    "receipts.list": (200, None),
    "receipts.outcome": (200, None),
    "receipts.peer": (200, None),
    "projection.before": (200, None),
    "projection.evidence": (200, None),
    "projection.cleared": (200, None),
    "projection.final": (200, None),
    "projection.key.assigned": (200, None),
    "receipts.key.assigned": (200, None),
}
PERSISTED = ("projection.final", "receipts.final", "fixture.evidence.final", "fixture.receipt.final", "target.get")
AUTHORITY = "M02/M14/A1-01/A1-02"
EXECUTION = f"POST:{BOARD}/cards/{{card_id}}/implementation-targets/{{target_id}}/execution-receipts"
RECEIPT_CONTENT_GATES = {
    "board_setting:code_traceability.receipt_content",
    "gate_contract:code_evidence_receipt_content",
}
RECEIPT_CONTENT_ROUTES = {
    f"api_routes:community:{operation}" for operation in (
        f"GET:{BOARD}/code-evidence",
        f"GET:{BOARD}/code-evidence/{{evidence_id}}",
        f"POST:{BOARD}/code-evidence",
        f"POST:{BOARD}/code-evidence/{{evidence_id}}/supersede",
    )
}


def verify_receipt_content_restart(root, gates, entries, *, verify_artifacts):
    evidence = RECEIPT_CONTENT_PAIRED_EVIDENCE
    report = json.loads((root / evidence).read_bytes())
    prior = json.loads((root / EVIDENCE).read_bytes())
    lite = json.loads((root / "inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())
    require(report["tags"] == prior["tags"] and report["lite_source_commit"] == lite["source_commit"],
            "The paired receipt policy replay used different source revisions")
    require(set(report["editions"]) == {"baseline", "lite"}
            and set(report["coverage_bindings"]) == RECEIPT_CONTENT_GATES | RECEIPT_CONTENT_ROUTES
            and {identity for identity, row in entries.items() if evidence in row["evidence"]}
            == RECEIPT_CONTENT_GATES | RECEIPT_CONTENT_ROUTES,
            "The receipt policy replay has incomplete or unrelated inventory links")
    require(all(evidence in gates[identity]["test_evidence"].split("; ") for identity in RECEIPT_CONTENT_GATES),
            "The paired receipt policy outcome is missing from the gate matrix")

    qualified = report.get("qualified_replay")
    if verify_artifacts and qualified:
        require(qualified["editions"].keys() == report["editions"].keys(),
                "The receipt policy repeat omitted an installed edition")
    modes = {"edited": "safe_excerpt", "control": "safe_excerpt"}
    for edition, run in report["editions"].items():
        tagged = edition == "baseline"
        denied, created, superseded = ("error", "success", "success") if tagged else (409, 201, 200)
        denial = {"wire_outcome": denied, "code": "code_evidence_submission_failed",
                  "reason": "excerpt_forbidden_by_receipt_content"}
        expected = {
            "initial": {"modes": modes, "excerpt_admission": dict.fromkeys(modes, created),
                        "saved_mode": "metadata_only"},
            "restricted_after_restart": {
                "modes": {**modes, "edited": "metadata_only"},
                "refused": dict.fromkeys(("same_request", "fresh_request", "supersede"), denial),
                "metadata_admission": created, "metadata_reused_receipt": True,
                "historical_excerpt_unchanged": True, "control_excerpt_admission": created, "saved_mode": "safe_excerpt",
            },
            "restored_after_restart": {
                "modes": modes, "same_request_admission": created, "same_request_replayed_original": True,
                "fresh_request_admission": created, "supersede_with_same_receipt": denied,
                "retained_supersede_reason": "new_receipt_required_for_supersession",
                "supersede_with_new_receipt": superseded, "historical_excerpt_preserved": True,
                "historical_status": "superseded", "replacement_link_persisted": True,
                "metadata_unchanged": True, "edited_evidence_records": 4,
            },
        }
        replay = run["result"]
        wanted_wheels = list(prior["tagged_wheels"].values()) if tagged else [lite["wheel"]]
        require(replay["edition"] == edition and replay["wheels"] == wanted_wheels
                and replay["receipt_transport"] == ("native_mcp" if tagged else "native_rest")
                and replay["evidence_transport"] == ("native_mcp_writes_rest_reads" if tagged else "native_rest")
                and replay["server_processes"] == 3
                and len(run["server_logs"]) == len(set(run["process_ids"])) == len(run["process_ids"]) == 3
                and replay["original_stores_used"] is False and replay["byte_verified_python_members"] > 0,
                f"Unexpected installed receipt fixture for {edition}")
        require(replay["observations"] == expected, f"Receipt restart outcome differs for {edition}")
        if verify_artifacts:
            require(json.loads(verify_file(root, run["observations"]).read_bytes()) == replay,
                    f"Receipt policy runtime observations changed for {edition}")
            artifacts = qualified["editions"][edition] if qualified else run
            if qualified:
                require(json.loads(verify_file(root, artifacts["observations"]).read_bytes()) == replay,
                        f"The repeated receipt policy observations differ for {edition}")
            require(verify_file(root, artifacts["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"Receipt policy replay returned an error for {edition}")
            verify_file(root, artifacts["log"])
            processes = set()
            for log in artifacts["server_logs"]:
                path = verify_file(root, log)
                if qualified:
                    output = path.read_bytes()
                    started = set(re.findall(rb"Started server process \[(\d+)\]", output))
                    stopped = set(re.findall(rb"Finished server process \[(\d+)\]", output))
                    require(len(started) == 1 and started == stopped,
                            f"A receipt policy process did not complete: {log['path']}")
                    processes.update(started)
            if qualified:
                require(len(artifacts["server_logs"]) == len(processes) == 3,
                        f"The reproduced receipt fixture did not use three processes for {edition}")
                for wheel in wanted_wheels:
                    verify_file(root, wheel)
    if verify_artifacts:
        for runner in report["runners"]:
            verify_file(root, runner)
        if qualified:
            for runner in qualified["runners"]:
                verify_file(root, runner)
            denied = json.loads(verify_file(root, qualified["tagged_rest_refusal"]).read_bytes())["cases"]
            for subject in ("spec", "card"):
                refusal = denied[f"{subject}-1.capture.agent_denied"]
                require(refusal["status"] == 403
                        and refusal["body"]["detail"]["code"] == "code_investigation_actor_kind_required",
                        f"The tagged REST denial differs for {subject} receipt capture")
        else:
            for witness in report["earlier_observations"].values():
                verify_file(root, witness)
        regression = qualified["source_regression"] if qualified else report["source_regression"]
        observed = observe_junit(verify_file(root, regression["junit"]))
        require(observed == {("tests.test_code_traceability_rest", "test_saved_board_receipt_content_controls_real_evidence_writes"): ["passed"]},
                "The receipt policy source regression did not pass")
        verify_file(root, regression["log"])
    return {"editions": len(report["editions"]), "processes": 6, "policy_refusals_after_restart": 6,
            "same_receipt_supersession_refusals": 2, "admitted_after_restoring": 6, "matched_history": True}


def edition_observation(initial, restarted, *, lite):
    cases = {**initial["cases"], **restarted["cases"]}
    ids = {label: identity for identity, label in initial["identities"].items()}

    def body(name):
        return cases[name]["body"]

    def outcome(name):
        return cases[name]["status"], body(name).get("detail", {}).get("code")

    require(all(outcome(name) == expected for name, expected in REST_WITNESSES.items()),
            "Traceability HTTP response or typed error differs from the witness")
    for name in PERSISTED:
        require(cases[name] == cases[name + ".restart"], f"Traceability restart changed {name}")
    require(body("projection.key.assigned") == body("projection.final")
            and body("receipts.key.assigned") == body("receipts.final"),
            "An assigned key returned a different traceability read")
    require(outcome("projection.key.unassigned") == (404, "not_found")
            and outcome("receipts.key.unassigned") == ((404, "not_found") if lite else (200, None)),
            "The observed Board admission differs")
    require(outcome("execution.rest.agent") == (403, "code_investigation_actor_kind_required"),
            "Target execution denial has changed and needs a new qualification")

    receipt_facts = []
    for label, kind in (("spec-1", "spec"), ("card-1", "card")):
        if lite:
            require(outcome(f"{label}.capture.human_denied") == (403, "code_investigation_actor_kind_required")
                    and outcome(f"{label}.invalid_challenge") == (409, "code_investigation_challenge_invalid")
                    and outcome(f"{label}.capture") == (201, None)
                    and outcome(f"{label}.replay") == (201, None), f"Lite admission failed for {kind}")
            captured, replayed = (body(f"{label}.{action}") for action in ("capture", "replay"))
        else:
            require(outcome(f"{label}.capture.agent_denied") == (403, "code_investigation_actor_kind_required"),
                    f"Tagged REST unexpectedly admitted {kind} receipt")
            tool_names = {cases[f"{label}.{name}"]["tool"] for name in ("mcp_capture", "mcp_replay")}
            require(tool_names == {"okto_pulse_submit_code_investigation_receipt"}, "Wrong baseline MCP witness")
            captured, replayed = (body(f"{label}.{action}") for action in ("mcp_capture", "mcp_replay"))
        require(captured["replayed"] is False and replayed == {**captured, "replayed": True},
                f"The {kind} receipt retry produced another record")
        receipt = captured["receipt"]
        require(receipt["id"] == ids[f"{label}.receipt"] and receipt["subject_id"] == ids[kind]
                and receipt["source_ref"] == ids[f"{label}.source"], f"The {kind} receipt belongs to the wrong scope")
        facts = tuple(receipt[key] for key in (
            "subject_type", "subject_version", "contextual_outcome", "acceptance_status", "trust_level", "generation",
        ))
        require(facts == (kind, 1, "evidence_applicable", "accepted", "single_attestation", 1),
                f"The {kind} receipt facts differ")
        receipt_facts.append(list(facts))

    for name in ("receipts.list", "receipts.final", "receipts.outcome"):
        require([item["id"] for item in body(name)["items"]] == [ids["spec-1.receipt"]]
                and not body(name)["has_more"], f"{name} lost the receipt or exposed the Card receipt")
    require(body("receipts.outcome")["limit"] == 1 and not any(
        body(name)["items"] for name in ("receipts.empty", "receipts.peer")
    ), "Receipt filtering or empty Board read returned unexpected items")
    before_disposition, cleared = body("fixture.disposition"), body("disposition.clear")
    require(before_disposition["disposition"]["id"] == cleared["disposition"]["id"] == ids["disposition"]
            and before_disposition["disposition"]["active"] and not cleared["disposition"]["active"]
            and cleared["spec_version"] == before_disposition["spec_version"] + 1
            and body("disposition.stale")["detail"]["details"]["reason"] == "spec_version_conflict"
            and body("disposition.repeat")["detail"]["details"]["reason"] == "active_disposition_not_found",
            "The disposition clear failed to respect version and active state")
    target = body("target.get")
    require(target["id"] == ids["target"] and target["card_id"] == ids["card"]
            and target["source_ref"] == ids["card-1.source"] and target["relative_path_hint"] == "src/module.py",
            "The implementation target is outside the expected scope")
    require(body("evidence.revoke")["evidence"]["id"] == ids["evidence"]
            and body("evidence.revoke")["replayed"] is False
            and body("evidence.revoke.replay") == {**body("evidence.revoke"), "replayed": True}
            and body("fixture.evidence.final")["lifecycle_status"] == "revoked",
            "Evidence revocation was lost or repeated as a mutation")
    require(body("receipt.revoke") == body("receipt.revoke.replay")
            and body("receipt.revoke")["receipt_id"] == ids["spec-1.receipt"]
            and body("fixture.receipt.final")["currentness"] == "revoked",
            "Receipt revocation was lost or repeated as a mutation")
    empty, active, cleared_projection, final = (
        body(f"projection.{label}") for label in ("before", "evidence", "cleared", "final")
    )
    require(empty["evidence"] == [] and active["direct_evidence_ids"] == [ids["evidence"]]
            and cleared_projection["dispositions"] == [
                {"id": ids["disposition"], "evidence_id": ids["evidence"], "disposition": "not_relevant", "active": False}
            ]
            and final["direct_evidence_ids"] == []
            and [item["lifecycle_status"] for item in final["evidence"]] == ["revoked"]
            and {head["current_receipt_id"] for head in final["heads"]} == {
                ids["spec-1.receipt"], ids["card-1.receipt"]
            }
            and {head["state"] for head in final["heads"]} == {"current"}
            and {key: final["counts"][key] for key in ("receipts", "evidence", "dispositions", "targets", "executions")}
            == {"receipts": 2, "evidence": 1, "dispositions": 1, "targets": 1, "executions": 0},
            "The final projection did not retain the expected audit rows and target")
    covered = {
        f"{cases[name]['method']}:{cases[name]['route']}"
        for name in (*REST_WITNESSES, "card-1.capture" if lite else "card-1.capture.agent_denied")
    }
    require(covered == RETAINED | MODIFIED, "Qualified operations do not match their route witnesses")
    return {
        "paired_rest_cases": len(REST_WITNESSES),
        "stable_reads_after_restart": len(PERSISTED),
        "receipt_facts": receipt_facts,
        "receipt_write_transport": "REST" if lite else "MCP",
        "unassigned_key_receipt_list_http": outcome("receipts.key.unassigned")[0],
        "receipt_detail_currentness": "revoked",
        "projected_head_state": "current",
        "target_execution_agent_http": 403,
    }


def verify_code_traceability_rest(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    predecessor = json.loads((root / "inventory/r5-planning-authoring-rest-replay.json").read_bytes())
    require(all(report[key] == predecessor[key] for key in (
        "tags", "tagged_wheels", "lite_source_commit", "lite_wheel",
    )), "Traceability used different tagged or candidate wheels")
    required = {"api_routes:community:" + operation for operation in RETAINED | MODIFIED}
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    require(set(report["operations"]) == required == linked
            and required <= contract_only_operations_at(report["input_commit"])
            and required <= routes.keys(), "The traceability report links operations outside its audited scope")
    for identity in required:
        modified = identity.removeprefix("api_routes:community:") in MODIFIED
        require(matrix[identity]["disposition"] == ("MODIFY" if modified else "KEEP")
                and matrix[identity]["authority"] == (AUTHORITY if modified else "DEFAULT KEEP"),
                f"Unexpected traceability matrix authority for {identity}")
    require(set(report["editions"]) == {"tagged", "lite"}, "Both installed editions are required")
    if verify_artifacts:
        for runner in report["runners"]:
            verify_file(root, runner)
        replay = report.get("qualified_replay")
        tests = report["installed_tests"]
        junit, route_observations = tests["junit"], tests["route_observations"]
        if replay:
            for runner in replay["runners"]:
                verify_file(root, runner)
            plan = verify_replayed_test_plan(
                root, replay["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            require(plan == tests["suites"], "The installed traceability test selection changed")
            for name, label in (("installed", "observed"), ("execution", "route_observations")):
                observation = json.loads(verify_file(root, replay[label]).read_bytes())
                require(observation["exit"] == 0 and observation["suite"] == plan[name],
                        f"The observed traceability suite changed: {name}")
            executions = observe_junit(verify_file(root, replay["execution_junit"]))
            require(Counter(result for outcomes in executions.values() for result in outcomes) == {"passed": 2},
                    "The execution dispatch probes did not both pass")
            require(replay["observations"].keys() == report["editions"].keys(),
                    "The traceability replay omitted an installed edition")
            junit, route_observations = replay["junit"], replay["route_observations"]
        for edition, proofs in report["editions"].items():
            captures = replay["observations"][edition] if replay else proofs
            initial, restarted = (
                json.loads(verify_file(root, captures[key]).read_bytes()) for key in ("initial", "restart")
            )
            if edition_observation(initial, restarted, lite=edition == "lite") != proofs["result"]:
                raise ValueError(f"Traceability observations changed in {edition}")
        observed = observe_junit(verify_file(root, junit))
        require(Counter(result for outcomes in observed.values() for result in outcomes)
                == {"passed": report["installed_tests"]["passed"]}, "Installed traceability test results differ")
        dispatches = json.loads(verify_file(root, route_observations).read_bytes())
        positive_execution = {
            test for test, calls in dispatches["cases"].items()
            if any(call["operation"] == EXECUTION and call["status"] == 200 for call in calls)
        }
        require(dispatches["exit"] == 0 and positive_execution == {
            f"test_code_traceability_rest::test_saved_board_code_traceability_controls_card_completion[{surface}]"
            for surface in ("rest", "mcp")
        }, "The dispatched execution tests differ from the isolated fixture witnesses")
    return {
        "newly_qualified_operations": len(required),
        "paired_rest_cases": len(REST_WITNESSES),
        "stable_reads_after_restart_per_edition": len(PERSISTED),
        "installed_test_passes": report["installed_tests"]["passed"],
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
    }


def verify_target_execution_credential_replay(root, routes, matrix, *, verify_artifacts):
    proof = root / "inventory/r5-target-execution-credential-replay.json"
    report = json.loads(proof.read_bytes())
    identity = "api_routes:community:" + EXECUTION
    tool = "okto_pulse_submit_implementation_target_execution_receipt"
    credentials = ("no_key", "unrecognized_key", "assigned_key")
    denial = "code_investigation_actor_kind_required"
    operation = EXECUTION.split(":", 1)[1]
    require(report["operation"] == EXECUTION and report["removed_mcp_tool"] == tool
            and identity in routes and identity in contract_only_operations_at(report["input_commit"])
            and matrix["mcp_tools:core:" + tool]["disposition"] == "REMOVE",
            "Execution replay must preserve the REST operation and the authorized R03 MCP removal")
    require(set(report["editions"]) == {"tagged", "lite"}
            and report["stock_rest"] == {
                "http_status": 403, "code": denial, "credential_conditions": list(credentials),
                "cases_per_edition": 6, "writes_from_denied_requests": 0,
            }
            and report["retained_lite_tests"]["passed"] == 2,
            "Stock credential paths or retained execution tests are incomplete")
    if verify_artifacts:
        for runner in (*report["runners"], *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, runner)
        observations = report["editions"]
        tests = report["retained_lite_tests"]
        fresh = report.get("qualified_replay")
        if fresh:
            for runner in fresh["runners"]:
                verify_file(root, runner)
            selector, = (runner for runner in report["runners"] if Path(runner["path"]).name == "execution.txt")
            expected = verify_file(root, selector).read_text(encoding="utf-8-sig").splitlines()
            plan = verify_replayed_test_plan(
                root, fresh["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            require(plan == {"execution": expected}, "The retained execution test selection changed")
            observations, tests = fresh["observations"], fresh["tests"]
            require(observations.keys() == report["editions"].keys(),
                    "The execution credential replay omitted an installed edition")
        for edition, captures in observations.items():
            initial, restart, state = (json.loads(verify_file(root, captures[label]).read_bytes())
                                       for label in ("initial", "restart", "state"))
            for phase, execution in (("initial", initial), ("restart", restart)):
                for credential in credentials:
                    response = execution["cases"][f"{phase}.rest.{credential}"]
                    require((response["method"], response["route"], response["status"],
                             response["body"]["detail"]["code"]) == ("POST", operation, 403, denial),
                            f"Stock {edition} execution accepted or misclassified {credential} during {phase}")
            tagged = edition == "tagged"
            require(initial["checks"]["mcp_exposure"] == {
                "tool_registered": tagged, "tool_count": 290 if tagged else 19,
            }, f"Execution tool exposure changed for {edition}")
            ledger = restart["checks"]["persisted"]
            require(ledger == state["after"] and len(ledger["rows"]) == len(ledger["events"]) == int(tagged),
                    f"Execution ledger or outbox changed after denial and restart in {edition}")
            if tagged:
                execution = initial["checks"]["tagged_tool"]
                first = execution["initial"]
                record = first["record"]
                event = ledger["events"][0]
                require(first["replayed"] is False and execution["replay"] == {**first, "replayed": True}
                        and record["id"] == ledger["rows"][0][0] == event["execution_record_id"]
                        and record["target_id"] == event["target_id"] == state["fields"]["target_id"]
                        and record["payload_sha256"] == event["payload_sha256"]
                        and record["result_investigation_receipt_id"]
                        == event["result_investigation_receipt_id"] == state["intent"]["result_investigation_receipt_id"],
                        "Tagged execution did not retain one idempotent receipt and matching audit event")
        outcomes = observe_junit(verify_file(root, tests["junit"]))
        require(Counter(result for variants in outcomes.values() for result in variants) == {"passed": 2},
                "Retained Lite execution fixture outcomes changed")
        dispatch = json.loads(verify_file(root, tests["observed_routes"]).read_bytes())
        if fresh:
            require(dispatch["suite"] == plan["execution"], "The installed execution dispatch used a different selector")
        executions = [row for case in dispatch["cases"].values() for row in case if row["operation"] == EXECUTION]
        require(dispatch["exit"] == 0 and len(executions) == 2
                and all((row["status"], row["requests"], row["module"])
                        == (200, 1, "pulse_lite.api.code_traceability") for row in executions),
                "Installed fixture no longer reaches the retained Lite execution route")
    return {
        "stock_rest_denials_per_edition": 6,
        "tagged_mcp_persisted_receipts": 1,
        "lite_public_mcp_tool_removed": True,
        "retained_lite_handler_fixture_tests": 2,
        "stock_rest_positive_replay": False,
    }
