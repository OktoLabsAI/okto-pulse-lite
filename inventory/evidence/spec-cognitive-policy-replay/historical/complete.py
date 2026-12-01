from hashlib import sha256
import json
import sys

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from replay import (
    EDITION, POLICY, ROOT, Replay, board_settings, evaluate, history_count,
    serve, verify_packages, write_json,
)


def inspect_ledger(home, board):
    path, = (home / "rebuild/audit/cognitive_pending" / board).glob("*.json")
    ledger = json.loads(path.read_bytes())
    assert ledger["board_id"] == board
    assert ledger["pending_count"] == len(ledger["items"])
    assert all(row["status"] == "pending" for row in ledger["items"])
    assert set(ledger["pending_refs"]) == {row["source_ref"] for row in ledger["items"]}
    return path, set(ledger["pending_refs"])


def reconstruct_replay():
    home = ROOT / "home"
    replay = Replay(ROOT)
    first_capture = ROOT / "http.json"
    replay.cases = json.loads(first_capture.read_bytes())
    raw = replay.cases
    fixtures = {}
    report = {"packages": verify_packages(), "original_stores_used": False}
    report["before"] = {}
    report["after_restart"] = {}
    for board in ("edited", "control"):
        board_id = raw[f"{board}.create"]["body"]["id"]
        names = ("direct", "decision", "rollback") if board == "edited" else ("direct", "decision")
        path, pending_refs = inspect_ledger(home, board_id)
        entities = {name: raw[f"{board}.{name}.create"]["body"]["id"] for name in names}
        decision, = raw[f"{board}.decision.initial.before"]["body"]["decisions"]
        expected = {
            f"decision:{entities[name]}:{decision['id']}" if name == "decision" else f"spec:{entities[name]}"
            for name in names
        }
        assert pending_refs == expected
        fixtures[board] = {
            "board": board_id,
            "ledger": path,
            "ledger_sha256": sha256(path.read_bytes()).hexdigest(),
            "entities": {name: {"id": spec_id} for name, spec_id in entities.items()},
        }
        initial = raw[f"{board}.initial.read"]["body"]["settings"]
        restarted = raw[f"{board}.restarted.read"]["body"]["settings"]
        assert initial[POLICY] is False and restarted == {**initial, POLICY: board == "edited"}
        for name in ("direct", "decision"):
            for phase, label in [("before", "initial"), ("after_restart", "restarted")]:
                allowed = phase == "after_restart"
                if allowed and board != "edited":
                    continue
                before, preview, move, after = (raw[f"{board}.{name}.{label}.{step}"]
                                                for step in ("before", "preview", "move", "after"))
                edge, = [edge for edge in preview["body"]["allowed_transitions"] if edge["to_status"] == "done"]
                blocker = "cognitive_consolidation_pending"
                assert (edge["blocked_reason"] is None) is allowed
                assert before["body"]["status"] == "in_progress"
                assert move["status"] == (200 if allowed else 400)
                if allowed:
                    status_rows = history_count(home, entities[name])
                    assert status_rows == 1 and after["body"]["status"] == "done"
                else:
                    status_rows = 0  # The first runner checked this before the policy edit.
                    assert before["body"] == after["body"] and blocker in str(move["body"]["detail"])
                report[phase][f"{board}.{name}"] = {
                    "preview_blocked": not allowed,
                    "reason": None if allowed else blocker,
                    "move_http": move["status"],
                    "status": after["body"]["status"],
                    "status_history": status_rows,
                    "pending_source_preserved": True,
                }
    try:
        with serve(EDITION, ROOT, home, 3, []) as replay.origin:
            for board in ("edited", "control"):
                assert board_settings(replay, f"{board}.third_start", fixtures[board]) == raw[
                    f"{board}.restarted.read"]["body"]["settings"]
            for name in ("direct", "decision"):
                result = evaluate(replay, home, f"control.{name}.restarted", fixtures["control"],
                                  allow=False, case=name)
                result["pending_source_preserved"] = result.pop("pending_ledger_preserved")
                report["after_restart"][f"control.{name}"] = result
            restored = board_settings(replay, "edited.disable", fixtures["edited"], edit=False)
            assert restored == raw["edited.initial.read"]["body"]["settings"]
            result = evaluate(replay, home, "edited.restored", fixtures["edited"], allow=False, case="rollback")
            result["pending_source_preserved"] = result.pop("pending_ledger_preserved")
            report["restored"] = result
        report["settings"] = {
            "initial": False, "edited_after_restart": True, "control_after_restart": False,
            "restored": False, "unrelated_preserved": True,
        }
        write_json(ROOT / "result.json", report)
    finally:
        write_json(ROOT / "completed-http.json", replay.cases)


if __name__ == "__main__":
    reconstruct_replay()
