"""Exercise native Spec completion against saved Board and Spec coverage controls."""

import asyncio
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlencode
from unittest.mock import patch
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path(sys.argv[3]).resolve()
sys.path.insert(0, str(LAB / "helper"))
from replay import Replay, seal_spec_fixtures, serve, write_json
from stage_replay import opener


EDITION = sys.argv[1]
SETTING = "skip_test_coverage_global"
SPEC_OVERRIDE = "skip_test_coverage"
BOARD_FIELDS = {
    SETTING: False, "delivery_evidence_gate": "advisory", "missing_link_gate": "advisory",
    "skip_cognitive_consolidation": True, "require_spec_resource_task_coverage": False,
    "auto_derive_spec_resources_enabled": False, "skip_task_requirement_link_gate_global": True,
}


def verify_packages():
    base = json.loads((REPO / "inventory/r5-scenario-board-policies-restart.json").read_bytes())
    packages = base["tagged_wheels"].values() if EDITION == "baseline" else [base["lite_wheel"]]
    results = []
    for package in packages:
        archive_dir = REPO / "dist" / ("baseline" if EDITION == "baseline" else "historical/" + package["sha256"])
        wheel = archive_dir / Path(package["path"]).name
        assert sha256(wheel.read_bytes()).hexdigest() == package["sha256"]
        with ZipFile(wheel) as archive:
            members = [info.filename for info in archive.infolist()
                       if not info.is_dir() and info.filename.startswith(("okto_pulse/", "pulse_lite/", "core/"))]
            site = Path(sys.prefix) / "Lib/site-packages"
            assert members and all(archive.read(name) == (site / name).read_bytes() for name in members)
        results.append({"proof": package, "package_members": len(members)})
    return results


def create_fixtures(client, home, name, cases):
    result = client.call(f"{name}.create", "POST", "/boards", 201,
                         {"name": f"Spec coverage {name}", "settings": BOARD_FIELDS})
    board = result["id"]
    assert result["settings"][SETTING] is False
    fixtures = {}
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    for case in cases:
        label = f"{name}.{case}"
        created = client.call(f"{label}.create", "POST", f"/boards/{board}/specs", 201, {
            "title": f"Spec coverage {label}", "delivery_context": "greenfield",
            "acceptance_criteria": [{"id": "ac_note", "text": "The note is visible."}],
        })
        spec = created["id"]
        assert created["acceptance_criteria"][0]["id"] == "ac_note" and not created["test_scenarios"]
        if case == "override":
            edited = client.call(f"{label}.override", "PATCH", f"/specs/{spec}", 200, {SPEC_OVERRIDE: True})
            assert edited[SPEC_OVERRIDE] is True
        for resource in ("architecture", "mockup", "knowledge_base"):
            client.call(f"{label}.{resource}", "POST", f"/resource-gate/spec/{spec}/not-applicable?board_id={board}",
                        200, {"resource_type": resource, "justification": "Outside this disposable coverage fixture."})
        if case == "pending":
            client.call(f"{label}.task", "POST", f"/boards/{board}/cards", 201, {"title": "Incomplete Task", "spec_id": spec})
        with closing(sqlite3.connect(database, timeout=30)) as db:
            with db:
                assert db.execute("UPDATE specs SET status = 'in_progress' WHERE id = ?", (spec,)).rowcount == 1
                owner, = db.execute("SELECT created_by FROM specs WHERE id = ?", (spec,)).fetchone()
        fixtures[case] = {"id": spec, "owner": owner}
    asyncio.run(seal_spec_fixtures(database, board, fixtures))
    return {"board": board, "specs": fixtures}


def settings(client, label, group, original, skip):
    selected = client.call(label, "GET", f"/boards/{group['board']}")["settings"]
    assert selected == {**original, SETTING: skip}


def history(home, spec):
    database, = home.rglob("pulse.db")
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        count, = db.execute("SELECT count(*) FROM spec_history WHERE spec_id = ? AND action = 'status_changed'", (spec,)).fetchone()
    return count


