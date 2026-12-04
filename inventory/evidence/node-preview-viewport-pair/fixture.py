"""Serve an empty test Board and verify its stage records remain empty after restart."""
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

root, work = map(Path, sys.argv[1:3])
edition = sys.argv[3]
assert edition in {"baseline", "lite"}
sys.path.insert(0, str(root / "inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work / "home"
assert home.resolve().is_relative_to(work.resolve()) and not home.exists()
label = "Node preview verification"
tables = ("stories", "ideations", "refinements", "specs", "cards")

def verify_empty():
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        counts = {table: conn.execute(f"SELECT count(*) FROM {table} WHERE board_id=?", (board,)).fetchone()[0]
                  for table in tables}
        assert all(value == 0 for value in counts.values()), counts
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return counts

with serve(edition, work, home, 1, []) as origin:
    replay = Replay(work)
    replay.origin = origin
    board = replay.call("stage_states_board","POST","/boards",201,{"name":label})["id"]
    activation = replay.call("activate","POST",f"/boards/{board}/runtime/activate",200,{})
    assert activation["state"] in {"ready","warming"}, activation
    initial = verify_empty()
    write_json(work / "ready.json", {"origin": origin, "board": board, "name": label, "edition": edition,
                                     "original_stores_used": False})
    deadline = monotonic() + 660
    while not (work / "browser.done").is_file():
        assert monotonic() < deadline, "Browser did not complete in the isolated fixture"
        sleep(0.25)
    observed = verify_empty()
with serve(edition, work, home, 2, []):
    restarted = verify_empty()
assert initial == observed == restarted
write_json(work / "observed.json", {
    "edition": edition, "board": board, "sqlite_integrity": "ok",
    "phase_counts": {"before_browser": initial,"after_browser": observed,"after_restart": restarted},
    "original_stores_used": False,
})



