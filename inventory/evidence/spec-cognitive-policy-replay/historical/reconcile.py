import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from complete import inspect_ledger
from replay import POLICY, ROOT, history_count, verify_packages, write_json


def summarize(raw, label, *, allowed, status_rows):
    before, preview, move, after = (raw[f"{label}.{step}"] for step in ("before", "preview", "move", "after"))
    edge, = [entry for entry in preview["body"]["allowed_transitions"] if entry["to_status"] == "done"]
    blocker = "cognitive_consolidation_pending"
    assert before["body"]["status"] == "in_progress" and (edge["blocked_reason"] is None) is allowed
    if allowed:
        assert move["status"] == 200 and move["body"]["status"] == after["body"]["status"] == "done"
    else:
        assert move["status"] == 400 and blocker in edge["blocked_reason"] and blocker in str(move["body"]["detail"])
        assert before["body"] == after["body"]
    return {"preview_blocked": not allowed, "reason": None if allowed else blocker,
            "move_http": move["status"], "status": after["body"]["status"], "status_history": status_rows,
            "pending_source_preserved": True}


def reconcile():
    raw = json.loads((ROOT / "completed-http.json").read_bytes())
    first = json.loads((ROOT / "http.json").read_bytes())
    assert first == {key: raw[key] for key in first}
    home = ROOT / "home"
    report = {"packages": verify_packages(), "original_stores_used": False,
              "before": {}, "after_restart": {}}
    for board in ("edited", "control"):
        board_id = raw[f"{board}.create"]["body"]["id"]
        names = ("direct", "decision", "rollback") if board == "edited" else ("direct", "decision")
        entities = {name: raw[f"{board}.{name}.create"]["body"]["id"] for name in names}
        decision, = raw[f"{board}.decision.initial.before"]["body"]["decisions"]
        assert decision["status"] == "active"
        expected = {f"spec:{entities[name]}" for name in names if name != "decision"}
        expected.add(f"decision:{entities['decision']}:{decision['id']}")
        if board == "edited":
            expected.add(f"spec:{entities['decision']}")
        _, pending = inspect_ledger(home, board_id)
        assert pending == expected
        initial = raw[f"{board}.initial.read"]["body"]["settings"]
        assert initial[POLICY] is False and initial["delivery_evidence_gate"] == "advisory"
        for stage in ("restarted", "third_start"):
            assert raw[f"{board}.{stage}.read"]["body"]["settings"] == {**initial, POLICY: board == "edited"}
        for case in ("direct", "decision"):
            rows = history_count(home, entities[case])
            assert rows == int(board == "edited")
            name = f"{board}.{case}"
            report["before"][name] = summarize(raw, f"{name}.initial", allowed=False, status_rows=0)
            report["after_restart"][name] = summarize(raw, f"{name}.restarted", allowed=(board == "edited"),
                                                      status_rows=rows)
        if board == "edited":
            assert raw["edited.disable.read"]["body"]["settings"] == initial
            assert history_count(home, entities["rollback"]) == 0
            report["restored"] = summarize(raw, "edited.restored", allowed=False, status_rows=0)
    report["settings"] = {"initial": False, "edited_after_restart": True, "control_after_restart": False,
                          "restored": False, "unrelated_preserved": True}
    write_json(ROOT / "result.json", report)
    print(f"Reconciled nine native outcomes on {ROOT.name}")


if __name__ == "__main__":
    reconcile()
