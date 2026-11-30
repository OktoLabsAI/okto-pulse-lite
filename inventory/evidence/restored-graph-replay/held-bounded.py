from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

lab = Path(__file__).resolve().parent
repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
old_lab = lab.parent
snapshot = old_lab / "smoke-home/backups/complete"
manifest = snapshot / "manifest.json"
report = json.loads((repo / "inventory/r5-installed-release-qualification.json").read_bytes())
smoke = json.loads((old_lab / "smoke.json").read_bytes())
assert smoke["full_backup_restored"] and smoke["backup_source_files"] == 1789
peer = smoke["runtime"]["created_project_id"]
starter, = set(smoke["runtime"]["boards"]) - {peer}
old_probe = {"board_ids": [starter, peer], "backup_sha256": sha256(manifest.read_bytes()).hexdigest()}
sys.path.insert(0, str(repo / "scripts"))
from verify_lite_standard_followups import verify_file
from smoke_lite_wheel import activate_board_graph, port, wait_for_api
from core.kg.single_writer_lock import KGSingleWriterLock
from pulse_lite.adapters.coordination import build_root_bound_community_write_lock_port

label = sys.argv[1]
wheel_label = "previous_wheel" if label.startswith("previous") else "wheel"
package = report[wheel_label]
wheel = verify_file(repo, package)
assert sha256(wheel.read_bytes()).hexdigest() == package["sha256"]
site = Path(sys.prefix).resolve() / "Lib/site-packages"
with ZipFile(wheel) as archive:
    members = [name for name in archive.namelist() if name.startswith(("core/", "pulse_lite/")) and not name.endswith("/")]
    assert all((site / name).read_bytes() == archive.read(name) for name in members)
work = lab / label
work.mkdir()
home = work / "isolated-home"
assert home.resolve().is_relative_to(work.resolve()) and snapshot.resolve() != home.resolve()

def environment():
    env = os.environ.copy()
    for name in ("DATA_DIR", "DATA_DIR_ORIGIN", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
                 "PYTHONPATH", "PYTHONHOME", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT",
                 "PUBLIC_HOST", "HOST", "MCP_HOST", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "API_KEY",
                 "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_REBUILD_BASE_DIR"):
        env.pop(name, None)
    env.update(PATH=os.defpath, KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false", OKTO_PULSE_NO_BANNER="1",
               PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    return env

opener = build_opener(ProxyHandler({}))
env = environment()
executable = Path(sys.executable).parent / "pulse-lite.exe"
restore = subprocess.run(
    [str(executable), "storage", "restore-copy", "--snapshot", str(snapshot), "--output-home", str(home)],
    check=True, timeout=180, env=env, cwd=work, capture_output=True, encoding="utf-8",
)
restoration = json.loads(restore.stdout)
assert restoration["manifest_sha256"] == old_probe["backup_sha256"]
database_before = sha256((home / "data/pulse.db").read_bytes()).hexdigest()
print(f"{label} restored: {database_before}", flush=True)
code = """
import logging
from pulse_lite import runtime
from pulse_lite.cli import main
original = runtime.build_uvicorn_log_config

def diagnostic_log_config():
    cfg = original()
    cfg["loggers"]["pulse_lite.api.boards"] = {
        "handlers": ["default"], "level": "INFO", "propagate": False,
    }
    return cfg

runtime.build_uvicorn_log_config = diagnostic_log_config
main()
"""

@contextmanager
def serve():
    api, mcp = port(), port()
    while api == mcp:
        mcp = port()
    origin = f"http://127.0.0.1:{api}"
    log = work / "runtime.log"
    with log.open("wb") as output:
        child = subprocess.Popen(
            [sys.executable, "-I", "-B", "-u", "-c", code, "serve", "--home", str(home),
             "--api-port", str(api), "--mcp-port", str(mcp), "--accept-terms"],
            cwd=work, env=env, stdout=output, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            wait_for_api(child, opener, origin, log, startup_timeout=240)
            yield origin
        finally:
            if child.poll() is None:
                child.send_signal(signal.CTRL_BREAK_EVENT)
                child.wait(timeout=45)

def request(origin, route, method="GET"):
    start = monotonic()
    try:
        result = opener.open(Request(origin + route, method=method), timeout=60)
    except HTTPError as error:
        result = error
    with result:
        body = result.read()
        return {"status": result.status, "retry_after": result.headers.get("Retry-After"),
                "body": json.loads(body) if "json" in result.headers.get("Content-Type", "") else None,
                "seconds": round(monotonic() - start, 3)}

by_board = {}
order = (peer, starter) if label.endswith("peer") else (starter, peer)
with serve() as origin:
    assert request(origin, "/")["status"] == 200
    boards = request(origin, "/api/v1/boards")
    assert boards["status"] == 200 and {board["id"] for board in boards["body"]} == {starter, peer}
    for identity in order:
        if identity == starter:
            guard = KGSingleWriterLock(write_lock_port=build_root_bound_community_write_lock_port(home))
            acquired = guard.acquire(board_id=identity, operation="bounded_restore_replay",
                                     owner_id="isolated-release-replay", ttl_seconds=120)
            assert acquired.acquired and acquired.owner_token is not None

            class ReleaseAfterTwoBusy:
                responses = 0
                released = False

                def release(self):
                    assert guard.release(board_id=identity, owner_token=acquired.owner_token)
                    self.released = True

                def open(self, http_request, **options):
                    try:
                        return opener.open(http_request, **options)
                    except HTTPError as error:
                        if error.code == 503:
                            self.responses += 1
                            if self.responses == 2:
                                self.release()
                        raise

            proxy = ReleaseAfterTwoBusy()
            try:
                activate_board_graph(proxy, origin, identity)
                assert proxy.responses == 2 and proxy.released
            finally:
                if not proxy.released:
                    proxy.release()
        else:
            activate_board_graph(opener, origin, identity)
        graph = request(origin, f"/api/v1/kg/boards/{identity}/graph")
        if graph["status"] == 200:
            graph["body"] = {key: graph["body"][key] for key in ("nodes", "edges")}
        by_board[identity] = {"graph": graph}
    topics = request(origin, f"/api/v1/boards/{starter}/topics")
    assert topics["status"] == 200
    topics = [topic["name"] for topic in topics["body"]]
runtime_log = (work / "runtime.log").read_text(errors="replace", encoding="utf-8")
for board, witness in by_board.items():
    pattern = rf'POST /api/v1/boards/{board}/runtime/activate HTTP/1\.1" (\d+)'
    statuses = [int(code) for code in re.findall(pattern, runtime_log)]
    diagnostic_count = sum(f"board_runtime.activation_busy board={board} " in line
                           for line in runtime_log.splitlines())
    assert statuses[-1] == 200 and statuses[:-1] == [503] * diagnostic_count and len(statuses) <= 4
    assert witness["graph"]["status"] == 200
    witness["automatic_attempt_statuses"] = statuses
    print(f"{board}: {statuses}", flush=True)
diagnostics = [line.strip() for line in runtime_log.splitlines()
               if re.search(r"board_runtime\.activation_(busy|failed)", line)]
capture = {"wheel": package, "case": label, "activated_in_order": list(order), "boards": by_board,
           "restored_database_before_boot_sha256": database_before, "backup_manifest_sha256": old_probe["backup_sha256"],
           "backup_manifest_preserved": sha256(manifest.read_bytes()).hexdigest() == old_probe["backup_sha256"],
           "verified_installed_members": len(members), "diagnostics": diagnostics, "restored_topics": topics,
           "original_stores_used": False}
(work / "result.json").write_text(json.dumps(capture, indent=2) + "\n", encoding="utf-8")