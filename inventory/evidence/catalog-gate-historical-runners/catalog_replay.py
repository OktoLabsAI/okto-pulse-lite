"""Paired native configuration catalogs, checklist and resource policies, and local Metrics."""
import json
from pathlib import Path
import re
import sys
import traceback
from urllib.request import Request

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

root = Path(__file__).resolve().parent / sys.argv[1]
phase = int(sys.argv[2])
replay = Replay(root)
replay.origin = json.loads((root / f"ready-{phase}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", replay.origin)
errors = {}
state = {}

def call(name, method, path, status=200, payload=None, template=None):
    return replay.call(name, method, path, status, payload, "/api/v1" + (template or path.split("?")[0]))

def remember(label, value):
    replay.remember(label, value)
    state[label] = value
    return value

def public_files():
    for name, path in (("bootstrap.health", "/health"), ("bootstrap.config", "/config.js")):
        with opener.open(Request(replay.origin + path), timeout=20) as response:
            body = response.read().decode()
            if name == "bootstrap.config":
                assert "API_URL: '/api/v1'" in body
                assert re.search(r"MCP_URL: 'http://(?:127\.0\.0\.1|localhost):\d+'", body)
                assert response.headers.get("Cache-Control") == "no-store, no-cache, must-revalidate, max-age=0"
                config = {key: response.headers.get(key) for key in ("Content-Type", "Cache-Control", "Pragma", "Expires")}
                body = {"script": body, "cache_headers": config}
            else:
                body = json.loads(body)
                assert body["status"] == "healthy"
            replay.cases[name] = {"method": "GET", "route": path, "status": response.status, "body": body}
            assert response.status == 200
    data = call("bootstrap.flags", "GET", "/me/system-flags")
    assert isinstance(data["terms_acceptance"], dict)

def design_systems():
    path = "/design-systems"
    item = {"title": "Paired Palette", "payload": {"content": "Keyboard contrast", "tokens": {"color": {"accent": "#154d61"}}}}
    created = call("fixture.design", "POST", path, payload=item)
    identity = remember("design", created["id"])
    one = path + "/" + identity + "/export"
    one_template = path + "/{design_system_id}/export"
    single = call("design.single.initial", "GET", one, template=one_template)
    assert single["kind"] == "design_systems" and single["items"][0]["payload"]["tokens"] == item["payload"]["tokens"]
    initial = call("design.catalog.initial", "GET", path + "/export")
    assert any(row["id"] == identity for row in initial["items"])
    missing_id = "19f439e3-e8bf-49ff-bf65-f2b7a29ca5da"
    call("design.single.missing", "GET", path + "/" + missing_id + "/export", 404, template=one_template)
    item2 = {**single["items"][0], "title": "Paired Palette Revised"}
    data = {**single, "items": [item2]}
    call("design.import.invalid", "POST", path + "/import", 400, {**data, "items": [item2, {"bogus": True}]})
    dry = call("design.import.dry", "POST", path + "/import?dry_run=true", payload=data)
    assert dry["dry_run"] is True
    assert call("design.single.after_dry", "GET", one, template=one_template)["items"] == single["items"]
    committed = call("design.import.commit", "POST", path + "/import", payload=data)
    assert committed["dry_run"] is False
    final = call("design.single.final", "GET", one, template=one_template)
    new, = final["items"]
    assert new["title"] == item2["title"] and new["version"] == item2["version"] + 1
    assert new["payload"] == item2["payload"]
    catalog = call("design.catalog.final", "GET", path + "/export")
    assert new in catalog["items"]

def default_catalog():
    path = "/default-board-config"
    initial = call("template.export.initial", "GET", path + "/export")
    assert initial["kind"] == "board_config"
    item = {"scope": "global", "settings_payload": {"require_spec_resource_task_coverage": True}, "spec_checklist_mode": "advisory", "is_active": True}
    envelope = {**initial, "items": [item]}
    call("template.import.invalid", "POST", path + "/import", 400, {**envelope, "items": [item, {"spec_checklist_mode": "bogus"}]})
    dry = call("template.import.dry", "POST", path + "/import?dry_run=true", payload=envelope)
    assert dry["dry_run"] is True
    assert call("template.export.after_dry", "GET", path + "/export")["items"] == initial["items"]
    saved = call("template.import.commit", "POST", path + "/import", payload=envelope)
    assert saved["created"] == 1 and not saved["dry_run"]
    final = call("template.export.final", "GET", path + "/export")
    assert len(final["items"]) == len(initial["items"]) + 1
    assert final["items"][-1]["spec_checklist_mode"] == "advisory" and final["items"][-1]["is_active"]
    active = call("fixture.active_template", "GET", path + "/active")["active"]
    remember("template", active["id"])

def guidelines():
    source = call("fixture.guideline", "POST", "/guidelines", 201, {"title": "Paired Fixture Policy", "content": "Document retained keyboard support.", "tags": ["example"]})
    guideline = remember("guideline", source["id"])
    uri = "/guidelines/" + guideline
    route = "/guidelines/{guideline_id}"
    assert call("guideline.detail", "GET", uri, template=route) == source
    call("guideline.missing", "GET", "/guidelines/19f439e3-e8bf-49ff-bf65-f2b7a29ca5da", 404, template=route)
    listing = call("guideline.candidates.initial", "GET", "/guidelines/default-candidates")
    candidate, = (a for a in listing["candidates"] if a["guideline_id"] == guideline)
    assert candidate["eligible"] and not candidate["is_default"]
    pin = candidate["head_revision"]
    remember("guideline_revision", pin["revision_id"])
    state["guideline_revision_digest"] = pin["revision_digest"]
    template = state["template"]
    target = "/default-board-configurations/" + template + "/guidelines"
    target_route = "/default-board-configurations/{template_id}/guidelines"
    updated = {"guideline_default_refs": [{"guideline_id": guideline, "priority": 4, **pin}]}
    call("guideline.defaults.malformed", "POST", target, 422, {"guideline_default_refs": [{"guideline_id": guideline}]}, target_route)
    call("guideline.defaults.write", "POST", target, payload=updated, template=target_route)
    final = call("guideline.candidates.final", "GET", "/guidelines/default-candidates")
    candidate, = (a for a in final["candidates"] if a["guideline_id"] == guideline)
    assert candidate["is_default"] and candidate["default_revision"] == pin and candidate["priority"] == 4

def gates():
    catalog = call("checklist.catalog", "GET", "/checklist-templates")
    assert catalog["total"] == len(catalog["items"]) == 1
    detail_route = "/checklist-templates/{template_version:path}"
    detail = call("checklist.template", "GET", "/checklist-templates/specify/v1", template=detail_route)
    assert detail == catalog["items"][0] and detail["items"]
    call("checklist.template.missing", "GET", "/checklist-templates/specify/no-such-version", 404, template=detail_route)
    board = remember("gate_board", call("fixture.gate_board", "POST", "/boards", 201, {"name": "Paired checklist and resource policy"})["id"])
    board_uri = "/boards/" + board
    board_route = "/boards/{board_id}"
    binding_uri = board_uri + "/checklist-bindings/spec/spec_validation"
    binding_route = board_route + "/checklist-bindings/{target_type}/{phase}"
    current = call("fixture.checklist.binding", "GET", binding_uri, template=binding_route)
    revision = current["expected_revision"]
    item = {"mode": "blocking", "expected_revision": revision, "template_version_id": "/specify/v1"}
    blocking = call("checklist.binding.set", "PUT", binding_uri, payload=item, template=binding_route)
    assert blocking["effective"]["mode"] == "blocking"
    state["blocking_digest"] = blocking["binding_id"]
    call("checklist.binding.stale", "PUT", binding_uri, 409, {**item, "mode": "advisory"}, binding_route)
    spec = remember("gate_spec", call("fixture.gate_spec", "POST", board_uri + "/specs", 201, {"title": "Blocking checklist fixture", "delivery_context": "greenfield"})["id"])
    spec_uri = board_uri + "/specs/" + spec
    spec_route = board_route + "/specs/{spec_id}"
    snapshot = call("fixture.checklist.state", "GET", spec_uri + "/checklist-state", template=spec_route + "/checklist-state")
    state["checklist_state_board_bind"] = snapshot
    history = spec_uri + "/checklist-executions"
    history_route = spec_route + "/checklist-executions"
    call("checklist.history.empty", "GET", history, template=history_route)
    call("checklist.history.invalid", "GET", history + "?limit=zero", 422, template=history_route)
    admission = board_uri + "/settings/resource-gate"
    admission_route = board_route + "/settings/resource-gate"
    coverage = "/resource-gate/specs/" + spec + "/task-coverage?board_id=" + board
    coverage_route = "/resource-gate/specs/{spec_id}/task-coverage"
    for name, enabled in (("on", True), ("off", False)):
        changed = call("resource.configure." + name, "PATCH", admission, payload={"require_spec_resource_task_coverage": enabled}, template=admission_route)
        assert changed["settings"]["require_spec_resource_task_coverage"] is enabled
        observed = call("resource.coverage." + name, "GET", coverage, template=coverage_route)
        assert observed["enabled"] is enabled

def metrics():
    path = "/metrics"
    before = call("metrics.summary.initial", "GET", path + "/local/summary?window_days=7")
    assert before["mode"] == "disabled"
    call("metrics.settings.opt_in_incomplete", "POST", path + "/settings", 409, {"mode": "anonymous_beacon"})
    after = call("metrics.settings.disabled", "POST", path + "/settings", payload={"mode": "disabled"})
    assert after["mode"] == "disabled" and not after["enabled"]
    invalid = call("metrics.events.invalid", "POST", path + "/local/events", 400, {"event_type": "unknown"})
    assert invalid["error"] == "INVALID_EVENT_TYPE"
    valid = call("metrics.events.disabled", "POST", path + "/local/events", payload={"event_type": "guided_help", "payload": {"action": "viewed", "tour_surface": "metrics", "step_kind": "navigation", "status": "success", "duration_ms": 42}})
    assert not valid["written"] and valid["rejected_fields_count"] == 0
    exported = call("metrics.export", "POST", path + "/local/export")
    output = Path(exported["output_path"]).resolve(strict=True)
    assert output.is_relative_to((root / "home").resolve(strict=True))
    assert exported["exported"] and output.read_bytes() == b""
    result = call("metrics.purge", "DELETE", path + "/local")
    assert result["purged_files"] >= 1 and not output.exists()
    assert call("metrics.summary.final", "GET", path + "/local/summary?window_days=7")["mode"] == "disabled"

def restart():
    global state
    state = json.loads((root / "state-1.json").read_bytes())
    replay.ids = json.loads((root / "ids-1.json").read_bytes())
    earlier = json.loads((root / "raw-1.json").read_bytes())
    reads = {
        "design.catalog.final": "/design-systems/export",
        "design.single.final": f"/design-systems/{state.get('design')}/export",
        "template.export.final": "/default-board-config/export",
        "guideline.candidates.final": "/guidelines/default-candidates",
        "guideline.detail": f"/guidelines/{state.get('guideline')}",
        "resource.coverage.off": f"/resource-gate/specs/{state.get('gate_spec')}/task-coverage?board_id={state.get('gate_board')}",
        "metrics.summary.final": "/metrics/local/summary?window_days=7",
    }
    for label, path in reads.items():
        if label in earlier:
            call(label + ".restart", "GET", path, template=earlier[label]["route"].removeprefix("/api/v1"))
    if "checklist.binding.set" in earlier:
        value = call("checklist.binding.restart", "GET", f"/boards/{state['gate_board']}/checklist-bindings/spec/spec_validation", template="/boards/{board_id}/checklist-bindings/{target_type}/{phase}")
        assert value == earlier["checklist.binding.set"]["body"]["effective"]

groups = [public_files, design_systems, default_catalog, guidelines, gates, metrics] if phase == 1 else [restart]
for group in groups:
    try:
        group()
    except Exception:
        errors[group.__name__] = traceback.format_exc()
        print(group.__name__, errors[group.__name__], flush=True)
write_json(root / f"raw-{phase}.json", replay.cases)
write_json(root / f"state-{phase}.json", state)
write_json(root / f"ids-{phase}.json", replay.ids)
write_json(root / f"errors-{phase}.json", errors)
print(root.name, phase, len(replay.cases), "requests", len(errors), "groups with errors", flush=True)
