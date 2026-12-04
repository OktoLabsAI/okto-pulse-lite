import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from stage_replay import Replay, serve, write_json

edition = sys.argv[1]
assert edition in {"baseline", "candidate"}
root = Path(__file__).resolve().parent
directory = root / edition
home = directory / "home"
state = json.loads((directory / "state-before.json").read_bytes())
board_id = state["board"]
path = f"/kg/boards/{board_id}/exploration/analytics"
payload = {"node_types":["Entity"],"relationship_types":["precedes"],"graph_layer":"all","algorithm":"components"}
db, = home.rglob("pulse.db")

def run(name):
    subprocess.run([sys.executable,"-B",str(root/name),edition],cwd=root,timeout=380,check=True)

replay = Replay(directory)
with serve(edition, directory, home, 4, []) as replay.origin:
    write_json(directory / "ready-2.json", {"origin":replay.origin})
    history = []
    for attempt in range(72):
        answer = replay.call(f"fixture.topology.{attempt}","POST",path,payload=payload)
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=10) as connection:
            row = {"queue": connection.execute(
                "SELECT status, count(*) FROM consolidation_queue GROUP BY status").fetchall(),
                "nodes":answer["nodes"], "edges":answer["edges"], "complete":answer["complete"]}
        history.append(row)
        if attempt % 10 == 0 or history[-1]!=history[-2]:
            print(edition, attempt,row,flush=True)
        if answer["complete"] and (answer["nodes"],answer["edges"])==(4,3):
            break
        time.sleep(5)
    write_json(directory / "topology-progress.json",history)
    assert (history[-1]["nodes"],history[-1]["edges"]) == (4,3),history[-1]
    run("analytics.py")
run("native.py")
