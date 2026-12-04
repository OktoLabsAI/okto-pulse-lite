"""Verify one recorded erasure continuation after explicit graph initialization."""
from pathlib import Path
from time import monotonic, sleep
import json
import sqlite3
import sys

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

lab = Path(__file__).resolve().parent
dir_ = lab / "recovery-after-due"
dir_.mkdir(exist_ok=False)
home = (lab / "candidate" / "home").resolve(strict=True)
assert home.is_relative_to(lab.resolve()) and (home / "global/graph_backend_binding.json").is_file()
ids = json.loads((home.parent / "ids-complete.json").read_bytes())
roles = {label: identity for identity, label in ids.items()}
db_path = (home / "data/pulse.db").resolve(strict=True)
assert db_path.is_relative_to(home)

def state():
    with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=8) as db:
        return dict(zip(("pending_erasure_jobs", "deleted_board_rows", "surviving_board_rows"), (
            db.execute("SELECT count(*) FROM kg_board_erasure_jobs WHERE board_id = ?",
                       (roles["control-board"],)).fetchone()[0],
            db.execute("SELECT count(*) FROM boards WHERE id = ?", (roles["control-board"],)).fetchone()[0],
            db.execute("SELECT count(*) FROM boards WHERE id = ?", (roles["work-board"],)).fetchone()[0],
        )))

replay = Replay(dir_)
before = state()
with serve("candidate", dir_, home, 2, []) as replay.origin:
    deadline = monotonic() + 100
    after = state()
    while after["pending_erasure_jobs"] and monotonic() < deadline:
        sleep(.5)
        after = state()
    work = roles["work-board"]
    grant, = replay.call("surviving grant", "GET", f"/agents/board/{work}")
    share, = replay.call("surviving share", "GET", f"/boards/{work}/shares")
    assert grant["id"] == roles["primary-agent"]
    assert share["id"] == roles["primary-share"] and share["permission"] == "editor"
result = {"after_manual_init_before_serve": before, "after_restart": after,
          "surviving_agent_and_share_verified": True,
          "global_binding_present": (home / "global/graph_backend_binding.json").is_file()}
write_json(dir_ / "recovery.json", result)
assert after == {"pending_erasure_jobs": 0, "deleted_board_rows": 0, "surviving_board_rows": 1}, after
print("The erasure continuation completed after explicit initialization and restart.")


