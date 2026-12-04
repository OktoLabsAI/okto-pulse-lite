"""Replay Requirement Lint through the installed REST API on an isolated store."""

from argparse import ArgumentParser
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request

from replay_lite_gate_reviews import isolated_environment
from replay_lite_stage_creation import OPENER, ROOT, read, stop, verify_wheels, write
from smoke_lite_wheel import port, wait_for_api


GET_PATHS = ("/requirement-lint/preflight", "/quality-assessments/preflight?assessment_kind=requirement_lint")
POST_PATHS = ("/requirement-lint", "/quality-assessments")


@contextmanager
def installed_server(edition, output, phase):
    home = output / "home"
    home.mkdir(exist_ok=True)
    env = isolated_environment(home)
    for key in ("DATABASE_URL", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT",
                "MCP_TRACE_DIR", "MCP_TRACE_ENABLED", "OKTO_PULSE_TERMS_ACCEPTED"):
        env.pop(key, None)
    env.update(HOST="127.0.0.1", MCP_HOST="127.0.0.1", PUBLIC_HOST="127.0.0.1",
               OKTO_PULSE_SKIP_DEMO_SEED="1", OKTO_PULSE_NO_BANNER="1")
    tagged = edition == "tagged"
    module = "okto_pulse.community.cli" if tagged else "pulse_lite.cli"
    command = [sys.executable, "-I", "-B", "-u", "-c", f"from {module} import main; main()"]
    if tagged and phase == 1:
        with (output / "init.log").open("wb") as log:
            subprocess.run([*command, "init"], cwd=output, env=env, check=True, timeout=240,
                           stdout=log, stderr=subprocess.STDOUT)
    api_port, mcp_port = port(), port()
    while api_port == mcp_port:
        mcp_port = port()
    origin = f"http://127.0.0.1:{api_port}"
    args = [*command, "serve", "--api-port", str(api_port), "--mcp-port", str(mcp_port), "--accept-terms"]
    if not tagged:
        args.extend(("--home", str(home)))
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    log_path = output / f"serve-{phase}.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(args, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT, **group)
        try:
            wait_for_api(process, OPENER, origin, log_path, startup_timeout=240)
            yield origin
        finally:
            stop(process)
    if process.returncode != 0:
        raise RuntimeError(f"The server stopped with {process.returncode}: {log_path}")


class RestCapture:
    def __init__(self, output):
        self.path = output / "http.json"
        self.calls = {}
        self.origin = ""

    def __call__(self, label, method, path, payload=None, *, expect=200):
        if label in self.calls:
            raise ValueError(f"Duplicate HTTP observation: {label}")
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(self.origin + "/api/v1" + path, data, method=method,
                          headers={"Content-Type": "application/json"})
        try:
            response = OPENER.open(request, timeout=100)
        except HTTPError as error:
            response = error
        with response:
            status = response.code
            body = json.load(response)
        self.calls[label] = {"method": method, "route": path, "status": status, "body": body}
        write(self.path, self.calls)
        if status != expect:
            raise ValueError(f"{label}: {method} {path} returned {status}, expected {expect}: {body}")
        return body


def create_spec(api, label, board_id):
    return api(label, "POST", f"/boards/{board_id}/specs", {
        "title": f"Requirement Lint {label}",
        "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
        "acceptance_criteria": [{"id": "ac_note", "text": "The note can be retrieved."}],
    }, expect=201)


def move(api, label, path, state):
    result = api(label, "POST", path + "/move", {"status": state})
    if result["status"] != state:
        raise ValueError(f"{label}: returned {result['status']} instead of {state}")
    return result


def lint_payload(preflight, key, assessment=None):
    fence = preflight["submission_fence"]
    return {
        "assessment_kind": "requirement_lint", "idempotency_key": key,
        "expected_subject_version": fence["expected_subject_version"],
        "expected_subject_edition": preflight["subject_edition"],
        "expected_head_revision": fence["expected_head_revision"], "ruleset_digest": preflight["ruleset_digest"],
        "assessment": assessment or {"score": 0, "summary": "Disposable admission fixture", "findings": []},
    }


