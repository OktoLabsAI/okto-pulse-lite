"""Verify installed human progress and the retained Evidence Rebase preview."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from verify_lite_cognitive_rest import normalize
from verify_lite_rest_regressions import (
    CONTRACT_REPORTS, contract_only_operations_at, installed_members, verify_replayed_test_plan,
)
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-human-delivery-rebase-rest-replay.json")
PREFIX = "api_routes:community:"
BOARD = "/api/v1/boards/{board_id}"
APPLY = f"POST:{BOARD}/specs/{{spec_id}}/code-evidence/rebase"
QUALIFIED = {f"POST:{BOARD}/cards/{{card_id}}/human-submissions", APPLY + "/preview"}
PERSISTED = {"final.card", "final.spec", "final.projection", "rebase.after_failed_preview"}
MISSING_PARAMETERS = {
    f"{time}_{part}" for time in ("expected", "next") for part in
    ("delivery_context", "delivery_context_provenance", "source_context_manifest", "source_context_sha256")
}
FAILURE = "TypeError: CommunitySqlAlchemyCodeTraceabilityStore.apply_spec_evidence_rebase() got an unexpected keyword argument 'expected_delivery_context'"
RETAINED_SUITE = [
    "test_human_task_submission_route.py",
    "test_human_task_submissions.py",
    "test_code_traceability_rest.py::test_transport_bodies_exclude_every_path_owned_identifier",
    "test_code_traceability_rest.py::test_routes_are_board_scoped_and_overlap_ack_is_card_scoped",
    "test_code_traceability_rest.py::test_rest_v2_openapi_contracts_are_closed_and_version_visible",
]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def inspect_replay(initial, restarted, ledger, after_restart, faults):
    cases = initial["cases"]
    state = initial["state"]

    def body(name):
        return cases[name]["body"]

    require(ledger == after_restart and set(restarted["cases"]) == PERSISTED | {"human.restart_replay"}
            and all(restarted["cases"][name] == cases[name] for name in PERSISTED),
            "An installed read or the submission ledger changed after restart")
    progress, correction = (body("human." + label) for label in ("progress", "correction"))
    require(all(cases["human." + name]["status"] == 201 and row["status"] == "in_progress"
                and row["replayed"] is False for name, row in (("progress", progress), ("correction", correction)))
            and body("human.replay") == restarted["cases"]["human.restart_replay"]["body"]
            == {**progress, "replayed": True}
            and restarted["cases"]["human.restart_replay"]["status"] == 200
            and progress["card_version"] == correction["card_version"] == body("final.card")["subject_version"]
            and body("final.card")["status"] == "in_progress",
            "Human progress lost its receipt, replay, or Card state")
    expected_errors = {
        "human.inactive": (409, "lifecycle_changed"),
        "human.stale": (409, "version_changed"),
        "human.conflict": (409, "idempotency_conflict"),
        "human.missing_proof": (409, "proof_unavailable"),
        "rebase.missing_snapshot": (409, "refinement_snapshot_not_found"),
        "rebase.stale_spec": (409, "spec_rebase_scope_invalid"),
        "rebase.wrong_digest": (409, "rebase_preview_stale"),
    }
    require(all((cases[name]["status"], body(name)["detail"]["details"]["reason"]) == expected
                for name, expected in expected_errors.items())
            and cases["human.peer"]["status"] == 404 and cases["human.forged"]["status"] == 422
            and any(item["loc"] == ["body", "actor_id"] and item["type"] == "extra_forbidden"
                    for item in body("human.forged")["detail"]),
            "Expected revision, ownership or proof guards changed")

    require(len(ledger["rows"]) == len(ledger["events"]) == 2, "Human progress created duplicate records")
    for index, ((submission, kind, actor, actor_kind, payload), action) in enumerate(zip(
        ledger["rows"], (progress, correction), strict=True,
    )):
        human = payload["human_submission"]
        receipt = human["receipt"]
        event = ledger["events"][index]
        intent_content = ("Revise the note.\nKeep its boundary.", "Use both note formats.")[index]
        require((kind, actor, actor_kind) == ("progress", "local-user", "human")
                and receipt["authority"] == "human_declaration" and receipt["actor_id"] == actor
                and receipt["supersedes_submission_id"] == (progress["submission_id"] if index else None)
                and receipt["id"] == action["receipt_id"] == event["receipt_id"]
                and receipt["submission_id"] == action["submission_id"] == event["submission_id"] == submission
                and receipt["content_sha256"] == digest({"content": intent_content, "remaining": "Review the second format."})
                and payload["justification"] == intent_content and payload["bindings"] == []
                and human["report_link"] is None and human["action"] == "progress"
                and human["result"] == action and event["card_id"] == state["card_id"],
                "The persisted human declaration does not match its content, scope or audit record")

    preview = body("rebase.preview")
    evidence_id = state["evidence_id"]
    first, target = state["first"], state["target"]
    require(body("rebase.preview_repeat") == body("rebase.after_failed_preview") == preview
            and preview["preview_sha256"] == digest({
                key: value for key, value in preview.items() if key not in {"preview_sha256", "superseded_evidence"}
            })
            and preview["current_source_context_manifest"] == first["manifest"]
            and preview["target_source_context_manifest"] == target["manifest"]
            and preview["current_source_context_sha256"] == first["sha256"]
            and preview["target_source_context_sha256"] == target["sha256"]
            and preview["current_refinement_snapshot_id"] == first["snapshot_id"]
            and preview["target_refinement_snapshot_id"] == target["snapshot_id"]
            and (preview["current_refinement_version"], preview["target_refinement_version"]) == (1, 3)
            and preview["added_evidence_ids"] == [evidence_id] and preview["removed_evidence_ids"] == []
            and preview["source_context_delta"]["evidence"]["context_sha256_changed_evidence_ids"] == [evidence_id]
            and preview["delivery_context_delta"]["effective_value_changed"]
            and preview["resulting_delivery_context_provenance"]["value"] == "hybrid"
            and [entry["evidence_id"] for entry in target["evidence"]] == [evidence_id],
            "The rebase preview did not bind the immutable target, its evidence, and the context change")
    spec, projected = body("final.spec"), body("final.projection")
    require(cases["rebase.apply"]["status"] == 500 and body("rebase.apply") == "Internal Server Error"
            and spec == body("rebase.before_apply")
            and projected["source_refinement_snapshot_id"] == spec["source_refinement_snapshot_id"] == first["snapshot_id"]
            and projected["inherited_evidence_ids"] == []
            and set(faults["missing_adapter_parameters"]) == MISSING_PARAMETERS
            and faults["live_exception"] == FAILURE
            and faults["persisted_spec"] == [1, "brownfield", first["snapshot_id"], 1, first["sha256"]]
            and faults["target_snapshot"] == [3, target["sha256"]],
            "A failed apply changed the Spec or the recorded adapter mismatch differs")

    identities = {identity: label for label, identity in state.items() if isinstance(identity, str)}
    identities.update({first["snapshot_id"]: "first_snapshot", target["snapshot_id"]: "target_snapshot",
                       preview["preview_sha256"]: "validated_preview_sha256"})
    report = {}
    for name, row in cases.items():
        operation = f"{row['method']}:{row['route']}"
        if operation in QUALIFIED:
            report[name] = {"operation": operation, "status": row["status"],
                            "body_sha256": digest(normalize(row["body"], identities))}
    return report


def verify_human_delivery_rebase_rest(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    prior = json.loads((root / "inventory/r5-semantic-exceptions-rest-replay.json").read_bytes())
    require(all(report[key] == prior[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")),
            "Human progress or rebase used different installed packages")
    operations = {PREFIX + item["operation"] for item in report["cases"].values()}
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    require(operations == linked == {PREFIX + op for op in QUALIFIED}
            and operations <= contract_only_operations_at(report["input_commit"]) and operations <= routes.keys()
            and all(matrix[key]["disposition"] == "KEEP" for key in operations),
            "The human and rebase witnesses qualify different inventory operations")
    require(report["unqualified_apply"]["operation"] == APPLY and report["unqualified_apply"]["http_status"] == 500
            and set(report["editions"]) == {"tagged", "lite"},
            "The failed rebase or one installed edition is missing")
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
            }, "The human progress and rebase replay used unexpected installed packages")
            plan = verify_replayed_test_plan(
                root, replay["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            editions, tests = replay["editions"], replay["installed_tests"]
            recorded = json.loads(verify_file(root, tests["test_routes"]).read_bytes())
            require(plan == {"installed": RETAINED_SUITE} and recorded["suite"] == RETAINED_SUITE
                    and recorded["exit"] == 0 and editions.keys() == report["editions"].keys(),
                    "The human progress and rebase replay omitted an edition or selected test")
        for edition, proofs in editions.items():
            data = [json.loads(verify_file(root, proofs[key]).read_bytes()) for key in
                    ("initial", "restart", "ledger_initial", "ledger_restart", "faults")]
            require(inspect_replay(*data) == report["cases"], f"Human or rebase observations changed in {edition}")
        observed = observe_junit(verify_file(root, tests["junit"]))
        require(Counter(result for outcomes in observed.values() for result in outcomes) == {"passed": 26},
                "Installed human or rebase test outcomes differ")
    return {
        "newly_qualified_operations": len(operations),
        "paired_cases": len(report["cases"]),
        "stable_reads_after_restart_per_edition": len(PERSISTED),
        "installed_test_passes": 26,
        "apply_http_status": 500,
        "remaining_contract_only_operations": sum(
            identity.startswith(PREFIX) and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
    }
