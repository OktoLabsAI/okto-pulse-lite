"""Verify paired installed stage, validation and entity export HTTP results."""

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from verify_lite_planning_rest_replay import digest
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-stage-validation-rest-replay.json")
TRANSITION = "api_routes:community:POST:/api/v1/ideations/{ideation_id}/move"
RESOURCE_CASE = "ideation.move.resource_refused"
TIMESTAMPS = {"created_at", "updated_at", "recorded_at"}
RECEIPT_DIGESTS = ("authority_digest", "request_digest", "run_identity_digest")
EXPORT_CLOCK = re.compile(
    r"(?P<label>\*\*Generated at:\*\* |<b>Generated at</b>)(?P<time>[\dT:+.\-]+)"
)
EXPORT_CASES = {"export.download.markdown", "export.download.html"}


def assembled_cases(observed):
    setup_names = {
        "ideation.create.primary", "ideation.create.blocked", "refinement.create.before_done",
        "ideation.quality.empty", "fixture.board",
    }
    return {
        **{key: value for key, value in observed["setup"].items() if key in setup_names},
        **{key: value for key, value in observed["lint"].items() if key.startswith(("workspace.", "spec.audit."))},
        **{key: value for key, value in observed["common"].items()
           if key not in {"refinement.create.inherited", "workspace.final"}},
        **{key: value for key, value in observed["ledger"].items()
           if not key.startswith(("refinement.audit.", "refinement.cycle.", "refinement.skip."))
           and key != "refinement.quality.current"},
        **{key: value for key, value in observed["stage_readbacks"].items()
           if key.startswith(("ideation.snapshots.", "ideation.cycle.")) or key == "fixture.board.policy"},
        **observed["approved_refinement"],
        **observed["restart"],
    }


def clock_value(value):
    stamp = datetime.fromisoformat(value)
    if stamp.year < 2025:
        raise ValueError("Expected a generated fixture timestamp")
    return {"fixture_clock": True, "offset_aware": stamp.utcoffset() is not None}


def fixture_value(value, identities, field=""):
    if isinstance(value, dict):
        return {fixture_value(key, identities): fixture_value(item, identities, key) for key, item in value.items()}
    if isinstance(value, list):
        return [fixture_value(item, identities, field) for item in value]
    if isinstance(value, str):
        if field in TIMESTAMPS:
            return clock_value(value)
        for identity, label in identities.items():
            value = value.replace(identity, f"<{label}>")
    return value


def add_workspace_identities(raw, identities, *, lite):
    states = [raw["workspace." + step]["body"] for step in ("before", "after", "final")]
    original, updated, final = states
    for response in states:
        if response["subjects"][1]["token"] is not None:
            raise ValueError("The missing workspace subject must not have a token")
    by_name = {
        "workspace authority": lambda value: value["authority"],
        "workspace spec": lambda value: value["subjects"][0]["token"],
        "workspace collection": lambda value: value["subjects"][2]["token"],
    }
    settings = raw["fixture.board"]["body"]["settings"]
    policy = raw["fixture.board.policy"]["body"]["settings"]
    if settings["allow_agent_self_answering"] is not lite or policy["allow_agent_self_answering"] is not True:
        raise ValueError("The adopted fixture policy did not account for the recorded R02 default")
    change_by_policy = 0 if lite else 1
    for name, token in by_name.items():
        first, second, third = map(token, (original, updated, final))
        if not re.fullmatch(r"[0-9a-f]{32}", first["incarnation"]):
            raise ValueError("Invalid workspace incarnation")
        if not first["incarnation"] == second["incarnation"] == third["incarnation"]:
            raise ValueError("The workspace incarnation was replaced by an ordinary mutation")
        if name == "workspace authority":
            if second["revision"] != first["revision"]:
                raise ValueError("A Spec validation write must not replace the Board authority")
        elif second["revision"] <= first["revision"]:
            raise ValueError("The committed Spec validation did not advance its workspace token")
        expected_delta = 0 if name == "workspace spec" else change_by_policy
        if third["revision"] - second["revision"] != expected_delta:
            raise ValueError("The explicit Board policy edit did not produce the expected token change")
        identities[first["incarnation"]] = name
    return change_by_policy


