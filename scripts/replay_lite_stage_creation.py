"""Serve the installed stage-creation fixture on loopback for the browser replay."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import sysconfig
import time
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

from smoke_lite_wheel import port, wait_for_api


ROOT = Path(__file__).resolve().parents[1]
BOARD = "Stage creation fixture"
OPENER = build_opener(ProxyHandler({}))


def read(name):
    return json.loads((ROOT / "inventory" / name).read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def verify_wheels(edition):
    if edition == "baseline":
        proofs = read("r5-stage-creation-visual-pair.json")["tagged_wheels"]
        folder = ROOT / "dist" / "baseline"
        package_prefixes = ("okto_pulse/",)
    else:
        proofs = {"lite": read("r5-scope-progress-pagination-keyboard.json")["wheel"]}
        folder = ROOT / "dist"
        package_prefixes = ("core/", "pulse_lite/")
    site = Path(sysconfig.get_path("purelib"))
    wheels = {}
    for name, proof in proofs.items():
        wheel = folder / Path(proof["path"]).name
        with wheel.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != proof["sha256"]:
                raise ValueError(f"Unexpected archive for {name}")
        with ZipFile(wheel) as archive:
            members = [member for member in archive.namelist()
                       if member.startswith(package_prefixes) and not member.endswith("/")]
            if not members or any((site / member).read_bytes() != archive.read(member) for member in members):
                raise ValueError(f"Installed {name} files differ from the wheel")
        wheels[name] = {"path": wheel.relative_to(ROOT).as_posix(), "sha256": proof["sha256"], "members": len(members)}
    return wheels


def create(origin, path, body):
    request = Request(origin + "/api/v1" + path, json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with OPENER.open(request, timeout=120) as response:
        if response.status != 201:
            raise ValueError(f"Fixture creation returned HTTP {response.status} for {path}")
        return json.load(response)


def stop(process):
    if process.poll() is not None:
        raise RuntimeError(f"Fixture server stopped unexpectedly with exit code {process.returncode}")
    if sys.platform == "win32":
        process.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        process.terminate()
    process.wait(timeout=45)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("baseline", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--first-access", action="store_true", help="Leave Terms acceptance unset in the disposable home.")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    home = output / "home"
    wheels = verify_wheels(args.edition)
    env = {name: value for name, value in os.environ.items() if name.upper() not in {
        "API_KEY", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONHOME", "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
        "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_API_KEY", "OKTO_PULSE_TERMS_ACCEPTED", "DEEPLINK_URL",
    }}
    env.update(DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home), HOST="127.0.0.1", MCP_HOST="127.0.0.1",
               KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false", OKTO_PULSE_SKIP_DEMO_SEED="1",
               OKTO_PULSE_NO_BANNER="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8")
    baseline = args.edition == "baseline"
    module = "okto_pulse.community.cli" if baseline else "pulse_lite.cli"
    command = [sys.executable, "-I", "-B", "-u", "-c", f"from {module} import main; main()"]
    if baseline:
        with (output / "init.log").open("wb") as log:
            subprocess.run([*command, "init"], cwd=output, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=240, check=True)
    api_port, mcp_port = port(), port()
    while api_port == mcp_port:
        mcp_port = port()
    origin = f"http://127.0.0.1:{api_port}"
    home_args = [] if baseline else ["--home", str(home)]
    command.extend(("serve", *home_args, "--api-port", str(api_port), "--mcp-port", str(mcp_port)))
    if not args.first_access:
        command.append("--accept-terms")
    logfile = output / "server.log"
    with logfile.open("wb") as log:
        process = subprocess.Popen(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0)
        try:
            wait_for_api(process, OPENER, origin, logfile, startup_timeout=240)
            metadata = {"url": origin, "edition": args.edition, "wheels": wheels, "original_stores_used": False}
            if not args.first_access:
                board = create(origin, "/boards", {"name": BOARD})
                path = f"/boards/{board['id']}"
                create(origin, path + "/topics", {"name": "Fixture topic"})
                create(origin, path + "/ideations", {"title": "Fixture idea", "description": "Disposable idea."})
                metadata.update(board_id=board["id"], board_name=BOARD)
            database, = home.rglob("pulse.db")
            if not database.resolve().is_relative_to(home):
                raise ValueError("Fixture database is outside its disposable data directory")
            if args.first_access and any(home.rglob(".terms-accepted.json")):
                raise ValueError("First access requires an unaccepted fixture")
            write(output / "ready.json", metadata)
            deadline = time.monotonic() + 540
            while not (output / "stop").exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.25)
            if not (output / "stop").exists():
                raise TimeoutError("Browser replay did not signal completion")
        finally:
            stop(process)
    if args.first_access:
        metadata["persisted_acceptance_files"] = sum(1 for _ in home.rglob(".terms-accepted.json"))
        if metadata["persisted_acceptance_files"]:
            raise ValueError("First-access replay unexpectedly persisted acceptance")
    write(output / "server.json", metadata)


if __name__ == "__main__":
    main()
