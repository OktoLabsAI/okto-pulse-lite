"""Verify paired cognitive reads and persisted candidate lifecycle operations."""

from collections import Counter
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from verify_lite_rest_regressions import (
    CONTRACT_REPORTS, contract_only_operations_at, installed_members, verify_replayed_test_plan,
)
from verify_lite_standard_followups import require, verify_file, verify_replay_source
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-cognitive-rest-replay.json")
PREFIX = "api_routes:community:"
INVENTORY = "GET:/api/v1/kg/cognitive-effectiveness/inventory"
RETAINED = {
    "GET:/api/v1/kg/cognitive-pending/badges",
    "GET:/api/v1/kg/cognitive-pending/candidate-decisions",
    "GET:/api/v1/kg/{board_id}/cognitive-readiness/metrics",
    "POST:/api/v1/kg/cognitive-pending/candidate-decisions/{candidate_id}/command",
}
COMMANDS = {
    "dismiss": ("dismissed", None, "out_of_scope"),
    "no_action": ("no_action_required", None, "already_documented"),
    "link": ("linked", "dec_existing", None),
    "promote": ("promoted", "decision", None),
}
RESTARTS = {
    "final.candidates", "final.proposed", "final.peer", "final.spec", "final.peer_spec",
    "final.badges", "final.metrics",
}
RETAINED_SUITE = [
    "test_operational_rest_access_hardening.py",
    "test_af29_s3r_rebuild_audit_artifact_adapter.py",
    "test_cognitive_closeout_source_observation.py",
]
MATERIALIZED_SOURCE_SUITE = {
    "upstream/core/tests/test_cognitive_effectiveness_inventory_rkg01.py",
    "upstream/core/tests/test_kg_health_query_batching.py",
}


def normalize(value, identities, field=None):
    if isinstance(value, dict):
        return {normalize(key, identities): normalize(item, identities, key) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize(item, identities, field) for item in value]
    if not isinstance(value, str):
        return value
    if field in {"created_at", "generated_at", "updated_at", "recorded_at"}:
        require(datetime.fromisoformat(value).utcoffset() is not None, f"Invalid replay timestamp in {field}")
        return "<timestamp>"
    for identity, label in identities.items():
        value = value.replace(identity, f"<{label}>")
    return value