def verify_stage_round_trips(raw):
    def body(name):
        return raw[name]["body"]

    restarts = {key for key in raw if key.endswith(".restart")}
    if len(restarts) != 12 or any(raw[name] != raw[name.removesuffix(".restart")] for name in restarts):
        raise ValueError("A persisted installed stage response changed on restart")
    exceptions = body("refinement.audit.with_override")["technical_audit"]["exceptions"]
    record, = exceptions
    if (record["exception_type"], record["status"], record["exception_id"]) != (
        "ambiguity_gate_skip", "active", body("refinement.skip.enable")["activity_id"],
    ):
        raise ValueError("The completed validation did not retain its exact override")
    if body("refinement.skip.stale")["detail"]["error_code"] != "version_conflict":
        raise ValueError("A stale refinement version was not rejected")
    for kind, cycle in (("ideation", "completed"), ("refinement", "completed")):
        expected = body(f"{kind}.cycle.{cycle}")
        if expected["subject_status"] != "done" or expected["current_result"] is None:
            raise ValueError(f"The final {kind} did not retain its validation result")
    doc_snapshot = body("export.preflight.current")["snapshot_fingerprint"]
    if (doc_snapshot == body("export.preflight.initial")["snapshot_fingerprint"]
            or body("export.download.stale")["detail"]["details"]["current_snapshot_fingerprint"] != doc_snapshot):
        raise ValueError("The previous preflight was not invalidated by the authored change")
    for format_name in ("markdown", "html"):
        rendered = body("export.download." + format_name)
        if ("Export layout proof revised" not in rendered["document"]
                or rendered["headers"]["X-Export-Snapshot-Fingerprint"] != doc_snapshot
                or rendered["headers"]["Cache-Control"] != "private, no-store"):
            raise ValueError(f"The {format_name} attachment does not describe the confirmed snapshot")


def normalize_export_record_clocks(document, record):
    for field, label in (("created_at", "Created At"), ("updated_at", "Updated At")):
        expected = datetime.fromisoformat(record[field])
        if expected.tzinfo is None:
            expected = expected.replace(tzinfo=timezone.utc)
        pattern = re.compile(
            rf'(?P<label>\*\*{label}\*\*\n\n|<span class="record-time">{label}: )'
            r'(?P<time>[\dT:+.\-]+)(?=</span>|\n|$)'
        )
        matches = list(pattern.finditer(document))
        if len(matches) != 1 or datetime.fromisoformat(matches[0]["time"]) != expected:
            raise ValueError(f"The report clock differs from the authored entity: {field}")
        document = pattern.sub(r"\g<label>" + f"<fixture {field}>", document)
    return document


def qualified_stage_cases(raw, ids, *, lite, normalize_record_clocks=False):
    identities = dict(ids)
    policy_offset = add_workspace_identities(raw, identities, lite=lite)
    cases = {}
    for name, observation in raw.items():
        if name.startswith("fixture.") or name == RESOURCE_CASE:
            continue
        case = deepcopy(observation)
        body = case["body"]
        if name.startswith(("ideation.quality.", "refinement.quality.")) and case["status"] == 200:
            receipt = body["receipt"]
            for field in RECEIPT_DIGESTS:
                if not re.fullmatch(r"[0-9a-f]{64}", receipt[field]):
                    raise ValueError(f"Invalid generated receipt digest: {field}")
                receipt[field] = f"<fixture {field}>"
        if name.startswith("refinement.research.head"):
            entry = body["entry"]
            if entry["content_digest"] != digest({"digest_contract": "research-decision-content/v1", **entry["content"]}):
                raise ValueError("The ledger digest must match the stored decision content")
            entry["content_digest"] = "<verified fixture content digest>"
        if name in {"workspace.final", "workspace.final.restart"}:
            body["authority"]["revision"] -= policy_offset
            body["subjects"][2]["token"]["revision"] -= policy_offset
        if name in EXPORT_CASES:
            def export_clock(match):
                clock_value(match["time"])
                return match["label"] + "<fixture generation clock>"
            body["document"], count = EXPORT_CLOCK.subn(export_clock, body["document"])
            if count != 1:
                raise ValueError("Expected a single document generation clock")
            if normalize_record_clocks:
                body["document"] = normalize_export_record_clocks(
                    body["document"], raw["fixture.export.change"]["body"]
                )
        normalized = fixture_value(case, identities)
        cases[name] = {"operation": f"{case['method']}:{case['route']}",
                       "status": case["status"], "response_sha256": digest(normalized)}
    return cases


