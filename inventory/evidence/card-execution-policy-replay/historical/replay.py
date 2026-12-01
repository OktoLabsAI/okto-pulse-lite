"""Compare saved code-execution gates on installed Card closeout after restart."""
from contextlib import closing
import json
from pathlib import Path
import runpy
import sqlite3
import sys
from urllib.parse import urlencode

LAB = Path(__file__).resolve().parent
start = runpy.run_path("D:/tmp/r5qa-5ff971bc/card-receipt-policy-ce5e54a1/replay.py")
Replay, serve, write_json, support = (start[name] for name in ("Replay", "serve", "write_json", "support"))
EDITION, TAGGED, BASE, TRUST = (start[name] for name in ("EDITION", "TAGGED", "BASE", "TRUST"))
MISSING = "target_execution_disposition_required"
INSUFFICIENT = "code_investigation_trust_insufficient"
DETAIL = "Every active target needs a current agent execution receipt."
COMPLETION = {
    "status": "done", "completeness": 100, "drift": 0,
    "completeness_justification": "All steps of the disposable fixture were verified.",
    "drift_justification": "The disposable fixture requires no code changes.",
    "conclusion": "Completed the disposable Task after checking the Board gate and reviewing the fixture status. "
                  "The result is isolated from all original stores.",
}


class CompletionReplay(Replay):
    phase = 1

    def native_seed(self, group, operation, intent, key, path):
        if self.phase == 1 or not TAGGED:
            return super().native_seed(group, operation, intent, key, path)
        denied = self.call(f"{group}.{operation}.tagged_rest", "POST", path, 403, body=intent, key=key)
        assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
        parts = path.split("/")
        request = {"request_id": parts[4]} if operation == "submit_code_investigation_receipt" else {}
        result = self.mcp(key, self.phase, f"okto_pulse_{operation}", {"board_id": parts[2], **request, **intent})
        assert result["outcome"] == "success", result.get("code")
        return result["data"]

    def start_fixture(self, name, agent, key, database):
        fixture = self.prepare(name, agent, key, database)
        board, card = fixture["board"], fixture["card"]
        fixture["source_ref"] = self.http[f"{name}.target"]["body"]["target"]["source_ref"]
        settings = {
            "delivery_evidence_gate": "advisory", "require_task_validation": False,
            "skip_cognitive_consolidation": True, "require_spec_validation": False,
        }
        self.call(f"{name}.fixture_settings", "PATCH", f"/boards/{board}", 200, body={"settings": settings})
        for resource in ("architecture", "mockup", "knowledge_base"):
            self.call(f"{name}.fixture_{resource}", "POST",
                      f"/resource-gate/card/{card}/not-applicable?board_id={board}", 200,
                      body={"resource_type": resource, "justification": "Out of scope for this disposable fixture."})
        self.patch(f"{name}.advisory", board, {"mode": "advisory"})
        moved = self.call(f"{name}.start", "POST", f"/cards/{card}/move", 200, body={"status": "in_progress"})
        assert moved["status"] == "in_progress" and ledger(database, fixture)["moves"] == [["not_started", "in_progress"]]
        return fixture

    def record_execution(self, fixture, agent, key):
        board, card, target = (fixture[name] for name in ("board", "card", "target"))
        current = self.call("edited.execution_subject", "GET", f"/cards/{card}", 200)
        receipt = self.capture("edited-execution", board, card, current["subject_version"], key, fixture["source_ref"])
        intent = {
            "result_investigation_receipt_id": receipt["id"], "disposition": "touched",
            "actual_relative_path": "src/module.py", "idempotency_key": "task-completion-execution",
            "justification": "Recorded the result of the disposable fixture.",
        }
        path = f"/boards/{board}/cards/{card}/implementation-targets/{target}/execution-receipts"
        if TAGGED:
            denied = self.call("edited.execution_tagged_rest", "POST", path, 403, key=key, body=intent)
            assert denied["detail"]["code"] == "code_investigation_actor_kind_required"
            result = self.mcp(key, self.phase, "okto_pulse_submit_implementation_target_execution_receipt",
                              {"board_id": board, "card_id": card, "target_id": target, **intent})
            assert result["outcome"] == "success", result.get("code")
            recorded = result["data"]
        else:
            recorded = self.call("edited.execution_lite_rest", "POST", path, 200, key=key, body=intent)
        record = recorded["record"]
        assert record["target_id"] == target and record["result_investigation_receipt_id"] == receipt["id"]
        assert record["submitted_by"] == agent and record["card_id"] == card and recorded["replayed"] is False
        return [record[field] for field in ("id", "target_id", "target_revision", "result_investigation_receipt_id",
                                            "disposition", "submitted_by")]

    def finish(self, label, fixture, key, *, denied=None, write=False):
        board, card = fixture["board"], fixture["card"]
        query = urlencode({"entity_type": "card", "entity_id": card})
        before = self.call(f"{label}.before", "GET", f"/cards/{card}", 200)
        choices = self.call(f"{label}.preview", "GET", f"/boards/{board}/allowed-transitions?{query}", 200)
        edge = next((row for row in choices["allowed_transitions"] if row["to_status"] == "done"), None)
        assert edge is not None, (label, choices["allowed_transitions"])
        reason = edge["blocked_reason"]
        print(EDITION, label, reason or "allowed", flush=True)
        assert before["status"] == "in_progress"
        assert reason == (f"{denied}: {DETAIL}" if denied else None), (label, edge)
        if not TAGGED:
            guide = self.mcp(key, self.phase, "pulse_next",
                             {"board_id": board, "target_type": "task", "target_id": card})
            gate, = [record for record in guide["gates"] if record["id"] == f"card.done.{edge['gate']}"]
            assert gate["result"] == ("fail" if denied else "pass"), gate
            if denied:
                assert "transition:done" not in guide["next_actions"] and gate["evaluation_reason"] == reason
            self.http[f"{label}.mcp"] = {"gate": gate, "has_completion_action": "transition:done" in guide["next_actions"]}
        summary = {"reason": denied, "status": before["status"], "write_status": None}
        if write:
            status = 409 if denied else 200
            response = self.call(f"{label}.move", "POST", f"/cards/{card}/move", status, body=COMPLETION)
            after = self.call(f"{label}.after", "GET", f"/cards/{card}", 200)
            if denied:
                detail = response["detail"]
                assert detail == DETAIL if TAGGED else detail["code"] == denied, response
                assert after == before
            else:
                assert after["status"] == response["status"] == "done"
            summary.update(status=after["status"], write_status=status)
        return summary