def route_pair(api, label, path, suffixes, expected, payload=None):
    method = "GET" if suffixes == GET_PATHS else "POST"
    first, second = (
        api(f"{label}.{part}", method, path + suffix, payload, expect=expected)
        for part, suffix in zip(("canonical", "alias"), suffixes, strict=True)
    )
    if expected == 409:
        for response in (first, second):
            assert response["detail"]["details"]["reason_code"] == "requirement_lint_subject_not_approved"
    elif expected == 200:
        assert first == second
    else:
        assert first["idempotent_replay"] is False and second == {**first, "idempotent_replay": True}
    return first


def admission(edition, api):
    board = api("board", "POST", "/boards", {"name": "Requirement Lint admission fixture"}, expect=201)
    spec = create_spec(api, "spec", board["id"])
    assert spec["status"] == "draft"
    path = f"/specs/{spec['id']}"
    route_pair(api, "draft_preflight", path, GET_PATHS, 409)
    draft_submission = lint_payload({
        "submission_fence": {"expected_subject_version": spec["version"], "expected_head_revision": 0},
        "subject_edition": spec["edition"], "ruleset_digest": "0" * 64,
    }, "lint-draft")
    route_pair(api, "draft_submit", path, POST_PATHS, 409, draft_submission)
    review = move(api, "review", path, "review")
    if edition == "tagged":
        route_pair(api, "review_preflight", path, GET_PATHS, 409)
        review_submission = {**draft_submission, "expected_subject_version": review["version"],
                             "idempotency_key": "lint-review"}
        route_pair(api, "review_submit", path, POST_PATHS, 409, review_submission)
        move(api, "approve", path, "approved")
    preflight = route_pair(api, "eligible_preflight", path, GET_PATHS, 200)
    first = route_pair(api, "eligible_submit", path, POST_PATHS, 201, lint_payload(preflight, "lint-eligible"))
    receipt = api("receipt", "GET", f"/quality-assessment-receipts/{first['result_id']}")
    assert receipt["currentness"] == "current" and receipt["receipt"]["id"] == first["result_id"]
    if edition == "lite":
        move(api, "approve", path, "approved")
        route_pair(api, "approved_preflight", path, GET_PATHS, 200)
    move(api, "reopen_draft", path, "draft")