def observe(data):
    initial, restarted, inventory = (data[key] for key in ("initial", "restart", "inventory"))
    cases = initial["cases"]
    ids = initial["ids"]
    seed, after_reads, final, after_restart = (data[key] for key in (
        "seed_state", "read_state", "final_state", "restart_state",
    ))

    def body(name):
        return cases[name]["body"]

    def items(name):
        return body(name)["items"]

    def outcome(name):
        return cases[name]["status"], (body(name).get("detail") or {})

    require(seed == after_reads and final == after_restart and seed["pending"] != final["pending"],
            "Cognitive reads changed persisted rows or promotion failed to update the ledger")
    require(seed["candidates"].keys() == final["candidates"].keys(), "A candidate was created or lost by a command")
    changed = {Path(key).stem for key, digest in final["candidates"].items() if digest != seed["candidates"][key]}
    require(changed == {"candidate-" + label for label in COMMANDS}, "Candidate commands changed unrelated records")
    require(set(restarted["cases"]) == RESTARTS
            and all(cases[name] == row for name, row in restarted["cases"].items()),
            "Candidate commands, formal decisions or readiness did not survive restart")

    original = items("candidates.all")
    require(len(original) == 5 and {row["status"] for row in original} == {"proposed"}
            and items("candidates.first") + items("candidates.second") == original[:4]
            and all(body(f"candidates.{page}")["counts"]["total"] == 2 for page in ("first", "second"))
            and [row["candidate_id"] for row in items("candidates.source")] == ["candidate-untouched"]
            and [row["candidate_id"] for row in items("final.proposed")] == ["candidate-untouched"]
            and items("candidates.other_board") == items("final.peer") == [],
            "Candidate list lost source filtering, page counts or Board scoping")
    final_rows = {row["candidate_id"]: row for row in items("final.candidates")}
    identities = {identity: label for label, identity in (ids | inventory["ids"]).items()}
    for label, (status, ref, reason) in COMMANDS.items():
        value = body(f"command.{label}")
        saved = final_rows["candidate-" + label]
        formal_ref = ids["decision"] if ref == "decision" else ref
        require(cases[f"command.{label}"]["status"] == 200 and value["candidate_id"] == saved["candidate_id"]
                and value["status"] == saved["status"] == status
                and value["formal_decision_ref"] == saved["formal_decision_ref"] == formal_ref
                and value["dismissed_reason_code"] == saved["dismissed_reason_code"] == reason
                and value["audit_ref"] == saved["audit_ref"] and re.fullmatch(r"audit_cmd_[a-f0-9]{32}", value["audit_ref"]),
                f"Candidate command {label} lost its audit or linkage")
        identities[value["audit_ref"]] = "audit-" + label
    for label, expected in {
        "missing_candidate": (404, "candidate_not_found"),
        "missing_reason": (400, "reason_code_required"),
        "different_spec_board": (400, "target_spec_board_mismatch"),
        "unknown_decision": (404, "formal_decision_not_found"),
        "repeat": (409, "candidate_already_terminal"),
    }.items():
        status, detail = outcome("command." + label)
        require((status, detail["code"]) == expected, f"Candidate command guard changed for {label}")
    decisions = {row["id"]: row for row in body("final.spec")["decisions"]}
    require(set(decisions) == {"dec_existing", ids["decision"]} and not body("final.peer_spec")["decisions"]
            and decisions[ids["decision"]]["title"] == body("command.promote")["formal_decision"]["title"] == "Use durable notes",
            "Promotion failed to create exactly one decision on the expected Spec")

    active, terminal = (body(name)["badges"]["spec:" + ids["done"]] for name in ("badges.latest", "final.badges"))
    require(body("badges.latest") == body("badges.explicit") and active["show_badge"]
            and active["status"] == "pending" and not terminal["show_badge"]
            and terminal["reason"] == "terminal_status" and terminal["status"] == "consolidated"
            and terminal["item_id"] == active["item_id"], "Cognitive badge did not reflect the preserved ledger item")
    identities[active["item_id"]] = "cognitive-note"
    require(sum(item["show_badge"] for item in body("badges.latest")["badges"].values()) == 1,
            "Untracked badge references unexpectedly show a badge")
    baseline, promoted = body("metrics.latest"), body("final.metrics")
    require(baseline == body("metrics.explicit")
            and baseline["by_status"] == {"pending": 2} and baseline["cognitive_pending_signals"] == 2
            and promoted["by_status"] == {"consolidated": 1, "pending": 1}
            and promoted["by_outcome_type"]["formal_decision_promoted"] == 1
            and promoted["cognitive_pending_signals"] == promoted["terminal_history"] == 1
            and body("metrics.missing_generation")["total"] == 0,
            "Readiness metrics did not move one pending item to promoted history")

    primary = {name: row for name, row in cases.items() if not name.startswith(("fixture.", "inventory."))
               and name not in {"final.spec", "final.peer_spec"}}
    unavailable = ["inventory.baseline", "inventory.filter", "inventory.working"]
    require(all(outcome(name)[0] == 503 and outcome(name)[1]["error"] == "kg_metric_unavailable" for name in unavailable)
            and data["health"]["cases"]["fixture.health"]["body"]["metric_status"] == "unavailable",
            "The unavailable inventory interpretation changed")
    second_board = inventory["cases"]
    require(all(
        second_board[f"inventory.ready.{attempt}"]["status"] == 503
        and second_board[f"inventory.ready.{attempt}"]["body"]["detail"]["error"] == "kg_metric_unavailable"
        for attempt in range(9)
    ) and second_board["inventory.health"]["body"]["metric_status"] == "unavailable",
        "The second Board inventory result differs from the captured runtime limitation")

    normalized = normalize(primary, identities)
    return {name: {
        "operation": f"{row['method']}:{row['route']}",
        "status": row["status"],
        "body_sha256": sha256(json.dumps(row["body"], sort_keys=True, separators=(",", ":"),
                                         ensure_ascii=False).encode()).hexdigest(),
    } for name, row in normalized.items()}


