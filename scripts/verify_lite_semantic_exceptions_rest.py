"""Verify semantic exception reads, voluntary waiver review, and retained faults."""

from base64 import urlsafe_b64decode
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from verify_lite_rest_regressions import (
    CONTRACT_REPORTS, contract_only_operations_at, installed_members, verify_replayed_test_plan,
)
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-semantic-exceptions-rest-replay.json")
PREFIX = "api_routes:community:"
BOARD = "/api/v1/boards/{board_id}"
SKIP = BOARD + "/semantic-guideline-skips"
SKIP_DETAIL = SKIP + "/{skip_id}"
WAIVER = BOARD + "/policy-waivers/{waiver_id}"
QUALIFIED = {f"GET:{SKIP}", f"GET:{SKIP_DETAIL}", f"POST:{WAIVER}/review", f"POST:{WAIVER}/revoke"}
FAULTS = {f"POST:{SKIP}", f"POST:{SKIP_DETAIL}/revoke", f"POST:{WAIVER}/revalidate"}
CLOCK_FIELDS = {"created_at", "last_event_at", "revoked_at"}
GENERATED_HASHES = {"guideline_revision_digest", "binding_configuration_digest", "scope_digest",
                    "request_digest", "skip_digest"}
REVALIDATION_ERROR = "TypeError: RevalidateSemanticMetricWaiverCommand.__init__() got an unexpected keyword argument 'evidence_refs'"
RETAINED_SUITE = [
    "test_skb3_semantic_policy_governance_rest.py",
    "test_native_semantic_waiver_use_cases.py",
    "test_skb3_semantic_guideline_persistence.py::test_semantic_skip_is_append_only_revocable_lifecycle",
]