def check(client, home, label, group, case, blocker):
    spec = group["specs"][case]["id"]
    path = f"/specs/{spec}"
    before = client.call(label + ".before", "GET", path)
    assert before["status"] == "in_progress" and history(home, spec) == 0
    query = urlencode({"entity_type": "spec", "entity_id": spec})
    preview = client.call(label + ".preview", "GET", f"/boards/{group['board']}/allowed-transitions?{query}")
    edge, = (edge for edge in preview["allowed_transitions"] if edge["to_status"] == "done")
    reason = edge["blocked_reason"]
    print(label, reason, flush=True)
    assert (reason.startswith(blocker + ":") if blocker else reason is None), edge
    status = 409 if blocker else 200
    changed = client.call(label + ".move", "POST", path + "/move", status, {"status": "done"})
    after = client.call(label + ".after", "GET", path)
    count = history(home, spec)
    if blocker:
        detail = changed["detail"]
        assert detail["code"] == blocker and detail["details"]["gate_type"] == "spec_completion", detail
        assert detail["details"]["entity_id"] == spec and detail["details"]["blocked_transition"] == "done", detail
        assert after == before and count == 0
    else:
        assert changed["status"] == after["status"] == "done" and count == 1
    assert after["acceptance_criteria"] == before["acceptance_criteria"] and after["test_scenarios"] == before["test_scenarios"]
    return {"reason": blocker, "http": status, "status": after["status"], "status_history": count,
            "spec_override": before[SPEC_OVERRIDE], "coverage_facts_preserved": True}


def run():
    root = LAB / sys.argv[2]
    root.mkdir(exist_ok=False)
    home = root / "home"
    witness = {"packages": verify_packages(), "original_stores_used": False}
    client = Replay(root)
    result = {}
    try:
        with serve(EDITION, root, home, 1, []) as client.origin:
            edited = create_fixtures(client, home, "edited", ("plain", "pending", "rollback"))
            control = create_fixtures(client, home, "control", ("plain", "override"))
            original = {side: client.call(f"{side}.settings", "GET", f"/boards/{group['board']}")["settings"]
                        for side, group in (("edited", edited), ("control", control))}
            result["edited_before"] = check(client, home, "edited_before", edited, "plain", "coverage_incomplete")
            result["control_override"] = check(client, home, "control_override", control, "override", None)
            client.call("edit", "PATCH", f"/boards/{edited['board']}", 200, {"settings": {SETTING: True}})
        with serve(EDITION, root, home, 2, []) as client.origin:
            settings(client, "edited.reloaded", edited, original["edited"], True)
            settings(client, "control.reloaded", control, original["control"], False)
            result["edited_after_restart"] = check(client, home, "edited_after_restart", edited, "plain", None)
            result["edited_pending"] = check(client, home, "edited_pending", edited, "pending", "cards_incomplete")
            result["control_after_restart"] = check(client, home, "control_after_restart", control, "plain", "coverage_incomplete")
            client.call("restore", "PATCH", f"/boards/{edited['board']}", 200, {"settings": {SETTING: False}})
        with serve(EDITION, root, home, 3, []) as client.origin:
            settings(client, "edited.restored", edited, original["edited"], False)
            result["edited_restored"] = check(client, home, "edited_restored", edited, "rollback", "coverage_incomplete")
            retained = client.call("previous_success", "GET", f"/specs/{edited['specs']['plain']['id']}")
            assert retained["status"] == "done"
        write_json(root / "observed.json", {**witness, "decisions": result})
    finally:
        write_json(root / "http.json", client.cases)


if __name__ == "__main__":
    original_open = opener.open

    def open_with_mutation_timeout(request, *, timeout):
        return original_open(request, timeout=90 if timeout == 30 else timeout)

    with patch.object(opener, "open", side_effect=open_with_mutation_timeout):
        run()
