"""Compare the copied Lineage Board with a newly created Board in each installed edition."""
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sqlite3
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
FIXTURES = LAB / "fixtures-board-root"
EDITION = sys.argv[1]
TAGGED = EDITION == "baseline"
sys.path[:0] = [str(REPO / "scripts"), str(REPO / 'inventory/evidence/card-spec-historical-runners')]
from seed_lineage_fixture import snapshot
from stage_replay import opener, serve, write_json
from verify_lite_standard_followups import verify_file
from preheld_writer import attach, hold_writer


def qualified_packages():
    baseline = json.loads((REPO / "inventory/r5-spec-missing-link-policy-restart.json").read_bytes())
    current = json.loads((REPO / "inventory/r5-lineage-node-keyboard-verification.json").read_bytes())
    wheels = baseline["tagged_wheels"].values() if TAGGED else [current["wheel"]]
    site = Path(sys.prefix) / "Lib/site-packages"
    results = []
    for proof in wheels:
        path = verify_file(REPO, proof)
        assert sha256(path.read_bytes()).hexdigest() == proof["sha256"]
        with ZipFile(path) as archive:
            package = [name for name in archive.namelist()
                       if name.startswith(("okto_pulse/", "core/", "pulse_lite/")) and not name.endswith("/")]
            assert package and all((site / name).read_bytes() == archive.read(name) for name in package)
        results.append({"proof": proof, "package_members": len(package)})
    return results


def sqlite_path(home):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    return database


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def first_open_file(home, board):
    files = list((home / "boards" / board / "grafx").glob("*/bootstrap/first-open.complete"))
    if not files:
        return None
    path, = files
    return {"sha256": sha256(path.read_bytes()).hexdigest(), "generation": path.parent.parent.name}


class Client:
    origin: str

    def __init__(self):
        self.captures = {}

    def call(self, label, method, path, body=None):
        req = Request(self.origin + "/api/v1" + path, None if body is None else json.dumps(body).encode(),
                      {"Content-Type": "application/json"}, method=method)
        start = monotonic()
        try:
            response = opener.open(req, timeout=120)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            result = {"status": response.status, "retry_after": response.headers.get("Retry-After"),
                      "body": json.loads(raw) if raw else None}
        self.captures[label] = result
        detail = result["body"].get("detail") if isinstance(result["body"], dict) else None
        reason = detail.get("code") if isinstance(detail, dict) else detail
        print(EDITION, label, result["status"], reason or "", round(monotonic() - start, 2), flush=True)
        return result

    def activate(self, label, board):
        attempts = []
        for attempt, delay in enumerate((1, 2, 4, None), 1):
            row = self.call(f"{label}.{attempt}", "POST", f"/boards/{board}/runtime/activate")
            if row["status"] == 200:
                assert row["body"] == {"board_id": board, "state": "ready"}
                attempts.append({"status": 200, "code": None, "retry_after": None})
                break
            assert row["status"] == 503, row
            detail = row["body"]["detail"]
            code = detail.get("code") if isinstance(detail, dict) else detail.partition(":")[0]
            attempts.append({"status": 503, "code": code, "retry_after": row["retry_after"]})
            if code != "board_runtime_busy" or row["retry_after"] != "1" or delay is None:
                break
            assert detail["retryable"] is True, row
            sleep(delay)
        return attempts

    def check_board(self, label, board):
        summary = {"activation": self.activate(label + ".activate", board)}
        for name, path in (("graph", f"/kg/boards/{board}/graph"), ("topics", f"/boards/{board}/topics")):
            row = self.call(label + "." + name, "GET", path)
            body = row["body"]
            if row["status"] == 200 and name == "graph":
                assert isinstance(body["nodes"], list) and isinstance(body["edges"], list)
            summary[name] = row["status"]
        return summary


def run():
    location = LAB / (EDITION + (sys.argv[2] if len(sys.argv) > 2 else ""))
    location.mkdir()
    source = FIXTURES / EDITION / "home"
    home = location / "home"
    copytree(source, home)
    old_db, test_db = sqlite_path(source), sqlite_path(home)
    before = digest(snapshot(old_db))
    assert before == digest(snapshot(test_db))
    with sqlite3.connect(test_db.as_uri() + "?mode=ro", uri=True) as db:
        original, = db.execute("SELECT id FROM boards").fetchone()
    client = Client()
    result = {"packages": qualified_packages(), "original_stores_used": False,
              "copied_graph_marker": first_open_file(home, original), "copied_relational_before": before}
    try:
        # A byte copy already includes an initialized database and keys.
        with hold_writer(EDITION, home, original) as release, serve(EDITION, location, home, 2, []) as client.origin:
            attach(client, "copied.activate", release, 4, [503] * 4)
            assert client.call("copied.board", "GET", f"/boards/{original}")["status"] == 200
            result["copied"] = client.check_board("copied", original)
            fresh = client.call("fresh.board", "POST", "/boards", {"name": "Runtime activation isolated control"})
            assert fresh["status"] == 201, fresh
            peer = fresh["body"]["id"]
            result["fresh"] = client.check_board("fresh", peer)
            result["copied_after_peer"] = client.check_board("copied_after_peer", original)
        fence = nullcontext(None) if TAGGED else hold_writer(EDITION, home, original)
        with fence as release, serve(EDITION, location, home, 3, []) as client.origin:
            if not TAGGED:
                attach(client, "copied_restarted.activate", release, 2, [503, 503, 200])
            result["fresh_restarted"] = client.check_board("fresh_restarted", peer)
            result["copied_restarted"] = client.check_board("copied_restarted", original)
        result["copied_relational_after"] = digest(snapshot(test_db))
        result["source_relational_after"] = digest(snapshot(old_db))
        assert result["copied_relational_after"] == result["source_relational_after"] == before
        write_json(location / "result.json", result)
    finally:
        write_json(location / "http.json", client.captures)


if __name__ == "__main__":
    run()