def verify_cognitive_rest(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    prior = json.loads((root / "inventory/r5-code-traceability-rest-replay.json").read_bytes())
    require(all(report[key] == prior[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")),
            "Cognitive replay used different packages")
    operations = {PREFIX + row["operation"] for row in report["cases"].values()}
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    require(operations == linked == {PREFIX + route for route in RETAINED}
            and operations <= routes.keys() and operations <= contract_only_operations_at(report["input_commit"])
            and all(matrix[key]["disposition"] == "KEEP" for key in operations),
            "Cognitive evidence links an incorrect operation or disposition")
    require(PREFIX + INVENTORY not in linked and report["inventory_http"] == 503,
            "Fail-closed inventory checks cannot qualify its positive path")
    require(set(report["editions"]) == {"tagged", "lite"}, "Both installed packages are required")
    if verify_artifacts:
        for runner in report["runners"]:
            verify_file(root, runner)
        replay = report.get("qualified_replay")
        editions, tests = report["editions"], report["installed_tests"]
        if replay:
            for runner in replay["runners"]:
                verify_file(root, runner)
            runtime = json.loads(verify_file(root, replay["runtime"]).read_bytes())
            require(runtime == {
                "tagged": installed_members(root, report["tagged_wheels"].values()),
                "lite": installed_members(root, (report["lite_wheel"],)),
            }, "The cognitive replay used an unexpected installed package")
            plan = verify_replayed_test_plan(
                root, replay["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            editions, tests = replay["editions"], replay["installed_tests"]
            recorded = json.loads(verify_file(root, tests["test_routes"]).read_bytes())
            require(plan == {"installed": RETAINED_SUITE} and recorded["suite"] == RETAINED_SUITE
                    and recorded["exit"] == 0 and editions.keys() == report["editions"].keys(),
                    "The cognitive replay omitted an installed edition or retained test")
        for edition, proofs in editions.items():
            data = {name: json.loads(verify_file(root, proof).read_bytes()) for name, proof in proofs.items()}
            require(observe(data) == report["cases"],
                    f"Paired cognitive outcomes differ in {edition}")
        observed = observe_junit(verify_file(root, tests["junit"]))
        require(Counter(outcome for result in observed.values() for outcome in result) == {"passed": 48},
                "Installed cognitive test outcomes differ")
    return {
        "newly_qualified_operations": len(operations),
        "paired_cases": len(report["cases"]),
        "stable_reads_after_restart_per_edition": len(RESTARTS),
        "installed_test_passes": 48,
        "remaining_contract_only_operations": sum(
            identity.startswith(PREFIX) and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
    }


def verify_materialized_inventory_diagnostic(root, report, tagged_wheels, *, verify_artifacts):
    package = json.loads((root / "inventory/r5-story-form-accessibility-verification.json").read_bytes())
    require(report["wheel"] == package["wheel"] and report["source_commit"] == package["source_commit"],
            "Cognitive inventory diagnostic used a different installed wheel")
    require(set(report["editions"]) == {"tagged", "lite"} and report["positive_materialized_inventory"] is False
            and not report["original_user_stores_used"], "Incomplete materialized inventory diagnostic boundary")
    query_keys = set(report["scalar_query_results"])
    types = set(report["graph_stats"]["node_counts_by_type"])
    require(query_keys == {f"{name}.{kind}" for name in types for kind in ("relevance", "layer")}
            and len(query_keys) == 22 and report["graph_stats"]["graph_schema_version"] == "0.8.0",
            "Materialized Grafx diagnostic lacks a native query or schema witness")
    require(all(item["status"] == 200 and item["error"] is None for item in report["scalar_query_results"].values()),
            "A native read failed in the materialized observation")
    fresh = report.get("qualified_replay") if verify_artifacts else None
    artifacts = fresh or report
    wheel = report["wheel"]
    if fresh:
        wheel = package["rebuilt_wheels"]["fixed"]
        require(fresh["source_commit"] == report["source_commit"] and fresh["wheel"] == wheel
                and fresh["editions"].keys() == report["editions"].keys(),
                "The diagnostic replay used another source revision or omitted an installed edition")
        shipped = json.loads(verify_file(root, fresh["lite_installation"]).read_bytes())
        tagged = json.loads(verify_file(root, fresh["tagged_installation"]).read_bytes())
        require([{"wheel_sha256": shipped["wheel_sha256"], "package_members": shipped["installed_member_count"]}]
                == installed_members(root, (wheel,)) and tagged == installed_members(root, tagged_wheels.values()),
                "The diagnostic did not verify both installed packages")
        sources = fresh["focused_source_tests"]["selection"]
        require(len(sources) == len(MATERIALIZED_SOURCE_SUITE)
                and {item["path"] for item in sources} == MATERIALIZED_SOURCE_SUITE
                and all(item["commit"] == report["source_commit"] for item in sources),
                "The materialized inventory source suite changed")
        for source in sources:
            verify_replay_source(root, source)
    reason = ("digest_parity_diagnostic GraphCapabilityUnavailable "
              "The routed Community Board graph operation was refused. "
              "operation=route_board_graph_composition reason=graph_health_deadline_exceeded")
    for edition, capture in report["editions"].items():
        require(capture["failure"] == [reason]
                and capture["inventory_statuses"] == [503, 503, 503, 503],
                f"Materialized inventory gate or deadline result changed in {edition}")
        if verify_artifacts:
            proofs = artifacts["editions"][edition]
            first, restarted, tracked, exceptions = (
                json.loads(verify_file(root, proofs[name]).read_bytes())
                for name in ("initial", "restart", "trace", "trace_exceptions")
            )
            require(first["scalar_queries"] == report["scalar_query_results"]
                    and first["stats"] == report["graph_stats"] and exceptions == capture["failure"],
                    f"Native materialized results differ from the recorded cases for {edition}")
            observed = [first["before_probes"], first["after_probes"], restarted, tracked]
            require(all(row["inventory"]["status"] == 503
                        and row["inventory"]["body"]["detail"]["error"] == "kg_metric_unavailable"
                        for row in observed)
                    and first["after_probes"]["health"]["probe_diagnostics"]["graph_metrics"]
                    == {"status": "available", "reason": "ok"}
                    and tracked["health"]["digest_layer_parity"]
                    == {"status": "unavailable", "reason": "global_discovery_read_failed"},
                    f"Cognitive inventory did not preserve the parity failure in {edition}")
    reader_probe = report["global_reader_admission_probe"]
    require(reader_probe["global_search_status"] == reader_probe["graph_stats_status"] == 200
            and reader_probe["inventory_statuses"] == [503] * 5
            and set(reader_probe["warm_endpoints"]) == {"tagged", "lite"},
            "Global reader admission probe needs matching native read controls")
    if verify_artifacts:
        reader_artifacts = artifacts["global_reader_admission_probe"]
        require(reader_artifacts["warm_endpoints"].keys() == reader_probe["warm_endpoints"].keys(),
                "Warm-up replay omitted an installed edition")
        stack_capture = json.loads(verify_file(root, reader_artifacts["lite_stack"]).read_bytes())
        stacks = [line for line in stack_capture if line.startswith("digest_parity_stack ")]
        expected_stack = (
            "digest_parity_stack GraphCapabilityUnavailable graph_health_deadline_exceeded "
            "[('collect_digest_layer_mismatch_inputs', 192), ('execute', 521), "
            "('_call_runtime', 438), ('__enter__', 141), ('read_factory', 1314), "
            "('__enter__', 141), ('__call__', 418), ('database', 337), "
            "('<lambda>', 1363), ('health_query_timeout', 437)]"
        )
        require(stacks == [expected_stack], "Installed Lite trace no longer ends before lease acquisition")
        phase_names = ("before", "warmed_1", "warmed_2", "warmed_3", "warmed_4")
        for edition, proof in reader_artifacts["warm_endpoints"].items():
            endpoints = json.loads(verify_file(root, proof).read_bytes())
            require(endpoints["global_search"]["status"] == reader_probe["global_search_status"]
                    and endpoints["graph_stats"]["status"] == reader_probe["graph_stats_status"]
                    and [endpoints[name]["inventory"]["status"] for name in phase_names]
                    == reader_probe["inventory_statuses"]
                    and all(endpoints[name]["inventory"]["body"]["detail"]["error"] == "kg_metric_unavailable"
                            for name in phase_names),
                    f"Warm-up control did not reproduce materialized inventory failure in {edition}")
        for proof in reader_artifacts["runners"]:
            verify_file(root, proof)
        for proof in (*artifacts["runners"], wheel):
            verify_file(root, proof)
        cases = observe_junit(verify_file(root, artifacts["focused_source_tests"]["junit"]))
        if fresh:
            modules = {path.removesuffix(".py").replace("/", ".") for path in MATERIALIZED_SOURCE_SUITE}
            require({module for module, _ in cases} == modules,
                    "JUnit omits a focused cognitive source test module")
        require(Counter(outcome for result in cases.values() for outcome in result)
                == {"passed": report["focused_source_tests"]["passed"]} == {"passed": 20},
                "Focused cognitive source cases did not all pass")
    return {"paired_graph_reads": len(query_keys), "inventory_http_status": 503,
            "reason": "graph_health_deadline_exceeded",
            "global_reader_admission": {"lite_trace": "before_grafx_lease",
                                        "paired_warm_checks": len(reader_probe["inventory_statuses"]) - 1,
                                        "native_global_search_http_status": reader_probe["global_search_status"]}}


def populated_graph_observation(record):
    source, middle, destination = "R5 proof source", "R5 proof middle", "R5 proof destination"
    pairs = sorted([[source, middle], [source, destination], [middle, destination]])
    board = record["board"]
    specs = record["specs"]
    require(record["original_stores_used"] is False and record["integrity"] == "ok"
            and record["spec_rows_preserved"] and specs.keys() == {source, middle, destination},
            "The populated graph evidence does not identify its unchanged REST fixture")
    writes = record["writes"]
    require(len(writes) == 3 and all(f"POST /api/v1/boards/{board}/specs/" in line
                and "/dependencies HTTP/1.1" in line and "201 Created" in line for line in writes),
            "Expected three native dependency writes in the populated graph fixture")
    reads = record["native"]
    require({name: result["status"] for name, result in reads.items()} ==
            {"relational": 200, "physical": 200, "stats": 200, "health": 200, "inventory": 503},
            "Unexpected native status for the populated graph checkpoint")
    by_reference = {f"spec:{spec_id}": title for title, spec_id in specs.items()}
    relational = sorted([[by_reference[edge["source"]], by_reference[edge["target"]]]
                         for edge in reads["relational"]["body"]["edges"] if edge["relationship"] == "precedes"])
    graph = reads["physical"]["body"]
    nodes = {row["id"]: row["title"] for row in graph["nodes"] if row["node_type"] == "Entity"}
    projected = [[nodes[edge["source"]], nodes[edge["target"]]] for edge in graph["edges"]
                 if edge["edge_type"] == "precedes"]
    health = reads["health"]["body"]
    stats = reads["stats"]["body"]
    require(relational == pairs and projected == [[source, middle]]
            and set(nodes.values()) == {source, middle, f"Board {board}"}
            and len(nodes) == len(graph["nodes"]) == 3 and graph["next_cursor"] is None
            and graph["metadata"]["graph_layer"] == "all" and graph["metadata"]["edge_read_status"] == "ok"
            and graph["metadata"]["edge_tables_failed"] == 0 and stats["node_counts_by_type"]["Entity"] > 0
            and len(record["queue"]) == 1 and record["queue"][0][:2] == [specs[destination], "claimed"]
            and health["materialization_state"] == "materialized" and health["metric_status"] == "unavailable"
            and reads["inventory"]["body"]["detail"]["error"] == "kg_metric_unavailable",
            "The materialized graph checkpoint changed its observed topology, queue or inventory response")
    return {"relational_precedes": len(relational), "projected_precedes": len(projected),
            "projected_nodes": len(nodes), "pending_destination": True, "cognitive_inventory_http": 503}


def verify_populated_graph_replay(root, replay):
    release = json.loads((root / "inventory/r5-current-generated-frontend-review.json").read_bytes())
    writer = json.loads((root / "inventory/r5-retained-writer-adapter-verification.json").read_bytes())["current_installed_pair"]
    require(replay["lite_source_commit"] == release["source_commit"]
            and replay["lite_source_commit"] == writer["source_commit"]
            and replay["editions"].keys() == replay["observations"].keys() == {"baseline", "lite"}
            and replay["installations"] == {
                role: edition["artifacts"]["installed.json"] for role, edition in writer["editions"].items()
            },
            "The populated graph replay omitted an installed edition or used an unexpected Lite wheel")
    for proof in (*replay["runners"], *replay["installations"].values()):
        verify_file(root, proof)
    for edition, proof in replay["editions"].items():
        raw = json.loads(verify_file(root, proof).read_bytes())
        require(populated_graph_observation(raw) == replay["observations"][edition],
                f"The {edition} populated graph observations changed")
    return replay["observations"]


def summarize_inventory_samples(samples, board, *, status_field="status"):
    dispositions = {}
    successful_payloads = []
    for phase, rows in samples.items():
        statuses = []
        digest_reasons = []
        for row in rows:
            inventory = row["inventory"]
            status, body = inventory[status_field], inventory["body"]
            statuses.append(status)
            diagnostic = row["health"]["probe_diagnostics"]["digest_layer_parity"]
            digest_reasons.append(diagnostic["reason"])
            if status == 200:
                require(body["board_id"] == board and body["read_only"] is True
                        and body["kg_projection_available"] is True and body["graph_layer"] == "canonical"
                        and body["artifacts"] == [] and all(value == 0 for value in body["totals"].values()),
                        f"Unexpected populated-graph inventory payload at {phase}")
                require(datetime.fromisoformat(body["generated_at"]).utcoffset() is not None,
                        f"Missing inventory timestamp at {phase}")
                successful_payloads.append({key: value for key, value in body.items() if key not in {"board_id", "generated_at"}})
            else:
                require(status == 503 and body["detail"]["error"] == "kg_metric_unavailable",
                        f"Unexpected settled inventory rejection at {phase}")
        dispositions[phase] = {"inventory_http": statuses, "digest_probe_reasons": digest_reasons}
    require(not successful_payloads or all(body == successful_payloads[0] for body in successful_payloads),
            "Successful inventory readbacks changed the observed payload")
    return {"attempts": dispositions, "successes": len(successful_payloads),
            "successful_payload": successful_payloads[0] if successful_payloads else None}


def settled_inventory_summary(initial, warmed):
    require(initial["original_stores_used"] is False and warmed["original_stores_used"] is False
            and initial["settings"] == {"graph_embedding_mode": "stub", "cleanup_enabled": False,
                                        "injected_probe_changes": False}
            and initial["phases"].keys() == {"before_restart", "after_restart"}
            and warmed["board"] == initial["board"]
            and warmed["warmups"] == {"global_search": 200, "stats": 200, "graph": 200},
            "The settled inventory replay used an unexpected fixture or warm-up")
    stable = {"integrity": "ok", "spec": [[initial["spec_id"], "Settled inventory reference", "draft", 1]],
              "queue": []}
    graph_id = warmed["graph_id"]
    samples = {}
    for phase, value in initial["phases"].items():
        require(value["relational"] == stable and value["graph_id"] == graph_id
                and len(value["attempts"]) == 4, f"The settled fixture changed at {phase}")
        for entry in value["attempts"]:
            require(entry["graph"]["node"] == graph_id and entry["graph"]["node_count"] >= 2
                    and entry["graph"]["edge_read_status"] == "ok" and entry["stats"]["entity_count"] > 0
                    and entry["health"]["materialization_state"] == "materialized",
                    f"The settled graph was not materialized at {phase}")
        samples[phase] = value["attempts"]
    require(warmed["relational"] == stable and 2 <= len(warmed["attempts"]) <= 10,
            "The settled fixture changed during the warm-up")
    samples["cold_followup"] = [warmed["cold"]]
    samples["warmed_followup"] = warmed["attempts"]
    return summarize_inventory_samples(samples, initial["board"])


def verify_settled_inventory_replay(root, replay, populated):
    for runner in replay["runners"]:
        verify_file(root, runner)
    require(replay["editions"].keys() == replay["observations"].keys() == {"baseline", "lite"}
            and replay["source_commit"] == populated["lite_source_commit"]
            and replay["installations"] == populated["installations"],
            "The settled inventory replay omitted an edition or used different installations")
    for edition, proofs in replay["editions"].items():
        require(all(verify_file(root, proofs[label]).read_text().strip() == "0"
                    for label in ("initial_exit", "warm_exit")),
                f"The {edition} settled inventory runner did not finish")
        initial = json.loads(gzip.decompress(verify_file(root, proofs["initial"]).read_bytes()))
        warmed = json.loads(gzip.decompress(verify_file(root, proofs["warm"]).read_bytes()))
        require(settled_inventory_summary(initial, warmed) == replay["observations"][edition],
                f"The {edition} settled inventory observations changed")
    return replay["observations"]


def cognitive_repeatability_summary(initial, diagnostic, native):
    fixture = initial["phases"]["after_restart"]
    for result in (diagnostic, native):
        require(result["original_stores_used"] is False and result["relational"] == fixture["relational"]
                and result["board"] == initial["board"] and result["graph_id"] == fixture["graph_id"],
                "Cognitive repeatability replay changed the settled graph or store")
    require(diagnostic["runs"].keys() == {"stock", "extended_parity"}
            and native["runs"].keys() == {"first_native_restart", "second_native_restart"},
            "The cognitive repeatability replay omitted a condition")
    samples = {}
    for mode, parity in (("stock", 0.3), ("extended_parity", 3.0)):
        run = diagnostic["runs"][mode]
        require(run["graph_budget_seconds"] == 0.35 and run["parity_budget_seconds"] == parity
                and len(run["trials"]) == 4, f"The probe budget replay differs at {mode}")
        samples[mode] = run["trials"]
    for mode, run in native["runs"].items():
        trials = run["trials"]
        require(run["graph_http"] == run["global_search_http"] == 200 and 2 <= len(trials) <= 10,
                f"The native read conditions differ at {mode}")
        samples[mode] = trials
    require(all(trial["health"]["materialization_state"] == "materialized"
                for trials in samples.values() for trial in trials),
            "A cognitive read was taken before graph materialization")
    return summarize_inventory_samples(samples, initial["board"], status_field="http")


def verify_cognitive_repeatability_replay(root, replay, settled):
    require(replay["source_commit"] == settled["source_commit"]
            and replay["editions"].keys() == replay["observations"].keys() == settled["editions"].keys(),
            "Cognitive repeatability evidence omitted a settled edition or changed source")
    for runner in replay["runners"]:
        verify_file(root, runner)
    for edition, proofs in replay["editions"].items():
        require(all(verify_file(root, proofs[name]).read_text().strip() == "0"
                    for name in ("budget_terminal", "native_terminal")),
                f"The {edition} repeatability runner did not finish")
        initial = json.loads(gzip.decompress(verify_file(root, settled["editions"][edition]["initial"]).read_bytes()))
        diagnostic = json.loads(gzip.decompress(verify_file(root, proofs["budget"]).read_bytes()))
        native = json.loads(gzip.decompress(verify_file(root, proofs["native"]).read_bytes()))
        result = cognitive_repeatability_summary(initial, diagnostic, native)
        require(result == replay["observations"][edition],
                f"The {edition} cognitive repeatability observations changed")
        attempts = result["attempts"]
        require(attempts["extended_parity"]["inventory_http"] == [200] * 4
                and all(attempts[phase]["inventory_http"][-2:] == [200, 200]
                        for phase in ("first_native_restart", "second_native_restart")),
                f"The {edition} materialized inventory did not repeat the recorded successful reads")
    baseline, lite = (replay["observations"][edition]["successful_payload"] for edition in ("baseline", "lite"))
    require(baseline is not None and baseline == lite, "Successful materialized inventory bodies differ by edition")
    return replay["observations"]


def verify_cognitive_inventory_replay(root, routes, entries, matrix, *, verify_artifacts):
    evidence = Path("inventory/r5-cognitive-inventory-rest-replay.json")
    report = json.loads((root / evidence).read_bytes())
    operation = PREFIX + INVENTORY
    expected_statuses = {
        "inventory": 200, "matching_filter": 200, "include_candidate_logs": 200,
        "unknown_filter": 200, "working": 200, "all": 200,
        "invalid_filter": 400, "invalid_layer": 400, "missing_board": 404,
        "materialized_metrics_unavailable": 503,
    }
    expected_states = {"spec": "extracted_candidate", "task": "no_action_required"}
    require({key for key, entry in entries.items() if evidence.as_posix() in entry["evidence"]} == {operation}
            and operation in routes and matrix[operation]["disposition"] == "KEEP"
            and operation in contract_only_operations_at(report["input_commit"])
            and report["operation"] == INVENTORY,
            "Cognitive inventory evidence must qualify its original KEEP route")
    require(report["case_statuses"] == expected_statuses
            and report["observed_artifact_states"] == expected_states
            and set(report["editions"]) == {"tagged", "lite"},
            "Cognitive inventory evidence missed an installed edition or case")
    if verify_artifacts:
        for proof in (*report["runners"], *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, proof)
        readbacks = report.get("qualified_readbacks")
        editions = report["editions"]
        if readbacks:
            for runner in readbacks["runners"]:
                verify_file(root, runner)
            runtime = json.loads(verify_file(root, readbacks["runtime"]).read_bytes())
            require(runtime == {
                "tagged": installed_members(root, report["tagged_wheels"].values()),
                "lite": installed_members(root, (report["lite_wheel"],)),
            }, "The cognitive inventory replay used an unexpected installed package")
            editions = readbacks["editions"]
            require(editions.keys() == report["editions"].keys(),
                    "The cognitive inventory replay omitted an installed edition")
        for edition, proofs in editions.items():
            for phase in ("initial", "restarted"):
                capture = verify_file(root, proofs[phase]).read_bytes()
                require(sha256(capture).hexdigest() == report["normalized_replay_sha256"],
                        f"Cognitive inventory differed in {edition} {phase}")
                replay = json.loads(capture)
                cases = replay["cases"]
                require(replay["ledger_unchanged"]
                        and replay["health"]["materialization_state"] == "not_materialized"
                        and replay["health"]["metric_status"] == "available"
                        and {key: row["status"] for key, row in cases.items()} == expected_statuses,
                        f"Cognitive inventory did not preserve its read-only fixture in {edition} {phase}")
                full = cases["inventory"]["body"]
                by_type = {entry["artifact_type"]: entry["state"] for entry in full["artifacts"]}
                filtered = cases["matching_filter"]["body"]["artifacts"]
                require(full["read_only"] and len(full["artifacts"]) == 2 and by_type == expected_states
                        and cases["working"]["body"]["graph_layer"] == "working"
                        and cases["all"]["body"]["graph_layer"] == "all"
                        and len(filtered) == 1 and filtered[0]["artifact_type"] == "spec"
                        and "candidate_log_refs" not in filtered[0]
                        and cases["include_candidate_logs"]["body"]["artifacts"]
                        == [dict(filtered[0], candidate_log_refs=[])]
                        and not cases["unknown_filter"]["body"]["artifacts"],
                        f"Cognitive inventory lost a persisted state or filter in {edition} {phase}")
            control = json.loads(verify_file(root, proofs["controls"]).read_bytes())
            empty = control["legacy_empty"]["inventory"]
            unavailable = control["second_materialized_check"]["inventory"]
            require(empty["status"] == 200 and empty["body"]["artifacts"] == []
                    and control["graph_stats"]["status"] == control["query"]["status"] == 200
                    and unavailable["status"] == 503
                    and unavailable["body"]["detail"]["error"] == "kg_metric_unavailable",
                    f"Cognitive inventory empty or materialized control differs in {edition}")
    return {
        "newly_qualified_operations": 1,
        "paired_cases": len(expected_statuses),
        "stable_reads_after_restart_per_edition": len(expected_statuses),
        "materialized_control_http_status": expected_statuses["materialized_metrics_unavailable"],
        "current_materialized_diagnostic": verify_materialized_inventory_diagnostic(
            root, report["current_materialized_diagnostic"], report["tagged_wheels"], verify_artifacts=verify_artifacts,
        ),
        "populated_graph": verify_populated_graph_replay(root, report["populated_graph"]),
        "settled_materialized_graph": verify_settled_inventory_replay(
            root, report["settled_materialized_graph"], report["populated_graph"],
        ),
        "materialized_repeatability": verify_cognitive_repeatability_replay(
            root, report["materialized_repeatability"], report["settled_materialized_graph"],
        ),
        "remaining_contract_only_operations": sum(
            key.startswith(PREFIX) and set(entry["evidence"]) == CONTRACT_REPORTS
            for key, entry in entries.items()
        ),
    }
