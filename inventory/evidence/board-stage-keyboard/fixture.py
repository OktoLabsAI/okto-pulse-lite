"""Serve a fresh, isolated board for installed keyboard qualification."""

from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

repo, work, site = (Path(arg).resolve() for arg in sys.argv[1:4])
edition = sys.argv[4]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(repo / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json


def observe(home, board):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home)
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        identity, = db.execute("SELECT id, name FROM boards WHERE id = ?", (board,)).fetchall()
        counts = {}
        for table in ("stories", "ideations", "refinements", "specs", "cards"):
            count, = db.execute(f"SELECT count(*) FROM {table} WHERE board_id = ?", (board,)).fetchone()
            counts[table] = count
    return {"board": list(identity), "stage_counts": counts}


work.mkdir()
home = work / "home"
assert not home.exists() and home.is_relative_to(work)
sources = [str(work / "unused-import-path"), str(site)]
api = Replay(work)
name = "Keyboard stage audit"
with serve(edition, work, home, 1, sources) as api.origin:
    board = api.call("create-board", "POST", "/boards", 201, {"name": name})["id"]
    api.call("activate-board", "POST", f"/boards/{board}/runtime/activate", 200, {})
    before = observe(home, board)
    write_json(work / "ready.json", {
        "origin": api.origin, "edition": edition, "board": board, "name": name, "original_stores_used": False,
    })
    done = work / "browser.done"
    deadline = monotonic() + 600
    while not done.is_file():
        assert monotonic() < deadline, "Keyboard probe did not finish"
        sleep(0.2)
    assert done.read_text().strip() == "0", "Keyboard probe failed"
    after = observe(home, board)
with serve(edition, work, home, 2, sources):
    restarted = observe(home, board)
assert before == after == restarted
write_json(work / "observed.json", {
    "edition": edition, "before": before, "after": after, "restart": restarted,
    "original_stores_used": False, "sqlite_integrity": "ok",
})
