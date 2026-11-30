"""Verify paired installed catalog, gate and local Metrics HTTP observations."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path, PureWindowsPath
import re
from uuid import UUID

from verify_lite_planning_rest_replay import digest
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-catalog-gate-rest-replay.json")
R02_POLICY = "domain:core:src/okto_pulse/core/models/schemas.py#BoardSettings"
BINDING_READ = "checklist.binding.restart"
CLOCKS = {"created_at", "updated_at", "exported_at", "changed_at", "next_opt_in_prompt_after", "purged_at"}
GATE_CASES = {
    "fixture.checklist.state.reapplied": ("blocking", False),
    "fixture.checklist.existing_edition": ("advisory", True),
    "fixture.checklist.advisory_state": ("advisory", True),
}


def normalize_fixture_value(value, identities, key=""):
    if isinstance(value, dict):
        return {normalize_fixture_value(name, identities): normalize_fixture_value(item, identities, name)
                for name, item in value.items()}
    if isinstance(value, list):
        return [normalize_fixture_value(item, identities, key) for item in value]
    if isinstance(value, str):
        if key in CLOCKS:
            timestamp = datetime.fromisoformat(value)
            if timestamp.year < 2025:
                raise ValueError(f"Expected a recent fixture clock value: {key}")
            return {"fixture_timestamp": True, "offset_aware": timestamp.utcoffset() is not None}
        for identity, label in identities.items():
            value = value.replace(identity, f"<{label}>")
    return value


def normalize_settings(settings, *, lite):
    if (settings.pop("allow_agent_self_answering") is not lite
            or settings.pop("reviewer_separation_mode") != ("warn" if lite else "enforce")):
        raise ValueError("Unexpected BoardSettings default before R02 normalization")


def qualified_catalog_cases(raw, identifiers, state, *, home, lite):
    identities = dict(identifiers)
    for identity, label in identities.items():
        if label == "mockup":
            if not re.fullmatch(r"sm_[0-9a-f]{8}", identity):
                raise ValueError("Invalid generated mockup identifier")
        else:
            UUID(identity)
    pinned_template = raw["guideline.defaults.write"]["body"]["id"]
    UUID(pinned_template)
    identities[pinned_template] = "template_with_default_guideline"
    binding = state["blocking_digest"]
    if (binding != state["reapplied_blocking_digest"] or binding != state["advisory_digest"]
            or not re.fullmatch(r"[0-9a-f]{64}", binding)):
        raise ValueError("The checklist versions did not keep the same binding identity")
    identities[binding] = "checklist_binding_digest"

    cases = {}
    for name, record in raw.items():
        if name.startswith("fixture.") or name == BINDING_READ:
            continue
        case = deepcopy(record)
        body = case["body"]
        if name == "guideline.defaults.write":
            normalize_settings(body["settings_payload"], lite=lite)
        if name.startswith("resource.") and ".configure." in name:
            normalize_settings(body["settings"], lite=lite)
        if name.startswith("template.export."):
            for item in body["items"]:
                normalize_settings(item["settings_payload"], lite=lite)
        if name == "bootstrap.config":
            body["script"], replacements = re.subn(
                r"(MCP_URL: 'http://(?:localhost|127\.0\.0\.1):)\d+(')",
                r"\g<1><fixture port>\2", body["script"],
            )
            if replacements != 1:
                raise ValueError("A single generated MCP port must appear in the SPA startup configuration")
        if name.startswith("metrics.summary."):
            directory = PureWindowsPath(body["metrics_dir"])
            if directory != PureWindowsPath(home) / "metrics":
                raise ValueError("Metrics summary escaped the temporary home")
            body["metrics_dir"] = "<fixture home>/metrics"
        if name == "metrics.export":
            export = PureWindowsPath(body["output_path"])
            if (export.parent != PureWindowsPath(home) / "metrics" / "exports"
                    or not re.fullmatch(r"metrics-export-\d{8}T\d{6}Z\.jsonl", export.name)):
                raise ValueError("Unexpected local Metrics export path")
            body["output_path"] = "<fixture home>/metrics/exports/<fixture export>.jsonl"
        normalized = normalize_fixture_value(case, identities)
        cases[name] = {
            "operation": f"{case['method']}:{case['route']}",
            "status": case["status"],
            "response_sha256": digest(normalized),
        }
    return cases


def verify_runtime_effects(raw, state):
    def body(name):
        return raw[name]["body"]

    for name in ("design.catalog.final", "design.single.final", "guideline.candidates.final",
                 "guideline.detail", "metrics.summary.final", "resource.coverage.off"):
        before, after = (deepcopy(body(case)) for case in (name, name + ".restart"))
        if name.startswith("design."):
            before.pop("exported_at")
            after.pop("exported_at")
        if before != after:
            raise ValueError(f"The persisted record changed on restart: {name}")
    before = deepcopy(body("template.export.final")["items"])
    pins = body("guideline.defaults.write")["guideline_default_refs"]
    pin, = pins
    candidates = body("guideline.candidates.final.restart")["candidates"]
    candidate, = (item for item in candidates if item["guideline_id"] == state["guideline"])
    expected_pin = {"guideline_id": candidate["guideline_id"], "priority": candidate["priority"],
                    **candidate["head_revision"]}
    if (pin != expected_pin or pin["priority"] != 4 or not candidate["is_default"]
            or candidate["head_revision"] != candidate["default_revision"]):
        raise ValueError("The imported template did not retain the selected immutable guideline revision")
    original = before[-1]
    expected = [*before[:-1], {**original, "is_active": False}, {**original, "guideline_default_refs": pins}]
    if expected != body("template.export.final.restart")["items"]:
        raise ValueError("The imported Board template changed beyond the authored guideline binding")
    if body(BINDING_READ) != body("checklist.binding.set")["effective"]:
        raise ValueError("The blocking checklist mode did not persist through restart")
    for name, (mode, allowed) in GATE_CASES.items():
        gate = body(name)["gate"]
        expected = body("checklist.binding.reapply_blocking" if mode == "blocking" else "checklist.binding.advisory")
        if gate["mode"] != mode or gate["allowed"] is not allowed or body(name)["binding"] != expected["effective"]:
            raise ValueError(f"The checklist mode was ineffective: {name}")
        if not allowed and gate["reason"] != "checklist_receipt_required":
            raise ValueError("The blocking checklist did not require its receipt")
    for mode, enabled in (("off", False), ("on", True)):
        coverage = body(f"resource.mockup.coverage.{mode}")
        required, = coverage["required_resources"]
        expected_uncovered = [(state["mockup"], "uncovered")] if enabled else []
        if (coverage["enabled"] is not enabled or coverage["allowed"] is enabled
                or required["resource_type"] != "mockup" or required["id"] != state["mockup"]
                or [(row["resource_id"], row["reason"]) for row in coverage["uncovered_resources"]] != expected_uncovered):
            raise ValueError(f"The resource gate lost or misclassified the mockup obligation: {mode}")


def verify_catalog_gate_replay(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-cold-board-delete-fix.json").read_bytes())
    if any(report[key] != preceding[key] for key in ("tags", "lite_source_commit", "lite_wheel")):
        raise ValueError("The catalog and gate replay used an unexpected runtime")
    policy = matrix[R02_POLICY]
    if policy["disposition"] != "MODIFY" or "R02" not in policy["authority"].split("/"):
        raise ValueError("The two BoardSettings defaults must follow their recorded authority")
    cases = report["paired_cases"]
    operations = {"api_routes:community:" + row["operation"] for row in cases.values()}
    linked = {identity for identity, row in entries.items() if EVIDENCE.as_posix() in row["evidence"]}
    prior = contract_only_operations_at(report["input_commit"])
    if (len(cases) != 56 or len(operations) != 22 or linked != operations
            or not operations <= routes.keys() or not operations <= prior
            or any(matrix[key]["disposition"] != "KEEP" for key in operations)):
        raise ValueError("The installed cases did not qualify the intended retained operations")
    if set(report["observations"]) != {"tagged", "lite"}:
        raise ValueError("Both installed editions must be captured")
    if verify_artifacts:
        for artifact in (report["lite_wheel"], *report["tagged_wheels"].values(), *report["runners"]):
            verify_file(root, artifact)
        fresh = report.get("qualified_replay")
        observations = report["observations"]
        suites = report["installed_tests"]
        if fresh:
            observations = fresh["observations"]
            for runner in fresh["runners"]:
                verify_file(root, runner)
            plan = verify_replayed_test_plan(
                root, fresh["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            if plan != {name: suite["suite"] for name, suite in suites.items()} or fresh["installed_tests"].keys() != suites.keys():
                raise ValueError("The Catalog Gate replay used an unexpected test selection")
        if set(observations) != {"tagged", "lite"}:
            raise ValueError("Both installed editions must have replay artifacts")
        for edition, proofs in observations.items():
            paths = {key: verify_file(root, proof) for key, proof in proofs.items()}
            raw = {
                **json.loads(paths["before_restart"].read_bytes()),
                **json.loads(paths["after_restart"].read_bytes()),
            }
            state = json.loads(paths["state"].read_bytes())
            ids = json.loads(paths["identifiers"].read_bytes())
            verify_runtime_effects(raw, state)
            home = fresh["fixture_homes"][edition] if fresh else paths["state"].parent / "home"
            if qualified_catalog_cases(raw, ids, state, home=home, lite=edition == "lite") != cases:
                raise ValueError(f"Catalog or gate wire responses differ in {edition}")
        for name, suite in suites.items():
            proof = suite["junit"]
            if fresh:
                installed = fresh["installed_tests"][name]
                observed = json.loads(verify_file(root, installed["observed"]).read_bytes())
                if observed["exit"] != 0 or observed["suite"] != suite["suite"]:
                    raise ValueError(f"Installed Catalog Gate test selection differs: {name}")
                proof = installed["junit"]
            junit = observe_junit(verify_file(root, proof))
            if Counter(outcome for result in junit.values() for outcome in result) != {"passed": suite["passed"]}:
                raise ValueError("Installed catalog, gate or Metrics test results differ from the capture")
    return {
        "paired_cases": len(cases), "newly_qualified_operations": len(operations),
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(row["evidence"]) == CONTRACT_REPORTS
            for identity, row in entries.items()
        ),
        "installed_test_passes": sum(suite["passed"] for suite in report["installed_tests"].values()),
    }