def ledger(database, fixture):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        moves = [json.loads(details) for (details,) in db.execute(
            "SELECT details FROM activity_logs WHERE card_id = ? AND action = 'card_moved' ORDER BY created_at",
            (fixture["card"],),
        )]
        records = db.execute(
            "SELECT id, target_id, target_revision, result_investigation_receipt_id, disposition, submitted_by "
            "FROM implementation_target_execution_records WHERE card_id = ?", (fixture["card"],),
        ).fetchall()
        event_count, = db.execute(
            "SELECT count(*) FROM domain_events WHERE board_id = ? "
            "AND event_type = 'implementation_target.execution_receipt_submitted'", (fixture["board"],),
        ).fetchone()
        return {"moves": [[event["from_status"], event["to_status"]] for event in moves],
                "records": [list(record) for record in records], "execution_events": event_count}


def run():
    root = LAB / (EDITION + (sys.argv[2] if len(sys.argv) > 2 else ""))
    root.mkdir()
    home = root / "home"
    client = CompletionReplay(root)
    output = {"packages": support["verify_packages"](), "original_stores_used": False}
    try:
        with serve(EDITION, root, home, 1, []) as client.origin:
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            created = client.call("fixture.agent", "POST", "/agents", 201, body={"name": "Execution policy agent"}, keep=False)
            agent, key = created["agent"]["id"], created["reveal_once_secret"]
            fixtures = {name: client.start_fixture(name, agent, key, database) for name in ("edited", "control")}
            edited, control = (fixtures[name]["board"] for name in ("edited", "control"))
            output["initial"] = {name: client.finish(f"{name}.initial", fixture, key) for name, fixture in fixtures.items()}
            saved = client.patch("edited.blocking", edited, {"mode": "blocking"})
            peer = client.patch("control.before_restart", control)
            assert saved["code_traceability"] == {**peer["code_traceability"], "mode": "blocking"}
        with serve(EDITION, root, home, 2, []) as client.origin:
            client.phase = 2
            assert client.patch("edited.restarted", edited) == saved
            assert client.patch("control.restarted", control) == peer
            output["missing"] = client.finish("edited.missing", fixtures["edited"], key, denied=MISSING, write=True)
            output["control"] = client.finish("control.advisory", fixtures["control"], key, write=True)
            assert ledger(database, fixtures["edited"]) == {
                "moves": [["not_started", "in_progress"]], "records": [], "execution_events": 0,
            }
            record = client.record_execution(fixtures["edited"], agent, key)
            stricter = client.patch("edited.corroborated", edited, {TRUST: "corroborated"})
            assert stricter["code_traceability"] == {**saved["code_traceability"], TRUST: "corroborated"}
            output["trust"] = client.finish("edited.untrusted", fixtures["edited"], key, denied=INSUFFICIENT, write=True)
            assert ledger(database, fixtures["edited"]) == {
                "moves": [["not_started", "in_progress"]], "records": [record], "execution_events": 1,
            }
            assert client.patch("edited.restored", edited, {TRUST: "single_attestation"}) == saved
            output["completion"] = client.finish("edited.qualified", fixtures["edited"], key, write=True)
            final = {name: ledger(database, fixture) for name, fixture in fixtures.items()}
            for case in final.values():
                assert case["moves"] == [["not_started", "in_progress"], ["in_progress", "done"]]
            assert final["edited"]["records"] == [record] and final["edited"]["execution_events"] == 1
            assert final["control"]["records"] == [] and final["control"]["execution_events"] == 0
            output["ledger"] = final
        write_json(root / "result.json", output)
        print(EDITION, "persisted Card completion gate qualified", flush=True)
    finally:
        write_json(root / "http.json", client.http)


if __name__ == "__main__":
    run()
