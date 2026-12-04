"""Replay persisted receipt freshness, trust and resolution policies on native Card start."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import re
import runpy
import sqlite3
import sys
from time import sleep
from urllib.parse import urlencode

LAB = Path(__file__).resolve().parent
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
support = runpy.run_path(str(LAB.parent / "attestor-policy-a52bdffc/replay-composed.py"))
Release, serve, write_json = (support[name] for name in ("Release", "serve", "write_json"))
EDITION, TAGGED, COMMUNITY, CORE = (support[name] for name in ("EDITION", "TAGGED", "COMMUNITY", "CORE"))
sys.path.insert(0, str(REPO / "scripts"))
from verify_lite_board_settings_runtime import call_tool, mcp_session

FRESHNESS = "preflight_freshness_seconds"
TRUST = "minimum_trust"
RESOLUTION = "target_resolution"
BASE = {"mode": "blocking", RESOLUTION: "required_current_receipt", FRESHNESS: 1800,
        TRUST: "single_attestation", "observed_state_policy": "allow_dirty_attestation", "receipt_content": "metadata_only"}
STAGING = {**BASE, "mode": "advisory", RESOLUTION: "advisory"}
EXPIRED = "code_investigation_receipt_expired"
INSUFFICIENT = "code_investigation_trust_insufficient"


class Replay(Release):
    def mcp(self, key, phase, tool, values):
        log = (self.directory / f"serve-{phase}.log").read_bytes()
        origin = re.search(rb"MCP Server initialized successfully - (http://127\.0\.0\.1:\d+/mcp)", log)
        assert origin
        with mcp_session(origin[1].decode(), key) as session:
            return call_tool(session, tool, values)

    def patch(self, name, board, overrides=None):
        path = f"/boards/{board}"
        status = 422 if name == "edited.invalid" else 200
        if overrides:
            self.call(f"{name}.patch", "PATCH", path, status, body={"settings": {"code_traceability": {**BASE, **overrides}}})
        return self.call(f"{name}.read", "GET", path, 200)["settings"]

    def capture(self, name, board, card, version, key, source=None):
        start = {"subject_type": "card", "subject_id": card, "expected_subject_version": version,
                 "idempotency_key": f"card-receipt-{name}", "source_ref": source}
        path = f"/boards/{board}/code-investigations"
        started = self.native_seed(name, "start_code_investigation", start, key, path)
        request = started["request"]
        receipt = {
            "contract_version": 2, "challenge_token": started["challenge_token"],
            "outcome": "evidence_applicable", "capabilities": request["required_capabilities"],
            "declared_revision": name, "source_identity_digest": "a" * 64,
            "workspace_state": {"workspace_state_id": f"fixture-{name}", "declared_dirty": False,
                                "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
                                "manifest_digest": sha256(name.encode()).hexdigest(), "manifest_entry_count": 1},
            "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
            "observed_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": f"capture-receipt-{name}",
        }
        submitted = self.native_seed(name, "submit_code_investigation_receipt", receipt, key, f"{path}/{request['id']}/receipts")
        return submitted["receipt"]

    def prepare(self, label, agent_id, key, database):
        board = self.call(f"{label}.board", "POST", "/boards", 201, body={
            "name": f"Card receipt policy {label}",
            "settings": {"code_traceability": STAGING, "skip_task_requirement_link_gate_global": True},
        })["id"]
        spec = self.call(f"{label}.spec", "POST", f"/boards/{board}/specs", 201, body={
            "title": f"Receipt policy Spec {label}", "delivery_context": "brownfield",
        })
        card = self.call(f"{label}.card", "POST", f"/boards/{board}/cards", 201, body={
            "title": f"Receipt policy Task {label}", "spec_id": spec["id"],
        })["card"]["id"]
        self.call(f"{label}.grant", "POST", f"/agents/{agent_id}/boards/{board}", 201, keep=False)
        state = self.call(f"{label}.before_target", "GET", f"/cards/{card}", 200)
        binding = self.capture(f"{label}-binding", board, card, state["subject_version"], key)
        targets = f"/boards/{board}/cards/{card}/implementation-targets"
        target = self.call(f"{label}.target", "POST", targets, 200, body={
            "source_ref": binding["source_ref"], "selector_kind": "file", "role": "modify",
            "relative_path_hint": "src/module.py", "intent": "Resolve the disposable fixture target.",
            "expected_spec_version": spec["version"],
        })["target"]
        state = self.call(f"{label}.after_target", "GET", f"/cards/{card}", 200)
        receipt = self.capture(f"{label}-resolution", board, card, state["subject_version"], key, target["source_ref"])
        intent = {
            "investigation_receipt_id": receipt["id"], "state": "resolved", "resolved_relative_path": "src/module.py",
            "resolved_language": "python", "confidence": 0.99,
            "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "target-resolution"},
            "agent_observed_at": receipt["observed_at"], "idempotency_key": f"target-resolution-{label}",
        }
        route = f"{targets}/{target['id']}/resolution-receipts"
        if TAGGED:
            refused = self.call(f"{label}.tagged_resolution_rest", "POST", route, 403, key=key, body=intent)
            assert refused["detail"]["code"] == "code_investigation_actor_kind_required"
            resolved = self.mcp(key, 1, "okto_pulse_submit_implementation_target_resolution",
                                {"board_id": board, "card_id": card, "target_id": target["id"], **intent})
            assert resolved["outcome"] == "success", resolved.get("code")
            resolution = resolved["data"]["resolution"]
        else:
            resolution = self.call(f"{label}.resolved", "POST", route, 200, key=key, body=intent)["resolution"]
        with closing(sqlite3.connect(database, timeout=30)) as sql:
            with sql:
                assert sql.execute("UPDATE specs SET status = 'in_progress' WHERE id = ?", (spec["id"],)).rowcount == 1
                owner, = sql.execute("SELECT created_by FROM specs WHERE id = ?", (spec["id"],)).fetchone()
        asyncio.run(seal_spec(database, board, spec["id"], owner))
        return {"board": board, "card": card, "target": target["id"], "receipt": receipt["id"],
                "received_at": receipt["received_at"], "resolution": resolution["id"]}

    def evaluate(self, name, fixture, database, *, expected, advance, phase, key):
        board, card = fixture["board"], fixture["card"]
        before = self.call(f"{name}.before", "GET", f"/cards/{card}", 200)
        assert before["status"] == "not_started" and state(database, fixture)["moves"] == 0
        query = urlencode({"entity_type": "card", "entity_id": card})
        preview = self.call(f"{name}.preview", "GET", f"/boards/{board}/allowed-transitions?{query}", 200)
        edge, = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == "in_progress"]
        reason = edge["blocked_reason"]
        print(EDITION, name, reason or "allowed", flush=True)
        assert (reason is None if expected is None else reason.startswith(expected + ":")), (name, reason)
        observation = {"reason": expected, "move_http": None, "status": before["status"], "history": 0}
        if not TAGGED and expected:
            result = self.mcp(key, phase, "pulse_next", {"board_id": board, "target_type": "task", "target_id": card})
            gate, = [row for row in result["gates"] if row["id"].startswith("card.in_progress.")]
            assert gate["result"] == "fail" and gate["evaluation_reason"] == reason
            assert "transition:in_progress" not in result["next_actions"]
            observation["mcp_preview_matches"] = True
        if advance:
            status = 409 if expected else 200
            moved = self.call(f"{name}.move", "POST", f"/cards/{card}/move", status, body={"status": "in_progress"})
            after = self.call(f"{name}.after", "GET", f"/cards/{card}", 200)
            history = state(database, fixture)["moves"]
            if expected:
                detail = moved["detail"]
                if TAGGED:
                    assert detail == "The target resolution receipt is not current and compatible.", moved
                else:
                    assert detail["code"] == expected, moved
                assert before == after and history == 0
            else:
                assert after["status"] == moved["status"] == "in_progress" and history == 1
            observation.update(move_http=status, status=after["status"], history=history)
        return observation


async def seal_spec(database, board, spec, owner):
    from sqlalchemy.engine import URL
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    writer = import_module(COMMUNITY + ".adapters.sqlalchemy_semantic_guideline_assessment")
    types = import_module(CORE + ".domain.guideline_policy")
    engine = create_async_engine(URL.create("sqlite+aiosqlite", database=str(database)))
    try:
        async with async_sessionmaker(engine)() as session:
            service = writer.CommunitySqlAlchemySemanticGuidelineAssessment(session)
            key = "disposable-receipt-policy:" + spec
            await service.record_semantic_subject_mutation(
                board_id=board, entity_type=types.PolicyEntityType.SPEC, subject_id=spec, actor_id=owner,
                idempotency_key=key, request_digest=sha256(key.encode()).hexdigest(), changed_at=datetime.now(timezone.utc),
            )
            await session.commit()
    finally:
        await engine.dispose()


def state(database, fixture):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        moves, = db.execute("SELECT count(*) FROM activity_logs WHERE card_id = ? AND action = 'card_moved'", (fixture["card"],)).fetchone()
        resolved, = db.execute("SELECT count(*) FROM implementation_target_resolutions WHERE id = ?", (fixture["resolution"],)).fetchone()
        retained, = db.execute("SELECT count(*) FROM code_investigation_receipts WHERE id = ?", (fixture["receipt"],)).fetchone()
        assert resolved == retained == 1
        return {"moves": moves, "resolutions": resolved, "receipts": retained}


def run():
    args = sys.argv
    root = LAB / (EDITION + (args[2] if len(args) > 2 else ""))
    root.mkdir()
    home = root / "home"
    client = Replay(root)
    output = {"packages": support["verify_packages"](), "original_stores_used": False}
    try:
        with serve(EDITION, root, home, 1, []) as client.origin:
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            agent = client.call("fixture.agent", "POST", "/agents", 201, body={"name": "Task receipt policy agent"}, keep=False)
            key = agent["reveal_once_secret"]
            fixtures = {label: client.prepare(label, agent["agent"]["id"], key, database) for label in ("edited", "control")}
            policies = {label: client.patch(f"{label}.initial", fixture["board"], BASE) for label, fixture in fixtures.items()}
            assert all(BASE.items() <= settings["code_traceability"].items() for settings in policies.values())
            output["initial"] = {label: client.evaluate(f"{label}.initial", fixture, database, expected=None,
                                                        advance=False, phase=1, key=key)
                                 for label, fixture in fixtures.items()}
            edited = fixtures["edited"]["board"]
            short = client.patch("edited.short", edited, {FRESHNESS: 60})
            assert short == {**policies["edited"], "code_traceability": {**policies["edited"]["code_traceability"], FRESHNESS: 60}}
        with serve(EDITION, root, home, 2, []) as client.origin:
            received = datetime.fromisoformat(fixtures["edited"]["received_at"].replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - received).total_seconds()
            if age < 61:
                sleep(61 - age)
            output["edited_receipt_age_seconds"] = (datetime.now(timezone.utc) - received).total_seconds()
            assert 60 <= output["edited_receipt_age_seconds"] < 1800
            assert client.patch("edited.restarted", edited) == short
            assert client.patch("control.restarted", fixtures["control"]["board"]) == policies["control"]
            observe = lambda name, label, code: client.evaluate(name, fixtures[label], database, expected=code,
                                                                advance=True, phase=2, key=key)
            output["freshness"] = {"edited": observe("edited.expired", "edited", EXPIRED),
                                   "control": observe("control.current", "control", None)}
            strict = client.patch("edited.trust", edited, {FRESHNESS: 1800, TRUST: "corroborated"})
            assert strict["code_traceability"][FRESHNESS] == 1800 and strict["code_traceability"][TRUST] == "corroborated"
            output["trust"] = observe("edited.corroborated", "edited", INSUFFICIENT)
            assert client.patch("edited.invalid", edited, {FRESHNESS: 59}) == strict
            required = client.patch("edited.required", edited, {RESOLUTION: "required", FRESHNESS: 60, TRUST: "single_attestation"})
            assert required["code_traceability"] == {**policies["edited"]["code_traceability"], RESOLUTION: "required", FRESHNESS: 60}
            output["resolution"] = observe("edited.required_move", "edited", None)
            output["state"] = {label: state(database, fixture) for label, fixture in fixtures.items()}
        write_json(root / "result.json", output)
        print(EDITION, "persisted Card receipt gate qualified", flush=True)
    finally:
        write_json(root / "http.json", client.http)


if __name__ == "__main__":
    run()