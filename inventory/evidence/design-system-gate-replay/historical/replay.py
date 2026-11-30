"""Compare installed Design System gate behavior across a restart."""
import json
from pathlib import Path
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import serve, write_json

edition = sys.argv[1]
assert edition in ("baseline", "lite")
directory = Path(__file__).resolve().parent / sys.argv[2] / edition
reuse = sys.argv[3:] == ["resume"]
if not reuse:
    directory.mkdir(parents=True)
home = directory / "home"
opener = build_opener(ProxyHandler({}))
seen = {}


def request(method, path, expected, payload=None):
    uri = origin + "/api/v1" + path
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(uri, data=body, headers={"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(req, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        data = json.loads(response.read())
        assert response.status == expected, (method, path, response.status, data)
    return data


def create_fixture(label):
    board = request("POST", "/boards", 201, {"name": label})["id"]
    board_uri = f"/boards/{board}"
    request("POST", board_uri + "/runtime/activate", 200)
    spec = request("POST", board_uri + "/specs", 201, {
        "title": label, "delivery_context": "greenfield",
    })["id"]
    return {"board": board, "board_uri": board_uri, "spec": spec,
            "spec_uri": f"/specs/{spec}", "mockup_uri": f"/spec/{spec}/screen-mockups"}


def mode(fixture, value):
    body = request("PATCH", fixture["board_uri"], 200, {"settings": {"design_system_gate_mode": value}})
    assert body["settings"]["design_system_gate_mode"] == value


def effective(fixture, version, catalog_version):
    response = request("GET", fixture["board_uri"] + "/design-system", 200)
    assert response["configured"] and response["resolvable"] and response["mandate"]
    ds = response["effective"]
    assert ds["design_system_id"] == design_system
    observed = {key: ds[key] for key in ("source", "version", "pinned_version", "catalog_version", "version_is_current")}
    assert observed == {"source": "board_link", "version": version, "pinned_version": version,
                        "catalog_version": catalog_version, "version_is_current": version == catalog_version}
    return observed


def snapshot(fixture):
    spec = request("GET", fixture["spec_uri"], 200)
    return spec["version"], spec["screen_mockups"] or []


def try_mockup(fixture, label, *, operation="POST", screen=None, policy, outcome, reason=None,
               reference=None, proof=None, expected_version=None):
    path = fixture["mockup_uri"]
    if screen is not None:
        path += "/" + screen
    before = snapshot(fixture)
    payload = {"title": label, "html_content": "<main>Design policy fixture</main>"}
    if reference is not None:
        payload.update(design_system_ref=reference[0], design_system_version=reference[1])
    if proof is not None:
        payload["design_system_evidence"] = proof
    status = 422 if outcome == "blocked" else (201 if operation == "POST" else 200)
    response = request(operation, path, status, payload)
    after = snapshot(fixture)
    if outcome == "blocked":
        detail = response.get("detail", response)
        assert detail["code"] == reason, detail
        assert detail["details"]["expected_design_system_version"] == expected_version, detail
        assert detail["details"]["expected_design_system_id"] == design_system, detail
        assert after == before
        gate = {"mode": policy, "outcome": outcome, "reason": reason,
                "expected_design_system_version": expected_version}
    else:
        gate = response["design_system_gate"]
        assert gate["mode"] == policy and gate["outcome"] == outcome, gate
        assert gate.get("reason") == reason, gate
        assert gate.get("expected_design_system_version") == expected_version, gate
        if expected_version is not None:
            assert gate["expected_design_system_id"] == design_system
        stored, = [row for row in after[1] if row["title"] == label]
        assert after[0] == before[0] + 1, (before[0], after[0])
        if reference is not None:
            assert stored["design_system_ref"]["design_system_id"] == reference[0]
            assert stored["design_system_ref"]["version"] == reference[1]
            assert stored["design_system_evidence"] == proof
        gate = {key: value for key, value in gate.items() if key != "expected_design_system_id"}
    seen[label] = {"method": operation, "status": status, "gate": gate,
                   "version_delta": after[0] - before[0], "mockups_delta": len(after[1]) - len(before[1])}
    print(edition, label, status, outcome, flush=True)
    return stored["id"] if outcome != "blocked" else None


def audit(fixture):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=15) as db:
        return db.execute(
            "SELECT entity_type,entity_id,mockup_id,mode,outcome,reason,"
            "expected_design_system_id,expected_design_system_version,coalesce(provided_ref,'null') "
            "FROM design_system_gate_audit WHERE board_id = ?", (fixture["board"],),
        ).fetchall()


try:
    if not reuse:
        with serve(edition, directory, home, 1, []) as origin:
            catalog = request("POST", "/design-systems", 200, {
                "title": "Current wheel gate validation", "scope": "global",
                "payload": {"tokens": {"text": "#123456"}},
            })
            design_system = catalog["id"]
            assert catalog["version"] == 1
            edited = create_fixture("Design policy edited Board")
            control = create_fixture("Design policy control Board")
            for fixture in (edited, control):
                request("POST", fixture["board_uri"] + "/design-system", 200, {"design_system_id": design_system})
                assert request("GET", fixture["board_uri"], 200)["settings"]["design_system_gate_mode"] == "off"
            try_mockup(edited, "off accepts an unbound mockup", policy="off", outcome="not_applicable")
            mode(edited, "advisory")
            warning = try_mockup(edited, "advisory stores an unbound mockup", policy="advisory",
                                 outcome="warning", reason="design_system_required", expected_version=1)
            mode(edited, "blocking")
            request("PATCH", edited["board_uri"], 422, {"settings": {"design_system_gate_mode": "invalid"}})
            revised = request("PATCH", f"/design-systems/{design_system}", 200,
                              {"payload": {"tokens": {"text": "#345678"}}})
            assert revised["version"] == 2
            seen["pinned before restart"] = effective(edited, 1, 2)
            accepted = try_mockup(edited, "blocking accepts pinned revision", policy="blocking", outcome="pass",
                                  reference=(design_system, 1), proof={"tokens": ["text"]}, expected_version=1)
            expected = [("spec", edited["spec"], warning, "advisory", "warning", "design_system_required",
                         design_system, 1, "null")]
            assert audit(edited) == expected, audit(edited)
            assert not audit(control)
            write_json(directory / "before.json", seen)
            before_restart = {fixture["board"]: snapshot(fixture) for fixture in (edited, control)}
    seen.clear()
    with serve(edition, directory, home, 3 if reuse else 2, []) as origin:
        if reuse:
            assert (directory / "before.json").is_file() and not (directory / "restart.json").exists()
            boards = request("GET", "/boards", 200)
            fixtures = {}
            for label in ("edited", "control"):
                board, = [row["id"] for row in boards if row["name"] == f"Design policy {label} Board"]
                board_uri = f"/boards/{board}"
                listing = request("GET", board_uri + "/specs", 200)
                specs = listing["items"] if isinstance(listing, dict) else listing
                spec, = [row["id"] for row in specs if row["title"] == f"Design policy {label} Board"]
                fixtures[label] = {"board": board, "board_uri": board_uri, "spec": spec,
                                   "spec_uri": f"/specs/{spec}", "mockup_uri": f"/spec/{spec}/screen-mockups"}
            edited, control = fixtures["edited"], fixtures["control"]
            before_restart = {fixture["board"]: snapshot(fixture) for fixture in (edited, control)}
            version, mocks = before_restart[edited["board"]]
            assert version == 4 and before_restart[control["board"]] == (1, [])
            off, warned, passed = mocks
            assert [row["title"] for row in mocks] == ["off accepts an unbound mockup",
                "advisory stores an unbound mockup", "blocking accepts pinned revision"]
            assert off["design_system_ref"] is None and warned["design_system_ref"] is None
            accepted = passed["id"]
            assert passed["design_system_evidence"] == {"tokens": ["text"]}
            design_system = passed["design_system_ref"]["design_system_id"]
            expected = [("spec", edited["spec"], warned["id"], "advisory", "warning", "design_system_required",
                         design_system, 1, "null")]
        for fixture, policy in ((edited, "blocking"), (control, "off")):
            assert request("GET", fixture["board_uri"], 200)["settings"]["design_system_gate_mode"] == policy
            assert snapshot(fixture) == before_restart[fixture["board"]]
        seen["pinned after restart"] = effective(edited, 1, 2)
        try_mockup(edited, "blocking rejects absent binding", policy="blocking", outcome="blocked",
                   reason="design_system_required", expected_version=1)
        try_mockup(edited, "blocking rejects latest unpinned revision", policy="blocking", outcome="blocked",
                   reason="design_system_version_mismatch", reference=(design_system, 2),
                   proof={"tokens": ["text"]}, expected_version=1)
        try_mockup(edited, "blocking rejects another identity", policy="blocking", outcome="blocked",
                   reason="design_system_not_found", reference=("00000000-0000-4000-a000-000000000007", 1),
                   proof={"tokens": ["text"]}, expected_version=1)
        try_mockup(edited, "blocking rejects an edit without evidence", operation="PATCH", screen=accepted,
                   policy="blocking", outcome="blocked", reason="design_system_evidence_missing",
                   reference=(design_system, 1), proof={}, expected_version=1)
        try_mockup(edited, "blocking accepts an evidence-backed edit", operation="PATCH", screen=accepted,
                   policy="blocking", outcome="pass", reference=(design_system, 1),
                   proof={"tokens": ["text"], "updated": True}, expected_version=1)
        try_mockup(control, "control still accepts an unbound mockup", policy="off", outcome="not_applicable")
        assert audit(edited) == expected and not audit(control)
        seen["audit after restart"] = [{"entity_type": row[0], "mode": row[3], "outcome": row[4],
                                       "reason": row[5], "expected_version": row[7]} for row in audit(edited)]
        write_json(directory / "restart.json", seen)
finally:
    write_json(directory / "last-observations.json", seen)