def resource_transition_outcome(raw, *, lite):
    witness = raw[RESOURCE_CASE]
    if raw["fixture.resource_control.read"]["body"]["status"] != "evaluating":
        raise ValueError("The rejected transition changed the Ideation")
    if lite:
        detail = witness["body"]["detail"]
        reasons = sorted(item["resource_type"] for item in detail["details"]["blocking_resources"])
        if witness["status"] != 409 or detail["error"] != "resource_gate_missing_resources" or reasons != ["architecture", "mockup"]:
            raise ValueError("Lite lost the authorized typed Resource Gate conflict")
        return {"status": 409, "error": detail["error"], "blocking_resources": reasons, "persisted_status": "evaluating"}
    if witness["status"] != 500 or witness["body"] != "Internal Server Error":
        raise ValueError("Missing the tagged Resource Gate refusal witness")
    return {"status": 500, "persisted_status": "evaluating"}


def verify_stage_validation_replay(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    prior_run = json.loads((root / "inventory/r5-exploration-rest-replay.json").read_bytes())
    if any(report[key] != prior_run[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")):
        raise ValueError("Unexpected release or pinned edition for stage validation")
    cases = report["paired_cases"]
    operations = {"api_routes:community:" + item["operation"] for item in cases.values()}
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    prior = contract_only_operations_at(report["input_commit"])
    if (len(cases) != 67 or len(operations) != 18 or linked != operations
            or not operations <= prior or not operations <= routes.keys()
            or matrix[TRANSITION]["authority"] != "M08/A1-06" or matrix[TRANSITION]["disposition"] != "MODIFY"
            or any(matrix[key]["disposition"] != "KEEP" for key in operations - {TRANSITION})):
        raise ValueError("The stage replay did not qualify the intended retained operations")
    if set(report["observations"]) != {"tagged", "lite"} or report["installed_tests"]["passed"] != 186:
        raise ValueError("Both editions and the full installed selected suite must be witnessed")
    if verify_artifacts:
        for proof in report["runners"]:
            verify_file(root, proof)
        suite = report["installed_tests"]
        junit = suite["junit"]
        fresh = report.get("qualified_test_replay")
        if fresh:
            verify_file(root, fresh["runner"])
            plan = verify_replayed_test_plan(
                root, fresh["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            observed = json.loads(verify_file(root, fresh["observed"]).read_bytes())
            if (plan != {"installed-tests": suite["suite"]} or observed["exit"] != 0
                    or observed["suite"] != suite["suite"]):
                raise ValueError("Installed stage validation used an unexpected test selection")
            junit = fresh["junit"]
        tests = observe_junit(verify_file(root, junit))
        if Counter(outcome for result in tests.values() for outcome in result) != {"passed": 186}:
            raise ValueError("Installed stage validation tests differ from their captured result")
        observations = report["observations"]
        replay = report.get("qualified_rest_replay")
        if replay:
            for proof in replay["runners"]:
                verify_file(root, proof)
            observations = replay["observations"]
            if observations.keys() != report["observations"].keys() or replay["export_digests"].keys() != EXPORT_CASES:
                raise ValueError("Expected both installed stage captures and both report formats")
            cases = cases | {
                name: cases[name] | {"response_sha256": value}
                for name, value in replay["export_digests"].items()
            }
        for edition, proofs in observations.items():
            data = {name: json.loads(verify_file(root, proof).read_bytes()) for name, proof in proofs.items()}
            raw = assembled_cases(data)
            verify_stage_round_trips(raw)
            if qualified_stage_cases(raw, data["identifiers"], lite=edition == "lite",
                                     normalize_record_clocks=bool(replay)) != cases:
                raise ValueError(f"Stage validation or export wire results differ in {edition}")
            if resource_transition_outcome(raw, lite=edition == "lite") != report["authorized_resource_conflict"][edition]:
                raise ValueError(f"Resource Gate witness differs from the recorded delta in {edition}")
    return {
        "paired_cases": len(cases), "newly_qualified_operations": len(operations),
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
        "installed_test_passes": report["installed_tests"]["passed"],
    }
