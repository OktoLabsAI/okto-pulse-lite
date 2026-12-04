"""Check effective resource obligations and checklist mode after restart."""
import json
from pathlib import Path
import sys

file = Path(__file__).with_name("catalog_replay.py")
scope = {"__name__": "catalog_gate_probe", "__file__": str(file)}
sys.argv = [str(file), sys.argv[1], "2"]
exec(compile(file.read_text(encoding="utf-8").split("groups = [public_files", 1)[0], str(file), "exec"), scope)
root, replay, call = (scope[key] for key in ("root", "replay", "call"))
earlier = json.loads((root/"raw-1.json").read_bytes())
replay.cases = json.loads((root/"raw-2.json").read_bytes())
replay.ids = json.loads((root/"ids-2.json").read_bytes())
state = json.loads((root/"state-2.json").read_bytes())
assert not json.loads((root/"errors-2.json").read_bytes())
board, spec = state["gate_board"], state["gate_spec"]
board_url = "/boards/" + board
board_route = "/boards/{board_id}"
spec_url = board_url + "/specs/" + spec
spec_route = board_route + "/specs/{spec_id}"
binding_url = board_url + "/checklist-bindings/spec/spec_validation"
binding_route = board_route + "/checklist-bindings/{target_type}/{phase}"
live = call("fixture.checklist.live", "GET", binding_url, template=binding_route)
reapplied = call("checklist.binding.reapply_blocking", "PUT", binding_url, payload={"mode": "blocking", "expected_revision": live["expected_revision"], "template_version_id": "/specify/v1"}, template=binding_route)
state["reapplied_blocking_digest"] = reapplied["binding_id"]
blocking = call("fixture.checklist.state.reapplied", "GET", spec_url + "/checklist-state", template=spec_route + "/checklist-state")
assert blocking["binding"] == reapplied["effective"]
assert blocking["gate"] == {"mode": "blocking", "allowed": False, "reason": "checklist_receipt_required", "currentness": None}
revision = blocking["binding"]["expected_revision"]
saved = call("checklist.binding.advisory", "PUT", binding_url, payload={"mode": "advisory", "expected_revision": revision, "template_version_id": "/specify/v1"}, template=binding_route)
assert saved["effective"]["expected_revision"] == revision+1
state["advisory_digest"] = saved["binding_id"]
updated_existing = call("fixture.checklist.existing_edition", "GET", spec_url + "/checklist-state", template=spec_route + "/checklist-state")
assert updated_existing["binding"] == saved["effective"]
assert updated_existing["gate"]["allowed"] and updated_existing["gate"]["mode"] == "advisory"
peer = call("fixture.advisory_spec", "POST", board_url + "/specs", 201, {"title": "Advisory checklist fixture", "delivery_context": "greenfield"}, board_route+"/specs")["id"]
replay.remember("advisory_spec", peer)
state["advisory_spec"] = peer
advisory = call("fixture.checklist.advisory_state", "GET", f"{board_url}/specs/{peer}/checklist-state", template=spec_route + "/checklist-state")
assert advisory["binding"] == saved["effective"]
assert advisory["gate"]["allowed"] and advisory["gate"]["mode"] == "advisory"
spec_read = call("fixture.mockup.read", "GET", f"/specs/{spec}", template="/specs/{spec_id}")
screen, = (item for item in spec_read["screen_mockups"] if item["title"] == "Fixture without task coverage")
mockup_id = screen["id"]
assert screen["html_content"] == "<main>Checklist fixture</main>"
replay.ids[mockup_id] = "mockup"
state["mockup"] = mockup_id
admission = board_url+"/settings/resource-gate"
admission_route = board_route+"/settings/resource-gate"
coverage = "/resource-gate/specs/"+spec+"/task-coverage?board_id="+board
coverage_route = "/resource-gate/specs/{spec_id}/task-coverage"
for mode, enabled in (("off", False), ("on", True)):
    changed = call("resource.mockup.configure."+mode, "PATCH", admission, payload={"require_spec_resource_task_coverage": enabled}, template=admission_route)
    assert changed["settings"]["require_spec_resource_task_coverage"] is enabled
    observed = call("resource.mockup.coverage."+mode, "GET", coverage, template=coverage_route)
    assert observed["enabled"] is enabled and observed["allowed"] is not enabled
    obligation, = observed["required_resources"]
    assert obligation["resource_type"] == "mockup" and obligation["id"] == mockup_id
    if enabled:
        uncovered, = observed["uncovered_resources"]
        assert uncovered["resource_id"] == mockup_id and uncovered["reason"] == "uncovered"
    else:
        assert not observed["uncovered_resources"]
scope["write_json"](root/"raw-2-complete.json", replay.cases)
scope["write_json"](root/"state-2-complete.json", state)
scope["write_json"](root/"ids-2-complete.json", replay.ids)
print(root.name, "verified blocking and advisory decisions and an uncovered mockup")