def restart(edition, output, api):
    tagged = edition == "tagged"
    expected = read("r5-requirement-lint-edition-restart.json")
    outcomes = {}

    def observe(label, path):
        before = api(f"{label}.before", "GET", path)
        cycle = api(f"{label}.cycle", "GET", path + "/validation-cycle?include_planning=true")
        assert api(f"{label}.after", "GET", path) == before
        component, = [row for row in cycle["planning_readiness"]["components"] if row["key"] == "requirement_lint"]
        decision = [component[key] for key in ("state", "mode", "native_result", "reason_codes")]
        expected_case = expected["outcomes"][label]
        wanted = expected_case["decision"]
        if wanted[1] == "off":
            wanted = [*wanted[:3], expected["off_reason_codes"][edition]]
        assert decision == wanted and before["edition"] == expected_case["edition"], (label, before["edition"], decision)
        assert bool(component["result_ids"]) is expected_case["receipt_selected"], (label, component["result_ids"])
        outcomes[label] = {"decision": decision, "edition": before["edition"],
                           "receipt_selected": bool(component["result_ids"])}
        return component["result_ids"]

    def policy(label, path, enabled):
        return api(label, "PATCH", path, {"settings": {"require_spec_validation": enabled}})["settings"]

    def assess(label, path):
        preflight = api(f"{label}.preflight", "GET", path + GET_PATHS[0])
        payload = lint_payload(preflight, f"lint-{label}", {
            "score": 1, "summary": "One advisory note on the fixture requirement.",
            "findings": [{
                "finding_key": "note-display", "category_code": "functional_scope_behavior",
                "severity": "high", "confidence": 0.95, "deterministic": False,
                "title": "Clarify note visibility", "detail": "Describe the display after saving the note.",
                "anchor": {"anchor_type": "whole_artifact"},
            }],
        })
        submitted = api(f"{label}.submit", "POST", path + POST_PATHS[0], payload, expect=201)
        assert not submitted["idempotent_replay"]
        return submitted["result_id"], payload

    with installed_server(edition, output, 1) as origin:
        api.origin = origin
        edited_id = api("board.edited", "POST", "/boards", {"name": "Requirement Lint edited"}, expect=201)["id"]
        control_id = api("board.control", "POST", "/boards", {"name": "Requirement Lint control"}, expect=201)["id"]
        edited, control = f"/boards/{edited_id}", f"/boards/{control_id}"
        original = policy("edited.initial", edited, True)
        control_settings = policy("control.initial", control, False)
        assert original["require_spec_validation"] is True
        assert control_settings["require_spec_validation"] is False
        path = f"/specs/{create_spec(api, 'spec.edited', edited_id)['id']}"
        peer = f"/specs/{create_spec(api, 'spec.control', control_id)['id']}"
        move(api, "first.review", path, "review")
        move(api, "control.review", peer, "review")
        assert observe("missing", path) == []
        assert observe("disabled", peer) == []
        if tagged:
            refused = api("review_lint_admission", "GET", path + GET_PATHS[0], expect=409)
            assert refused["detail"]["details"]["reason_code"] == "requirement_lint_subject_not_approved"
            move(api, "first.approve", path, "approved")
        first, old_payload = assess("first", path)
        assert observe("findings_accepted", path) == [first]

    with installed_server(edition, output, 2) as origin:
        api.origin = origin
        assert observe("current_after_restart", path) == [first]
        assert move(api, "next.draft", path, "draft")["edition"] == 2
        move(api, "next.review", path, "review")
        assert observe("old_edition_missing", path) == []
        history = api("prior_receipt", "GET", f"/quality-assessment-receipts/{first}")
        assert history["currentness"] == "previous" and history["stale_reasons"] == ["subject_edition_changed"]
        if tagged:
            move(api, "next.approve", path, "approved")
        stale = api("old_fence", "POST", path + POST_PATHS[0], {
            **old_payload, "idempotency_key": "lint-stale-fence",
        }, expect=409)
        assert stale["detail"]["details"]["reason_code"] == "requirement_lint_submission_fence_conflict"
        assert policy("override", edited, False) == {**original, "require_spec_validation": False}
        assert observe("override_off", path) == []

    with installed_server(edition, output, 3) as origin:
        api.origin = origin
        assert api("edited.reloaded", "GET", edited)["settings"] == {**original, "require_spec_validation": False}
        assert api("control.reloaded", "GET", control)["settings"] == control_settings
        assert observe("off_after_restart", path) == []
        assert policy("restore", edited, True) == original
        assert observe("restored_requires_current", path) == []
        second, _ = assess("second", path)
        assert second != first and observe("new_edition_accepted", path) == [second]
        assert observe("control_still_off", peer) == []
    return outcomes


def capture_packages(edition):
    report = read("r5-requirement-lint-rest-admission.json")
    tagged = edition == "tagged"
    expected = report["tagged_wheels"] if tagged else {"lite": report["lite_wheel"]}
    actual = verify_wheels("baseline" if tagged else "lite")
    for name, proof in expected.items():
        assert actual[name]["sha256"] == proof["sha256"]
    return [{"proof": proof, "package_members": actual[name]["members"]} for name, proof in expected.items()]


def store_integrity(output):
    home = output / "home"
    path, = home.rglob("pulse.db")
    if not path.resolve().is_relative_to(home):
        raise ValueError("The fixture DB resolved outside the disposable home")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as database:
        result, = database.execute("PRAGMA integrity_check").fetchone()
    assert result == "ok"
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--scenario", choices=("admission", "restart"), default="admission")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Run this installed replay in a disposable directory outside the checkout")
    output.mkdir(parents=True)
    packages = capture_packages(args.edition)
    api = RestCapture(output)
    observations = {}
    if args.scenario == "restart":
        observations["outcomes"] = restart(args.edition, output, api)
    else:
        with installed_server(args.edition, output, 1) as origin:
            api.origin = origin
            admission(args.edition, api)
    write(output / "observed.json", {"edition": args.edition, "original_stores_used": False,
                                     "packages": packages, "sqlite_integrity": store_integrity(output), **observations})
    print(f"{args.edition}: {len(api.calls)} Requirement Lint HTTP observations", flush=True)


if __name__ == "__main__":
    main()
