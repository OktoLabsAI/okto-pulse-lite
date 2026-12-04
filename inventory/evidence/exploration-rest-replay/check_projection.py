from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import time

from stage_replay import Replay, serve, write_json

edition = sys.argv[1]
assert edition in {"baseline", "candidate"}
root = Path(__file__).resolve().parent
directory = root / edition
directory.mkdir()
home = directory / "home"

def run(name, *args):
    subprocess.run([sys.executable, "-B", str(root / name), edition, *args], cwd=root, timeout=380, check=True)

def read(filename):
    return json.loads((directory / filename).read_bytes())

def process_counts():
    db, = home.rglob("pulse.db")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=8) as conn:
        counts = dict(conn.execute("SELECT status, count(*) FROM consolidation_queue GROUP BY status"))
        audits = conn.execute("SELECT count(*) FROM consolidation_audit WHERE committed_at IS NOT NULL").fetchone()[0]
    return counts, audits

projection_ready = False
with serve(edition, directory, home, 1, []) as origin:
    write_json(directory / "ready-1.json", {"origin": origin})
    run("explore_before.py", "before")
    assert read("raw-before.json")["lineage.graph.dependencies"]["status"] == 422
    state = read("state-before.json")
    probe = Replay(directory)
    probe.origin = origin
    progress = []
    for attempt in range(44):
        responses = {}
        for label in ("board", "peer"):
            name = f"{label}.{attempt}"
            try:
                body = probe.call(name, "GET", f"/kg/boards/{state[label]}/exploration/history/commits")
            except AssertionError:
                assert probe.cases[name]["status"] == 503
            record = probe.cases[name]
            responses[label] = {"status": record["status"], "entries": len(record["body"].get("entries", ()))}
        counts, audit_count = process_counts()
        row = {"responses": responses, "queue":counts, "committed_audits":audit_count}
        progress.append(row)
        if attempt % 5 == 0 or progress[-1] != progress[-2]:
            print(edition, "projection", attempt, row, flush=True)
        if responses["board"]["entries"] >= 3 and responses["peer"]["status"] == 200:
            projection_ready = True
            break
        time.sleep(4)
    write_json(directory / "projection-progress.json", progress)
    run("explore.py", "resume")
    readback = read("raw-resume.json")["exploration.history.initial"]
    assert readback["status"] == (200 if projection_ready else responses["board"]["status"])
with serve(edition, directory, home, 2, []) as origin:
    write_json(directory / "ready-2.json", {"origin": origin})
    run("explore.py", "after")
    assert not read("errors-after.json")
    if projection_ready:
        run("analytics.py")
run("native.py")
print(edition, "projection ready", projection_ready, flush=True)
