"""Prepare native Guideline and Policy fixtures for a read-only dialog replay."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import monotonic, sleep

repo, work = map(Path, sys.argv[1:3])
runtime = sys.argv[3]
assert runtime in {"baseline", "lite"}
edition = "tagged" if runtime == "baseline" else "lite"
sys.path.insert(0, str(repo/"inventory/evidence/card-spec-historical-runners"))
from stage_replay import Replay, serve, write_json

work.mkdir()
home = work/"home"
assert not home.exists() and home.resolve().is_relative_to(work.resolve())

def snapshot():
    path, = home.rglob("pulse.db")
    assert path.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True) as db:
        names = [row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")]
        relevant = [name for name in names if name.startswith(("guideline_retirement","semantic_guideline_waiver",
                      "semantic_guideline_skip","semantic_policy_skip"))]
        assert "guideline_retirements" in relevant and any("waiver" in name for name in relevant), relevant
        result = {}
        for name in relevant:
            assert name.isidentifier()
            rows = sorted(repr(row) for row in db.execute(f'SELECT * FROM "{name}"'))
            result[name] = {"rows":len(rows),"sha256":sha256("\n".join(rows).encode()).hexdigest()}
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return result

with serve(runtime,work,home,1,[]) as origin:
    replay = Replay(work)
    replay.origin = origin
    board_name = "Guideline retirement audit"
    board = replay.call("global-board","POST","/boards",201,{"name":board_name})
    title = "Evidence retention guideline"
    guideline = replay.call("guideline","POST","/guidelines",201,
                            {"title":title,"content":"Keep the recorded evidence available to reviewers.","tags":["retirement-audit"]})
    subprocess.run([sys.executable,"-I","-B",str(work.parent/"seed.py"),runtime],check=True,timeout=190)
    policy = json.loads((work/"fixture.json").read_bytes())
    before = snapshot()
    write_json(work/"ready.json",{"edition":edition,"origin":origin,"original_stores_used":False,
        "global_board":board["id"],"global_board_name":board_name,"guideline":guideline["id"],"guideline_title":title,
        "policy":{key:policy[key] for key in ("skip","review","request")}})
    deadline = monotonic()+660
    while not (work/"browser.done").is_file():
        assert monotonic() < deadline, "Policy dialog replay timed out"
        sleep(0.25)
    after = snapshot()
    assert after == before
with serve(runtime,work,home,2,[]) as origin:
    reopened = snapshot()
    assert reopened == before
write_json(work/"observed.json",{"edition":edition,"original_stores_used":False,
                                "integrity":"ok","before":before,"after":after,"reopened":reopened})
