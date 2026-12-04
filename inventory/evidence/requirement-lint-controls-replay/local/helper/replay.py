"""Replay current-edition Requirement Lint across a Board policy change and restart."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

SETTING = "require_spec_validation"
MISSING = ("blocked", "blocking", "failed", ["requirement_lint_required"])
ACCEPTED = ("ready", "blocking", "accepted", [])
DISABLED = ("ready", "off", "off", [])


def qualified_packages(edition):
    def inventory(name):
        return json.loads((ROOT / "inventory" / name).read_bytes())

    tagged = inventory("r5-scenario-board-policies-restart.json")
    lite = inventory("r5-scope-progress-pagination-keyboard.json")
    packages = tagged["tagged_wheels"].values() if edition == "baseline" else [lite["wheel"]]
    evidence = []
    site = Path(sys.prefix) / "Lib/site-packages"
    for proof in packages:
        archive_dir = ROOT / ("dist/baseline" if edition == "baseline" else "dist")
        wheel = archive_dir / Path(proof["path"]).name
        assert sha256(wheel.read_bytes()).hexdigest() == proof["sha256"]
        with ZipFile(wheel) as archive:
            names = [name for name in archive.namelist()
                     if name.startswith(("okto_pulse/", "pulse_lite/", "core/")) and not name.endswith("/")]
            assert names and all(archive.read(name) == (site / name).read_bytes() for name in names)
        evidence.append({"proof": proof, "package_members": len(names)})
    return evidence


def make_spec(api, name, enabled):
    board = api.call(name + ".board", "POST", "/boards", 201, {
        "name": f"Lint policy {name}", "settings": {SETTING: enabled},
    })
    spec = api.call(name + ".spec", "POST", f"/boards/{board['id']}/specs", 201, {
        "title": "Show the saved note",
        "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Show the note and its saved status."}],
    })
    spec_path = f"/specs/{spec['id']}"
    assert api.call(name + ".review", "POST", spec_path + "/move", 200, {"status": "review"})["status"] == "review"
    return f"/boards/{board['id']}", spec_path


def inspect_gate(api, name, spec, expected, *, receipt=None):
    before = api.call(name + ".before", "GET", spec)
    cycle = api.call(name + ".cycle", "GET", spec + "/validation-cycle?include_planning=true")
    gate, = [item for item in cycle["planning_readiness"]["components"] if item["key"] == "requirement_lint"]
    outcome = (gate["state"], gate["mode"], gate["native_result"], gate["reason_codes"])
    assert outcome == expected and gate["result_ids"] == ([receipt] if receipt else []), (name, gate)
    assert api.call(name + ".after", "GET", spec) == before
    return {"decision": list(outcome), "edition": before["edition"], "receipt_selected": receipt is not None}


def record_lint(api, name, spec):
    preflight = api.call(name + ".preflight", "GET", spec + "/requirement-lint/preflight")
    fence = preflight["submission_fence"]
    payload = {
        "assessment_kind": "requirement_lint", "idempotency_key": name, "ruleset_digest": preflight["ruleset_digest"],
        "expected_subject_version": fence["expected_subject_version"],
        "expected_subject_edition": preflight["subject_edition"],
        "expected_head_revision": fence["expected_head_revision"],
        "assessment": {"score": 1, "summary": "One advisory finding.",
                       "findings": [{"finding_key": "status-clarity", "category_code": "functional_scope_behavior",
                                     "severity": "high", "confidence": 0.95, "deterministic": False,
                                     "title": "Clarify the label", "detail": "Describe the saved status label.",
                                     "anchor": {"anchor_type": "whole_artifact"}}]},
    }
    saved = api.call(name + ".submit", "POST", spec + "/requirement-lint", 201, payload)
    assert saved["subject_edition"] == preflight["subject_edition"] and not saved["idempotent_replay"]
    return saved["result_id"], payload


def run():
    edition, label = sys.argv[1:]
    folder = LAB / label
    folder.mkdir(exist_ok=False)
    packages = qualified_packages(edition)
    api = Replay(folder)
    home = folder / "home"
    seen = {}
    try:
        with serve(edition, folder, home, 1, []) as api.origin:
            edited, spec = make_spec(api, "edited", True)
            control, comparison = make_spec(api, "control", False)
            initial = api.call("edited.initial", "GET", edited)["settings"]
            control_initial = api.call("control.initial", "GET", control)["settings"]
            seen["missing"] = inspect_gate(api, "missing", spec, MISSING)
            seen["disabled"] = inspect_gate(api, "disabled", comparison, DISABLED)
            refused = api.call("review_lint_admission", "GET", spec + "/requirement-lint/preflight", 409)
            assert refused["detail"]["details"]["reason_code"] == "requirement_lint_subject_not_approved"
            approved = api.call("approve", "POST", spec + "/move", 200, {"status": "approved"})
            assert approved["status"] == "approved" and approved["edition"] == seen["missing"]["edition"]
            receipt, first_payload = record_lint(api, "first", spec)
            seen["findings_accepted"] = inspect_gate(api, "findings_accepted", spec, ACCEPTED, receipt=receipt)
        with serve(edition, folder, home, 2, []) as api.origin:
            seen["current_after_restart"] = inspect_gate(api, "current_after_restart", spec, ACCEPTED, receipt=receipt)
            new = api.call("new_edition", "POST", spec + "/move", 200, {"status": "draft"})
            assert new["status"] == "draft" and new["edition"] == seen["missing"]["edition"] + 1
            assert api.call("review_new", "POST", spec + "/move", 200, {"status": "review"})["status"] == "review"
            seen["old_edition_missing"] = inspect_gate(api, "old_edition_missing", spec, MISSING)
            approved = api.call("approve_new", "POST", spec + "/move", 200, {"status": "approved"})
            assert approved["status"] == "approved" and approved["edition"] == new["edition"]
            conflict = api.call("old_fence", "POST", spec + "/requirement-lint", 409, first_payload)
            assert conflict["detail"]["details"]["reason_code"] == "requirement_lint_submission_fence_conflict", conflict
            history = api.call("prior_receipt", "GET", f"/quality-assessment-receipts/{receipt}")
            assert history["receipt"]["id"] == receipt and history["currentness"] != "current", history
            saved = api.call("edit", "PATCH", edited, 200, {"settings": {SETTING: False}})["settings"]
            assert saved == {**initial, SETTING: False}
            seen["override_off"] = inspect_gate(api, "override_off", spec, DISABLED)
        with serve(edition, folder, home, 3, []) as api.origin:
            assert api.call("edited.reloaded", "GET", edited)["settings"] == saved
            assert api.call("control.reloaded", "GET", control)["settings"] == control_initial
            seen["off_after_restart"] = inspect_gate(api, "off_after_restart", spec, DISABLED)
            assert api.call("restore", "PATCH", edited, 200, {"settings": {SETTING: True}})["settings"] == initial
            seen["restored_requires_current"] = inspect_gate(api, "restored_requires_current", spec, MISSING)
            replacement, _ = record_lint(api, "second", spec)
            assert replacement != receipt
            seen["new_edition_accepted"] = inspect_gate(api, "new_edition_accepted", spec, ACCEPTED, receipt=replacement)
            seen["control_still_off"] = inspect_gate(api, "control_still_off", comparison, DISABLED)
        write_json(folder / "observed.json", {"packages": packages, "original_stores_used": False, "outcomes": seen})
        print(f"{edition}: {len(seen)} Requirement Lint decisions after two restarts.")
    finally:
        write_json(folder / "http.json", api.cases)


if __name__ == "__main__":
    run()
