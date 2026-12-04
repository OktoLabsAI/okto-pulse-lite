"""Exercise saved attestor membership policy against installed native request/receipt replays."""

import asyncio
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import Request
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path(sys.argv[3]).resolve()
sys.path.insert(0, str(REPO / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import opener, serve, write_json

EDITION = sys.argv[1]
TAGGED = EDITION == "baseline"
CORE = "okto_pulse.core" if TAGGED else "core"
COMMUNITY = "okto_pulse.community" if TAGGED else "pulse_lite"
GRANULAR = "granular_permission"
ALLOWLIST = "granular_permission_and_board_allowlist"
FIELD = "accepted_attestor_policy"


def load(name):
    return json.loads((REPO / "inventory" / name).read_bytes())


def verify_packages():
    tagged = load("r5-spec-missing-link-policy-restart.json")["tagged_wheels"]
    current = load("r5-current-generated-frontend-review.json")["wheel"]
    site = Path(sys.prefix) / "Lib" / "site-packages"
    actual = []
    for proof in tagged.values() if TAGGED else [current]:
        sys.path.insert(0, str(REPO / "scripts"))
        from verify_lite_standard_followups import verify_file
        path = verify_file(REPO, proof)
        assert sha256(path.read_bytes()).hexdigest() == proof["sha256"]
        with ZipFile(path) as wheel:
            files = [name for name in wheel.namelist()
                     if name.startswith(("core/", "pulse_lite/", "okto_pulse/")) and not name.endswith("/")]
            assert files and all((site / name).read_bytes() == wheel.read(name) for name in files)
        actual.append({"proof": proof, "package_members": len(files)})
    return actual


def canonical(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def saved(database, board_ids, agent_id):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        observed = {}
        for label, board in board_ids.items():
            requests = db.execute("SELECT * FROM code_investigation_requests WHERE board_id = ? ORDER BY id", (board,)).fetchall()
            receipts = db.execute("SELECT * FROM code_investigation_receipts WHERE board_id = ? ORDER BY id", (board,)).fetchall()
            memberships, = db.execute("SELECT count(*) FROM agent_boards WHERE board_id = ? AND agent_id = ?", (board, agent_id)).fetchone()
            observed[label] = {"requests": len(requests), "receipts": len(receipts), "membership_count": memberships,
                               "request_rows_sha256": canonical(requests), "receipt_rows_sha256": canonical(receipts)}
        return observed


class Release:
    def __init__(self, directory):
        self.directory = directory
        self.http = {}

    def call(self, name, method, path, expected, *, body=None, key=None, keep=True):
        url = self.origin + "/api/v1" + path
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        request = Request(url, None if body is None else json.dumps(body).encode(), headers, method=method)
        try:
            response = opener.open(request, timeout=40)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            record = {"method": method, "status": response.status, "body": json.loads(raw) if raw else None}
        assert record["status"] == expected, (name, record["status"], (record["body"] or {}).get("detail"))
        if keep:
            assert name not in self.http
            self.http[name] = record
        return record["body"]

    def native_seed(self, group, operation, intent, key, path):
        if TAGGED:
            sys.path.insert(0, str(REPO / "scripts"))
            from verify_lite_board_settings_runtime import call_tool, mcp_session

            denied = self.call(f"{group}.{operation}.tagged_rest", "POST", path, 403, body=intent, key=key)
            assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
            log = (self.directory / "serve-1.log").read_bytes()
            base, = re.findall(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)
            board_id = path.split("/")[2]
            extra = {"request_id": path.split("/")[4]} if operation == "submit_code_investigation_receipt" else {}
            with mcp_session(base.decode(), key) as session:
                response = call_tool(session, "okto_pulse_" + operation, {"board_id": board_id, **extra, **intent})
            assert response["outcome"] == "success", response.get("code")
            return response["data"]
        return self.call(f"{group}.{operation}.lite_rest", "POST", path, 201, body=intent, key=key, keep=False)

    def board_policy(self, label, board, mode=None):
        route = f"/boards/{board}"
        if mode:
            self.call(f"{label}.patch", "PATCH", route, 200, body={"settings": {"code_traceability": {FIELD: mode}}})
        return self.call(f"{label}.read", "GET", route, 200)["settings"]

    def prepare(self, group, agent_id, secret):
        board = self.call(group + ".board", "POST", "/boards", 201, body={"name": f"Attestor policy {group}"})["id"]
        self.call(group + ".grant", "POST", f"/agents/{agent_id}/boards/{board}", 201)
        spec = self.call(group + ".spec", "POST", f"/boards/{board}/specs", 201,
                         body={"title": f"Native attestor {group}", "delivery_context": "greenfield"})
        start = {"subject_type": "spec", "subject_id": spec["id"], "expected_subject_version": spec["version"],
                 "idempotency_key": f"attestor-request-{group}"}
        path = f"/boards/{board}/code-investigations"
        started = self.native_seed(group, "start_code_investigation", start, secret, path)
        request_id = started["request"]["id"]
        receipt = {
            "contract_version": 2,
            "challenge_token": started["challenge_token"],
            "outcome": "evidence_applicable",
            "capabilities": started["request"]["required_capabilities"],
            "declared_revision": group,
            "source_identity_digest": "a" * 64,
            "workspace_state": {"workspace_state_id": f"fixture-{group}", "declared_dirty": False,
                                "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
                                "manifest_digest": sha256(group.encode()).hexdigest(), "manifest_entry_count": 1},
            "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "idempotency_key": f"attestor-receipt-{group}",
        }
        received = self.native_seed(group, "submit_code_investigation_receipt", receipt, secret, f"{path}/{request_id}/receipts")
        return {"board": board, "start": start, "request_id": request_id,
                "receipt": receipt, "receipt_id": received["receipt"]["id"]}


async def evaluate(database, home, agent, fixtures, denied_groups):
    from sqlalchemy.engine import URL

    for key in ("DATABASE_URL", "PYTHONPATH", "DATA_DIR", "OKTO_PULSE_DATA_HOME", "KG_BASE_DIR"):
        os.environ.pop(key, None)
    os.environ.update(DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home))
    config = import_module(COMMUNITY + ".config").CommunitySettings(_env_file=None)
    assert Path(config.data_dir).resolve() == home.resolve()
    import_module(CORE + ".infra.config").configure_settings(config)
    secrets = import_module(COMMUNITY + ".local_secrets")
    assert (home / secrets.GUIDELINE_POLICY_CURSOR_SECRET_RELATIVE_PATH).is_file()
    secrets.provision_guideline_policy_cursor_signing_key(config)
    applications = import_module(COMMUNITY + ".adapters.relational_application")
    port = import_module(CORE + ".ports.relational_application")
    port.register_relational_application_adapter(applications.CommunityRelationalApplicationAdapter())
    adapter = import_module(COMMUNITY + ".adapters.sqlalchemy_database")
    runtime = adapter.configure_community_database(URL.create("sqlite+aiosqlite", database=str(database)).render_as_string(hide_password=False))
    factory = import_module(COMMUNITY + ".adapters.sqlalchemy_unit_of_work").CommunityUnitOfWorkFactory(runtime.session_factory)
    service = import_module(COMMUNITY + ".api.code_traceability")._investigation_service()
    actor_type = import_module(CORE + ".application.use_cases.base").ActorContext
    realm = import_module(CORE + ".domain.realm").RealmScope.local()
    permissions = import_module(CORE + ".ports.permission_policy").registered_permission_flags()
    actions = import_module(CORE + ".application.use_cases.code_traceability")
    models = import_module(CORE + ".models.code_traceability")
    error_type = import_module(CORE + ".domain.code_traceability").CodeTraceabilityContractError
    result = {}
    try:
        for group, fixture in fixtures.items():
            board = fixture["board"]
            actor = actor_type(agent, "mcp", actor_kind="agent", board_id=board, realm_scope=realm, permissions=permissions)
            commands = (
                ("request", actions.StartCodeInvestigationUseCase(service),
                 models.StartCodeInvestigationInput(board_id=board, **fixture["start"])),
                ("receipt", actions.SubmitCodeInvestigationReceiptUseCase(service),
                 models.CodeInvestigationReceiptSubmission(board_id=board, request_id=fixture["request_id"], **fixture["receipt"])),
            )
            results = {}
            for name, action, command in commands:
                try:
                    async with factory(actor=actor) as uow:
                        value = await action.execute(command, actor=actor, uow=uow)
                except error_type as error:
                    assert group in denied_groups, (name, error.code, getattr(error, "details", None))
                    assert error.code == "code_investigation_attestor_mismatch", error.code
                    assert error.details == {"reason": "actor_not_in_board_allowlist"}
                    results[name] = {"code": error.code, "reason": error.details["reason"]}
                else:
                    assert group not in denied_groups
                    if name == "request":
                        assert value.request.id == fixture["request_id"] and value.consumed_receipt_id == fixture["receipt_id"]
                        assert value.challenge_token is None
                    else:
                        assert value.receipt.id == fixture["receipt_id"]
                    results[name] = {"original_id": True}
            result[group] = results
    finally:
        await runtime.engine.dispose()
    return result


def run():
    directory = LAB / (EDITION + "-composed")
    directory.mkdir()
    home = directory / "home"
    client = Release(directory)
    observations = {"packages": verify_packages(), "original_stores_used": False}
    try:
        with serve(EDITION, directory, home, 1, []) as client.origin:
            agent = client.call("native.agent", "POST", "/agents", 201, body={"name": "Attestor policy fixture"}, keep=False)
            agent_id, secret = agent["agent"]["id"], agent["reveal_once_secret"]
            fixtures = {group: client.prepare(group, agent_id, secret) for group in ("edited", "control")}
            ids = {group: fixture["board"] for group, fixture in fixtures.items()}
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            initial = {group: client.board_policy(group + ".initial", board) for group, board in ids.items()}
            assert all(settings["code_traceability"][FIELD] == GRANULAR for settings in initial.values())
            seeded = saved(database, ids, agent_id)
            assert all(value["requests"] == value["receipts"] == value["membership_count"] == 1 for value in seeded.values())
            strict = client.board_policy("edited.strict", ids["edited"], ALLOWLIST)
            assert strict == {**initial["edited"], "code_traceability": {**initial["edited"]["code_traceability"], FIELD: ALLOWLIST}}
            for group, board in ids.items():
                client.call(group + ".remove_membership", "DELETE", f"/agents/{agent_id}/boards/{board}", 204)
            before_restart = saved(database, ids, agent_id)
            assert before_restart == {group: {**value, "membership_count": 0} for group, value in seeded.items()}
        with serve(EDITION, directory, home, 2, []) as client.origin:
            assert client.board_policy("edited.restarted", ids["edited"]) == strict
            assert client.board_policy("control.restarted", ids["control"]) == initial["control"]
            after_restart = saved(database, ids, agent_id)
            assert after_restart == before_restart
            observations["after_restart"] = asyncio.run(evaluate(database, home, agent_id, fixtures, {"edited"}))
            for group, fixture in fixtures.items():
                selected = fixture["board"]
                expected = 403 if TAGGED else 404
                result = client.call(f"{group}.rest_after_removal", "POST", f"/boards/{selected}/code-investigations",
                                     expected, body=fixture["start"], key=secret)
                code = "code_investigation_actor_kind_required" if TAGGED else "not_found"
                assert result["detail"]["code"] == code
            assert client.board_policy("edited.restored", ids["edited"], GRANULAR) == initial["edited"]
            observations["after_restoring"] = asyncio.run(evaluate(database, home, agent_id, {"edited": fixtures["edited"]}, set()))
            final = saved(database, ids, agent_id)
            assert final == after_restart
        observations["rows"] = {"seeded": seeded, "before_restart": before_restart, "after_restart": after_restart, "final": final}
        observations["settings"] = {"initial": GRANULAR, "edited_after_restart": ALLOWLIST,
                                    "control_after_restart": GRANULAR, "edited_after_restoring": GRANULAR}
        write_json(directory / "result.json", observations)
        print(EDITION, "six native policy replays and stable request/receipt rows", flush=True)
    finally:
        write_json(directory / "http.json", client.http)


if __name__ == "__main__":
    run()
