"""Serve the historical Task Validation wheel and read back the browser's saves."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request
from zipfile import ZipFile

from replay_lite_stage_creation import OPENER, ROOT, create, port, read, stop, wait_for_api, write
from replay_lite_story_accessibility import verify_installation, verify_served_assets
from verify_lite_standard_followups import verify_file


BOARD = "Task Validation fixture"
ACTIVE_TEMPLATE = "/default-board-config/active?scope=global"
FIELDS = ("require_task_validation", "min_confidence", "min_completeness", "max_drift")


def request(origin, path, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    url = Request(origin + "/api/v1" + path, data, {"Content-Type": "application/json"}, method=method)
    with OPENER.open(url, timeout=60) as response:
        if response.status != 200:
            raise ValueError(f"{method} {path} returned {response.status}")
        return json.load(response)


def thresholds(payload):
    return {field: payload[field] for field in FIELDS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    home = output / "home"
    report = read("r5-task-threshold-labels-verification.json")
    commit = report["source_commit"]
    wheel = verify_file(ROOT, report["wheel"])
    installed = args.installed.resolve()
    manifest, package_members, index = verify_installation(wheel, installed, commit)
    lineage = read("r5-lineage-node-keyboard-verification.json")
    with ZipFile(wheel) as current, ZipFile(verify_file(ROOT, lineage["wheel"])) as previous:
        def backend(archive):
            return {name: archive.read(name) for name in archive.namelist()
                    if not name.startswith("pulse_lite/frontend_dist/") and not name.endswith(".dist-info/RECORD")}

        shared = backend(current)
        if shared != backend(previous) or len(shared) != report["identical_nonfrontend_members"]:
            raise ValueError("Historical wheel backend members differ")
    excluded = {"API_KEY", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
                "PYTHONHOME", "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
                "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
                "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_API_KEY", "DEEPLINK_URL"}
    env = {name: value for name, value in os.environ.items() if name.upper() not in excluded}
    env.update(HOST="127.0.0.1", MCP_HOST="127.0.0.1", KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
               OKTO_PULSE_SKIP_DEMO_SEED="1", OKTO_PULSE_NO_BANNER="1", HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1", DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home))
    api, mcp = port(), port()
    while api == mcp:
        mcp = port()
    origin = f"http://127.0.0.1:{api}"
    startup = (
        "import sys; from pathlib import Path; "
        f"target = Path({str(installed)!r}); sys.path.insert(0, str(target)); "
        "import core, pulse_lite.cli as cli; "
        "assert all(Path(m.__file__).resolve().is_relative_to(target) for m in (core, cli)); cli.main()"
    )
    command = [sys.executable, "-I", "-B", "-u", "-c", startup, "serve", "--home", str(home),
               "--api-port", str(api), "--mcp-port", str(mcp), "--accept-terms"]
    logfile = output / "server.log"
    with logfile.open("wb") as log:
        process = subprocess.Popen(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0)
        try:
            wait_for_api(process, OPENER, origin, logfile, startup_timeout=240)
            board = create(origin, "/boards", {"name": BOARD})
            board_path = f"/boards/{board['id']}"
            board_settings = request(origin, board_path, "PATCH", {"settings": dict(zip(FIELDS, (True, 74, 84, 32)))})["settings"]
            initial_template = request(origin, "/default-board-config/versions", "POST", {
                "settings_payload": dict(zip(FIELDS, (True, 65, 77, 39))), "activate": True,
            })
            database, = home.rglob("pulse.db")
            if not database.resolve().is_relative_to(home):
                raise ValueError("The fixture database resolved outside its disposable home")
            assets = verify_served_assets(origin, manifest["files"], index)
            metadata = {"url": origin, "board_id": board["id"], "board_name": BOARD, "source_commit": commit,
                        "wheel": {"path": wheel.relative_to(ROOT).as_posix(), "wheel_sha256": report["wheel"]["sha256"]},
                        "installed_package_members": package_members, "identical_backend_members": len(shared),
                        "served_assets": len(assets), "initial_template": initial_template["id"],
                        "before": {"board": thresholds(board_settings),
                                   "template": thresholds(initial_template["settings_payload"])},
                        "original_stores_used": False}
            write(output / "ready.json", metadata)
            deadline = time.monotonic() + 540
            while not (output / "stop").exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.25)
            if not (output / "stop").exists():
                raise TimeoutError("The threshold browser replay did not signal completion")
            current_board = request(origin, board_path)["settings"]
            current_template = request(origin, ACTIVE_TEMPLATE)["active"]
            versions = request(origin, "/default-board-config/versions?scope=global")["versions"]
            prior, = [version for version in versions if version["id"] == initial_template["id"]]
            write(output / "readback.json", {
                "board": thresholds(current_board),
                "active_template": {"id": current_template["id"], "version": current_template["version"],
                                    "settings": thresholds(current_template["settings_payload"])},
                "prior_template": {"id": prior["id"], "version": prior["version"],
                                   "settings": thresholds(prior["settings_payload"])},
                "unrelated_board_settings_preserved": {k: v for k, v in current_board.items() if k not in FIELDS}
                                                      == {k: v for k, v in board_settings.items() if k not in FIELDS},
                "original_stores_used": False,
            })
        finally:
            stop(process)
    write(output / "server.json", metadata)


if __name__ == "__main__":
    main()
