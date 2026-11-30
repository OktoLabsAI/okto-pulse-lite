"""Verify paired planning authoring and the authorized Mermaid change."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import re
from uuid import UUID

from verify_lite_planning_rest_replay import digest
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-planning-authoring-rest-replay.json")
DIAGRAM_EDIT = "api_routes:community:PUT:/api/v1/architecture/{design_id}/diagrams/{diagram_id}/payload"
LITE_ARCH_CASES = {"arch.payload.update", "arch.payload.stale", "arch.diff", "arch.diff.missing", "arch.diff.restart"}
STRUCTURAL_CASES = {"structure.create", "structure.replay", "structure.stale", "fixture.structure.readback"}
FRESHNESS_CASES = {"coverage.detail.restart", "impact.full.restart"}
SETTLED_CASES = {
    "coverage.detail", "coverage.first", "coverage.next", "impact.first", "impact.full", "impact.next",
}


def assembled_cases(files):
    initial = files["initial"]
    return {
        **{name: row for name, row in initial.items() if name in STRUCTURAL_CASES or name == "arch.create"},
        "task.options.incomplete": initial["task.options.initial"],
        **files["completed"],
        **files["legacy"],
        **files["restart"],
    }


def clock_marker(value):
    stamp = datetime.fromisoformat(value)
    if stamp.year < 2025:
        raise ValueError("A generated observation timestamp has invalid provenance")
    return {"fixture_time": True, "offset_aware": stamp.utcoffset() is not None}


def fixture_value(value, identities, field=""):
    if isinstance(value, dict):
        return {fixture_value(key, identities): fixture_value(item, identities, key) for key, item in value.items()}
    if isinstance(value, list):
        return [fixture_value(item, identities, field) for item in value]
    if isinstance(value, str):
        if field in {"created_at", "updated_at", "recorded_at", "checked_at"}:
            return clock_marker(value)
        for identity, label in identities.items():
            value = value.replace(identity, f"<{label}>")
    return value


def verify_planning_readbacks(raw, *, lite, settled=False):
    def body(name):
        return raw[name]["body"]

    restarts = {name for name in raw if name.endswith(".restart")}
    if len(restarts) != (13 if lite else 10):
        raise ValueError("The installed restart replay omitted a retained read")
    for name in restarts - FRESHNESS_CASES:
        if raw[name] != raw[name.removesuffix(".restart")]:
            raise ValueError(f"The persisted response changed on restart: {name}")

    coverage, after = (body(name) for name in ("coverage.detail", "coverage.detail.restart"))
    earlier_state, earlier_size = ("unknown", 33) if settled else ("incomplete", 28)
    for snapshot, state, size in ((coverage, earlier_state, earlier_size), (after, "unknown", 33)):
        if (snapshot["projection_freshness"]["state"] != state or len(snapshot["items"]) != size
                or snapshot["projection_freshness"]["projection_checkpoint"] is not None):
            raise ValueError("Coverage did not expose the observed checkpoint limitation")
    if coverage["structure"]["summary"] != after["structure"]["summary"] or coverage["delivery"] != after["delivery"]:
        raise ValueError("Completing graph work changed the recorded coverage facts")
    before_delivery, after_delivery = ([item for item in snapshot["items"] if item["kind"] == "delivery"]
                                       for snapshot in (coverage, after))
    if before_delivery != after_delivery or len(after_delivery) != 5:
        raise ValueError("The underlying delivery rows differ after restart")
    first, second, full, restored = (body("impact." + label) for label in ("first", "next", "full", "full.restart"))
    if (first["items"] + second["items"] != full["items"][:2] or first["counts"] != full["counts"]
            or second["counts"] != full["counts"] or full["counts"]["confirmed_link_targets"] != 4):
        raise ValueError("Decision impact paging did not preserve the observed targets")
    if full["items"] != restored["items"] or full["counts"] != restored["counts"]:
        raise ValueError("Decision impact lost persisted paths")

    edited = body("arch.payload.legacy_update")
    original, current = (body("fixture.arch.legacy_" + phase) for phase in ("original", "latest"))
    if original["payload"] == current["payload"] or edited["diagrams"][0]["content_hash"] != current["content_hash"]:
        raise ValueError("The updated Excalidraw payload was not retained")
    if raw["arch.create"]["status"] != 409 or body("fixture.arch.readonly_card") != []:
        raise ValueError("The Card architecture endpoint unexpectedly allowed a direct write")
    if raw["tests.unlink.once"]["status"] != 204 or raw["tests.unlink.repeat"]["status"] != 204:
        raise ValueError("Unlinking the same Test Card did not remain idempotent")
    other = body("tests.link.peer")["test_task_id"]
    if body("fixture.bug.final")["linked_test_task_ids"] != [other]:
        raise ValueError("Unlinking one regression test removed its sibling")
    if body("task.options.final")["cards"][0]["history_count"] != 2 or body("task.history.first")["total"] != 2:
        raise ValueError("Replaying the requirement write created an extra audit record")


def settled_planning_cases(raw, observations):
    cold = raw["coverage.detail.restart"]
    projection = observations["readiness"]
    checkpoints = ((cold, "unavailable", 5), (projection["partial"], "incomplete", 28),
                   (projection["materialized"], "unknown", 33))
    baseline = cold["body"]
    delivery = baseline["items"]
    for capture, state, count in checkpoints:
        body = capture["body"]
        freshness = body["projection_freshness"]
        if (capture["method"] != "GET" or capture["status"] != 200
                or freshness["state"] != state or freshness["projection_checkpoint"] is not None
                or len(body["items"]) != count or body["delivery"] != baseline["delivery"]
                or body["structure"]["summary"] != baseline["structure"]["summary"]
                or [row for row in body["items"] if row["kind"] == "delivery"] != delivery):
            raise ValueError("Graph activation changed a persisted planning fact or omitted a readiness state")
    before, after = (observations[label] for label in ("completed", "restart"))
    for cases, names in ((before, SETTLED_CASES), (after, {"coverage.detail", "impact.full"})):
        for name in names:
            if cases[name]["body"]["projection_freshness"]["state"] != "unknown":
                raise ValueError(f"The coverage query ran before the activated graph was ready: {name}")
    return raw | {name: before[name] for name in SETTLED_CASES} | {
        name + ".restart": after[name] for name in ("coverage.detail", "impact.full")
    }


def mermaid_result(raw, *, lite):
    create = raw["fixture.arch.create"]
    if not lite:
        if create["status"] != 422 or "must use format='excalidraw_json'" not in create["body"]["detail"]:
            raise ValueError("The tagged Mermaid authoring response differs from the observed scope")
        return {"create_status": 422, "format_supported": False}
    refusal = raw["lite.mermaid.rejected"]
    original = raw["fixture.diagram.original"]["body"]
    latest = raw["fixture.diagram.latest"]["body"]
    updated = raw["arch.payload.update"]["body"]
    if (create["status"] != 201 or refusal["status"] != 422 or "Parse error" not in refusal["body"]["detail"]
            or updated["version"] != create["body"]["version"] + 1
            or original["format"] != "mermaid" or latest["format"] != "mermaid"
            or original["content_hash"] == latest["content_hash"]
            or raw["lite.mermaid.historic"]["body"] != original or raw["lite.mermaid.retained"]["body"] != latest):
        raise ValueError("The Mermaid edit, parse rejection or prior revision was not preserved")
    return {"create_status": 201, "format_supported": True, "invalid_edit_status": 422,
            "historical_payload_verified": True, "current_payload_preserved": True}


def requirement_digests(raw):
    spec = raw["fixture.structure.final"]["body"]
    result = {}
    for requirement in spec["functional_requirements"]:
        identity = requirement["id"]
        if set(requirement) != {"id", "text", "status", "linked_task_ids"}:
            raise ValueError("The recorded requirement definitions changed beyond the fixture")
        value = digest({"spec_id": spec["id"], "requirement_type": "functional_requirement",
                        "id": identity, "definition": {"text": requirement["text"]}})
        result[f"fr:{identity}"] = value
    return result


def qualified_planning_cases(raw, ids):
    identities = dict(ids)
    authored = raw["arch.payload.legacy_update"]["body"]["diagrams"][0]["adapter_payload_ref"]
    UUID(authored)
    identities[authored] = "legacy_payload_storage_id"
    hashes = requirement_digests(raw)
    pair = [raw["impact." + name]["body"]["items"][0] for name in ("first", "next")]
    # The two leading targets tie on type and depth; raw UUID order picks their position.
    sorted_pair = sorted(pair, key=lambda item: fixture_value(item["target_ref"], identities))
    cases = {}
    for name, observation in raw.items():
        if name.startswith(("fixture.", "lite.")) or name in LITE_ARCH_CASES:
            continue
        case = deepcopy(observation)
        body = case["body"]
        if isinstance(body, dict) and "projection_freshness" in body:
            checkpoint = body["projection_freshness"]["source_checkpoint"]
            if not re.fullmatch(r"[0-9a-f]{64}", checkpoint):
                raise ValueError("Invalid source checkpoint in the captured graph read")
            body["projection_freshness"]["source_checkpoint"] = "<fixture source checkpoint>"
            if body["next_cursor"]:
                cursor = re.fullmatch(r"(spec-coverage-v1|decision-impact-v1):[0-9a-f]{64}:(\d+)", body["next_cursor"])
                if not cursor:
                    raise ValueError("Invalid cursor in the captured graph read")
                body["next_cursor"] = f"{cursor[1]}:<fixture scope>:{cursor[2]}"
            for item in body["items"]:
                if item.get("obligation_ref") in hashes and item.get("kind") == "delivery":
                    if item["semantic_sha256"] != hashes[item["obligation_ref"]]:
                        raise ValueError("The coverage digest does not bind this authored requirement")
                    item["semantic_sha256"] = "<verified fixture requirement digest>"
        if name in {"impact.first", "impact.next"}:
            body["items"] = [sorted_pair[0 if name.endswith("first") else 1]]
        normalized = fixture_value(case, identities)
        if name.startswith(("coverage.detail", "impact.full")):
            normalized["body"]["items"].sort(key=digest)
        cases[name] = {"operation": f"{case['method']}:{case['route']}",
                       "status": case["status"], "response_sha256": digest(normalized)}
    return cases


def verify_planning_authoring_replay(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-stage-validation-rest-replay.json").read_bytes())
    if any(report[key] != preceding[key] for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel")):
        raise ValueError("Unexpected release or pinned editions for planning authoring")
    cases = report["paired_cases"]
    operations = {"api_routes:community:" + row["operation"] for row in cases.values()}
    linked = {identity for identity, entry in entries.items() if EVIDENCE.as_posix() in entry["evidence"]}
    prior = contract_only_operations_at(report["input_commit"])
    if (len(cases) != 45 or len(operations) != 11 or linked != operations
            or not operations <= prior or not operations <= routes.keys()
            or matrix[DIAGRAM_EDIT]["authority"] != "A1-10" or matrix[DIAGRAM_EDIT]["disposition"] != "MODIFY"
            or any(matrix[key]["disposition"] != "KEEP" for key in operations - {DIAGRAM_EDIT})):
        raise ValueError("The installed planning replay did not qualify the intended operations")
    if set(report["observations"]) != {"tagged", "lite"} or report["installed_tests"]["passed"] != 76:
        raise ValueError("Both installed releases and all 76 selected tests must be captured")
    if verify_artifacts:
        for runner in report["runners"]:
            verify_file(root, runner)
        suite = report["installed_tests"]
        junit = suite["junit"]
        fresh = report.get("qualified_test_replay")
        if fresh:
            verify_file(root, fresh["runner"])
            plan = verify_replayed_test_plan(
                root, fresh["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            test_run = json.loads(verify_file(root, fresh["observed"]).read_bytes())
            if (plan != {"installed-tests": suite["suite"]} or test_run["exit"] != 0
                    or test_run["suite"] != suite["suite"]):
                raise ValueError("Installed planning tests used an unexpected selection")
            junit = fresh["junit"]
        observed = observe_junit(verify_file(root, junit))
        if Counter(outcome for result in observed.values() for outcome in result) != {"passed": 76}:
            raise ValueError("The installed planning tests differ from the recorded result")
        mermaid = report.get("fresh_mermaid_witness")
        if mermaid:
            if mermaid.keys() != report["observations"].keys():
                raise ValueError("The Mermaid replay must cover both installed editions")
            for edition, proof in mermaid.items():
                raw = json.loads(verify_file(root, proof).read_bytes())
                if mermaid_result(raw, lite=edition == "lite") != report["authorized_mermaid_outcome"][edition]:
                    raise ValueError(f"The authorized Mermaid behavior changed in {edition}")
                if edition == "lite":
                    for name in ("lite.mermaid.historic", "fixture.diagram.latest"):
                        if raw[name] != raw[name + ".restart"]:
                            raise ValueError(f"The Mermaid source changed after restart: {name}")
        observations = report["observations"]
        replay = report.get("qualified_rest_replay")
        if replay:
            for proof in replay["runners"]:
                verify_file(root, proof)
            observations = replay["observations"]
            if (observations.keys() != report["observations"].keys()
                    or replay["settled_digests"].keys() != SETTLED_CASES):
                raise ValueError("Expected both installed planning replays and the settled graph reads")
            cases = cases | {name: cases[name] | {"response_sha256": digest}
                             for name, digest in replay["settled_digests"].items()}
        for edition, proofs in observations.items():
            data = {name: json.loads(verify_file(root, proof).read_bytes()) for name, proof in proofs.items()}
            raw = assembled_cases(data)
            if replay:
                raw = settled_planning_cases(raw, data["settled"])
            verify_planning_readbacks(raw, lite=edition == "lite", settled=bool(replay))
            if mermaid_result(raw, lite=edition == "lite") != report["authorized_mermaid_outcome"][edition]:
                raise ValueError(f"The authored Mermaid delta differs from its capture in {edition}")
            if qualified_planning_cases(raw, data["identifiers"]) != cases:
                raise ValueError(f"Planning or legacy diagram wire results differ in {edition}")
    return {
        "paired_cases": len(cases), "newly_qualified_operations": len(operations),
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
        "installed_test_passes": report["installed_tests"]["passed"],
    }
