"""Serve isolated historical import fixtures and verify persistence after restart."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from replay_lite_stage_creation import OPENER, ROOT, create, port, stop, wait_for_api, write
from replay_lite_story_accessibility import verify_installation, verify_served_assets


WIDTHS = (1440, 390)
BOARD = "Excalidraw keyboard fixture"


@contextmanager
def serve(output, home, installed, phase):
    env = {key: value for key, value in os.environ.items() if key.upper() not in {
        "API_KEY", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PYTHONHOME", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
        "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_API_KEY", "DEEPLINK_URL",
    }}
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
        "import pulse_lite.cli as cli; assert Path(cli.__file__).resolve().is_relative_to(target); cli.main()"
    )
    command = [sys.executable, "-I", "-B", "-u", "-c", startup, "serve", "--home", str(home),
               "--api-port", str(api), "--mcp-port", str(mcp), "--accept-terms"]
    log_path = output / f"server-{phase}.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0)
        try:
            wait_for_api(process, OPENER, origin, log_path, startup_timeout=240)
            yield origin, process
        finally:
            stop(process)


def read(origin, path):
    with OPENER.open(origin + "/api/v1" + path, timeout=30) as response:
        return json.load(response)


def read_imports(origin, specs, fixed):
    results = {}
    for width, spec_id in specs.items():
        designs = read(origin, f"/specs/{spec_id}/architecture")
        if not fixed:
            if designs:
                raise ValueError("The control import unexpectedly changed the Spec")
            continue
        summary, = designs
        design = read(origin, f"/architecture/{summary['id']}")
        diagram, = design["diagrams"]
        payload = read(origin, f"/architecture/{design['id']}/diagrams/{diagram['id']}/payload")
        shape, = payload["payload"]["elements"]
        title = f"Imported by keyboard at {width}"
        if (diagram["title"], diagram["format"], diagram["diagram_type"], shape["id"]) != (
            title, "excalidraw_json", "container", "keyboard-shape",
        ):
            raise ValueError(f"Import differs from the keyboard input at {width}px")
        results[width] = {"design_id": design["id"], "version": design["version"], "diagram": diagram, "payload": payload}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("control", "fixed"), required=True)
    parser.add_argument("--installed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    home = output / "home"
    installed = args.installed.resolve()
    report = json.loads((ROOT / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
    story = json.loads((ROOT / "inventory/r5-story-form-accessibility-verification.json").read_bytes())
    fixed = args.edition == "fixed"
    commit = report["source_commit"] if fixed else story["source_commit"]
    wheel = ROOT / ("dist/excalidraw-import/okto_pulse_lite-0.4.3-py3-none-any.whl" if fixed else story["rebuilt_wheels"]["fixed"]["path"])
    manifest, package_members, index = verify_installation(wheel, installed, commit)
    proof = {"path": wheel.relative_to(ROOT).as_posix(), "sha256": sha256(wheel.read_bytes()).hexdigest()}
    with serve(output, home, installed, 1) as (origin, process):
        board = create(origin, "/boards", {"name": BOARD})
        specs = {width: create(origin, f"/boards/{board['id']}/specs", {
            "title": f"Import keyboard at {width}", "delivery_context": "greenfield",
        })["id"] for width in WIDTHS}
        database, = home.rglob("pulse.db")
        if not database.resolve().is_relative_to(home):
            raise ValueError("Excalidraw fixture database is outside its disposable store")
        if fixed:
            write(output / "assets.json", {"wheel": proof, "served_files": verify_served_assets(origin, manifest["files"], index)})
        metadata = {"url": origin, "edition": args.edition, "wheel": proof, "source_commit": commit,
                    "installed_package_members": package_members, "original_stores_used": False}
        write(output / "ready.json", metadata)
        deadline = time.monotonic() + 540
        while not (output / "stop").exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.25)
        if not (output / "stop").exists():
            raise TimeoutError("Excalidraw browser replay did not signal completion")
        before = read_imports(origin, specs, fixed)
    if fixed:
        with serve(output, home, installed, 2) as (origin, _):
            if before != read_imports(origin, specs, True):
                raise ValueError("A native Excalidraw import differs after restart")
    write(output / "server.json", {**metadata, "restart_readbacks": len(before)})


if __name__ == "__main__":
    main()
