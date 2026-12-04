"""Prepare isolated installed browser fixtures and read them back after restart."""
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

root, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"tagged", "lite"}
runtime = "baseline" if edition == "tagged" else "lite"
sys.path.insert(0, str(root / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work / "home"
assert home.resolve().is_relative_to(work.resolve()) and not home.exists()

def database():
    file, = home.rglob("pulse.db")
    assert file.resolve().is_relative_to(home.resolve())
    return file

def states():
    with sqlite3.connect(database().as_uri() + "?mode=ro", uri=True) as conn:
        return {
            "boards": conn.execute("SELECT id, name FROM boards ORDER BY id").fetchall(),
            "ideations": conn.execute("SELECT id, status, version FROM ideations ORDER BY id").fetchall(),
            "refinements": conn.execute("SELECT id, status, version FROM refinements ORDER BY id").fetchall(),
            "specs": conn.execute("SELECT id, status, version FROM specs ORDER BY id").fetchall(),
            "integrity": conn.execute("PRAGMA integrity_check").fetchone()[0],
        }

with serve(runtime, work, home, 1, []) as origin:
    replay = Replay(work)
    replay.origin = origin
    board_name = "Retained help and context audit"
    board = replay.call("board", "POST", "/boards", 201, {"name": board_name})["id"]
    route = f"/boards/{board}/ideations"
    parent, subject_title = "Guide evidence source", "Context evidence source"
    guide_parent = replay.call("guide-parent", "POST", route, 201, {"title": parent})
    subject = replay.call("context-subject", "POST", route, 201,
                          {"title": subject_title, "description": "Only synthetic context belongs in the refinement draft."})
    with sqlite3.connect(database(), timeout=30) as conn:
        conn.execute("UPDATE ideations SET status = 'done' WHERE id IN (?,?)", (guide_parent["id"], subject["id"]))
        assert conn.execute("SELECT changes()").fetchone() == (2,)
    refinement_title = "Submission guide evidence"
    replay.call("refinement", "POST", f"/ideations/{guide_parent['id']}/refinements", 201,
                {"ideation_id": guide_parent["id"], "title": refinement_title,
                 "in_scope": ["Retain scoped guidance."], "delivery_context": "greenfield"})
    before = states()
    assert before["integrity"] == "ok"
    write_json(work / "ready.json", {"origin": origin, "edition": edition, "board": board, "board_name": board_name,
                                   "ideation_title": subject_title, "refinement_title": refinement_title,
                                   "original_stores_used": False})
    stop = work / "browser.done"
    deadline = monotonic() + 600
    while not stop.is_file():
        assert monotonic() < deadline, "Browser fixtures did not finish"
        sleep(0.25)
    after = states()
    assert after == before
with serve(runtime, work, home, 2, []) as origin:
    restarted = states()
    assert restarted == before
write_json(work / "observed.json", {"edition": edition, "before": before, "after": after, "restarted": restarted,
                                   "original_stores_used": False})