def normalized(value, identities, field=None):
    if isinstance(value, dict):
        return {key: normalized(item, identities, key) for key, item in value.items()}
    if isinstance(value, list):
        return [normalized(item, identities, field) for item in value]
    if not isinstance(value, str):
        return value
    if field in CLOCK_FIELDS:
        require(datetime.fromisoformat(value).utcoffset() is not None, f"Unqualified timestamp for {field}")
        return "<timestamp>"
    if field in GENERATED_HASHES:
        require(re.fullmatch(r"[0-9a-f]{64}", value), f"Invalid digest for {field}")
        return "<fixture-derived digest>"
    if field == "next_cursor":
        encoded, signature = value.split(".")
        require(re.fullmatch(r"[A-Za-z0-9_-]{43}", signature), "Invalid semantic page cursor signature shape")
        payload = json.loads(urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        require(payload["kind"] == "semantic_skip" and payload["schema_version"] == "semantic-guideline-keyset/v1"
                and payload["ordering"] == ["created_at DESC", "skip_id DESC"], "Unexpected skip page cursor")
        for key in ("filter_digest", "projection_digest"):
            require(re.fullmatch(r"[a-f0-9]{64}", payload[key]), "Invalid semantic cursor scope digest")
            payload.pop(key)
        return normalized(payload, identities)
    for identity, label in identities.items():
        value = value.replace(identity, f"<{label}>")
    return value


def inspect_replay(fixture, initial, restarted, diagnostics):
    cases = initial["cases"]

    def body(name):
        return cases[name]["body"]

    def reason(name):
        return body(name)["detail"]["details"]["reason_code"]

    valid_restart = {name for name in cases if name.startswith("final.")}
    require(len(valid_restart) == 10 and set(restarted["cases"]) == valid_restart
            and all(cases[name] == row for name, row in restarted["cases"].items()),
            "Persistent exception history changed after restart")
    require(body("skip.empty") == body("skip.after_rejected_create") and body("skip.empty")["items"] == [],
            "Rejected skip creation wrote a record")
    require(body("skip.historical_active") == body("skip.after_rejected_revoke") == body("final.skip.active"),
            "Rejected skip revocation changed the active row")
    active, revoked = (body("final.skip." + label)["skip"] for label in ("active", "revoked"))
    authority = fixture["history"]
    require(active["skip_id"] == authority["replacement_skip_id"] and revoked["skip_id"] == authority["skip_id"]
            and [(row["status"], row["skip_revision"]) for row in (active, revoked)] == [("active", 1), ("revoked", 2)]
            and active["scope_digest"] == revoked["scope_digest"]
            and active["subject_id"] == revoked["subject_id"] == authority["subject_id"]
            and body("final.skip.active_list")["items"] == [active]
            and body("final.skip.revoked_list")["items"] == [revoked],
            "Skip detail or status filtering lost the historical scope")
    first, second = (body("final.skip.page_" + part) for part in ("one", "two"))
    require(first["has_more"] and first["next_cursor"] and not second["has_more"] and second["next_cursor"] is None
            and [item["skip_id"] for item in first["items"] + second["items"]] == [active["skip_id"], revoked["skip_id"]],
            "Skip pagination failed to preserve its creation order")

    observed_errors = {
        "skip.stale_subject": (400, "semantic_skip_subject_stale"),
        "skip.create": (409, "semantic_skip_persistence_conflict"),
        "skip.revoke_stale": (400, "semantic_skip_revision_conflict"),
        "skip.revoke": (409, "semantic_skip_persistence_conflict"),
        "waiver.review_stale": (400, "semantic_waiver_revision_conflict"),
        "waiver.review_conflict": (409, "semantic_waiver_idempotency_conflict"),
        "waiver.revoke_stale": (400, "semantic_waiver_revision_conflict"),
    }
    require(all((cases[name]["status"], reason(name)) == expected for name, expected in observed_errors.items())
            and all(cases[name]["status"] == 404 for name in ("skip.peer", "waiver.peer"))
            and all(cases[name]["status"] == 500 and body(name) == "Internal Server Error"
                    for name in ("waiver.revalidate", "waiver.revalidate_stale")),
            "The tested status, conflict reason or failure class differs")
    require(diagnostics == {
        "skip_event_id_required_length": 64, "skip_default_event_id_lengths": {"create": 36, "revoke": 36},
        "skip_table_constraint": "ck_sg_skip_digests", "rows_after_rejected_skip_create": 0,
        "historical_rows_after_rejected_skip_revoke": [["active", 1, 64], ["active", 1, 64], ["revoked", 2, 64]],
        "waiver_revalidation_extra_fields": ["evidence_refs"],
        "waiver_revalidation_live_exception": REVALIDATION_ERROR,
    }, "The installed fault diagnosis differs from the captured storage and adapter facts")

    for action, status, revision, target in (
        ("approve", "approved", 2, "review"), ("revoke", "revoked", 3, "review"),
        ("reject", "rejected", 2, "reject"),
    ):
        row = body("waiver." + action)
        require(row["waiver_id"] == fixture[target]["waiver_id"]
                and (row["status"], row["waiver_revision"], row["replayed"]) == (status, revision, False),
                f"Waiver {action} did not write the intended revision")
        if action != "reject":
            require(body("waiver." + action + "_replay") == {**row, "replayed": True},
                    f"Waiver {action} replay wrote another record")
    after_failure = body("waiver.after_rejected_revalidate")["waiver"]
    require(after_failure["status"] == "approved" and after_failure["waiver_revision"] == 2
            and after_failure["last_revalidation_status"] is None,
            "Rejected waiver revalidation changed the current waiver")
    for label, expected in (("review", ("revoke", "approve", "request")), ("reject", ("reject", "request"))):
        events = body(f"final.{label}.events")["events"]
        head = body(f"final.{label}.detail")["waiver"]
        require(tuple(event["event_type"] for event in events) == expected
                and [event["waiver_revision"] for event in events] == list(range(len(expected), 0, -1))
                and [event["predecessor_event_id"] for event in events] == [
                    *(event["event_id"] for event in events[1:]), None,
                ]
                and events[-1]["actor_id"] == "fixture-requester"
                and all(event["actor_id"] == "local-user" for event in events[:-1])
                and head["last_event_id"] == events[0]["event_id"]
                and head["status"] == ("revoked" if label == "review" else "rejected"),
                "Waiver history lost an event, its owner, or the causal link")

    identities = {}
    for label, fields in fixture.items():
        identities.update({value: f"{label}.{key}" for key, value in fields.items() if isinstance(value, str)})
        identities.update(fields.get("misc_ids", {}))
    report = {}
    for name, row in cases.items():
        operation = f"{row['method']}:{row['route']}"
        if operation in QUALIFIED:
            comparable = normalized(row["body"], identities)
            report[name] = {
                "operation": operation, "status": row["status"],
                "body_sha256": sha256(json.dumps(comparable, sort_keys=True, ensure_ascii=False,
                                                 separators=(",", ":")).encode()).hexdigest(),
            }
    return report


def verify_semantic_exceptions_rest(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    prior = json.loads((root / "inventory/r5-cognitive-rest-replay.json").read_bytes())
    require(all(report[key] == prior[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")),
            "Semantic exceptions were tested on different packages")
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    operations = {PREFIX + case["operation"] for case in report["cases"].values()}
    require(operations == linked == {PREFIX + route for route in QUALIFIED}
            and operations <= routes.keys() and operations <= contract_only_operations_at(report["input_commit"])
            and all(matrix[key]["disposition"] == "KEEP" for key in operations),
            "Semantic exceptions linked the wrong inventory operations")
    require(set(report["unqualified_faults"]) == FAULTS and set(report["editions"]) == {"tagged", "lite"},
            "Semantic exceptions omitted a retained fault or an edition")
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
            }, "The semantic exception replay used unexpected installed packages")
            plan = verify_replayed_test_plan(
                root, replay["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            editions, tests = replay["editions"], replay["installed_tests"]
            recorded = json.loads(verify_file(root, tests["test_routes"]).read_bytes())
            require(plan == {"installed": RETAINED_SUITE} and recorded["suite"] == RETAINED_SUITE
                    and recorded["exit"] == 0 and editions.keys() == report["editions"].keys(),
                    "The semantic exception replay omitted an installed edition or retained test")
        for edition, proofs in editions.items():
            inputs = [json.loads(verify_file(root, proofs[key]).read_bytes()) for key in
                      ("fixture", "initial", "restart", "faults")]
            require(inspect_replay(*inputs) == report["cases"], f"Semantic exception outcomes changed in {edition}")
        observed = observe_junit(verify_file(root, tests["junit"]))
        require(Counter(result for outcomes in observed.values() for result in outcomes) == {"passed": 47},
                "Installed semantic exception test outcomes differ")
    return {
        "newly_qualified_operations": len(operations),
        "paired_cases": len(report["cases"]),
        "stable_reads_after_restart_per_edition": 10,
        "installed_test_passes": 47,
        "unqualified_faults": len(FAULTS),
        "remaining_contract_only_operations": sum(
            identity.startswith(PREFIX) and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
    }
