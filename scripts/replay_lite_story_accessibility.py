"""Start an installed historical Lite build with a disposable Story fixture."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

from replay_lite_stage_creation import OPENER, ROOT, create, port, stop, wait_for_api, write


PREFIX = "pulse_lite/frontend_dist/"
CONTRACT = PREFIX + "pulse-frontend-contract.json"
BOARD = "Story keyboard fixture"


def verify_installation(wheel, installed, commit):
    manifest = json.loads(subprocess.check_output(
        ["git", "-C", str(ROOT), "show", f"{commit}:src/{CONTRACT}"]
    ))
    with ZipFile(wheel) as archive:
        files = [name for name in archive.namelist()
                 if name.startswith(("core/", "pulse_lite/")) and not name.endswith("/")]
        if not files or any(archive.read(name) != (installed / name).read_bytes() for name in files):
            raise ValueError("Installed files differ from the historical wheel")
        if json.loads(archive.read(CONTRACT)) != manifest:
            raise ValueError("The wheel's frontend manifest differs from the selected source commit")
        for entry in manifest["files"]:
            content = archive.read(PREFIX + entry["path"])
            if len(content) != entry["size"] or sha256(content).hexdigest() != entry["sha256"]:
                raise ValueError(f"Wheel asset differs from its source manifest: {entry['path']}")
        index = archive.read(PREFIX + "index.html")
    return manifest, len(files), index


def verify_served_assets(origin, entries, index):
    results = {}
    for entry in entries:
        path = "/" if entry["path"] == "index.html" else "/" + entry["path"]
        with OPENER.open(origin + path, timeout=30) as response:
            content = response.read()
        digest = sha256(content).hexdigest()
        expected_size, expected_digest = entry["size"], entry["sha256"]
        if path == "/":
            # The installed SPA route injects one runtime configuration script.
            rendered = index.replace(b"</head>", b'  <script src="/config.js"></script>\n</head>')
            expected_size, expected_digest = len(rendered), sha256(rendered).hexdigest()
        if (response.status, len(content), digest) != (200, expected_size, expected_digest):
            raise ValueError(f"Served asset differs from the installed wheel: {path}")
        results[entry["path"]] = {"size": len(content), "sha256": digest}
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
    report = json.loads((ROOT / "inventory/r5-story-form-accessibility-verification.json").read_bytes())
    commit = report["preceding_checkout"] if args.edition == "control" else report["source_commit"]
    wheel = ROOT / "dist" / "story-accessibility" / args.edition / "okto_pulse_lite-0.4.3-py3-none-any.whl"
    manifest, package_members, index = verify_installation(wheel, installed, commit)
    proof = {"path": wheel.relative_to(ROOT).as_posix(), "sha256": sha256(wheel.read_bytes()).hexdigest()}
    env = os.environ.copy()
    for key in (
        "API_KEY", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PYTHONHOME", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
        "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_API_KEY", "DEEPLINK_URL",
    ):
        env.pop(key, None)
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
    log_path = output / "server.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0)
        try:
            wait_for_api(process, OPENER, origin, log_path, startup_timeout=240)
            board = create(origin, "/boards", {"name": BOARD})
            create(origin, f"/boards/{board['id']}/topics", {"name": "Fixture topic"})
            database, = home.rglob("pulse.db")
            if not database.resolve().is_relative_to(home):
                raise ValueError("Story fixture database is outside its disposable data directory")
            metadata = {"url": origin, "edition": args.edition, "wheel": proof, "source_commit": commit,
                        "installed_package_members": package_members, "original_stores_used": False}
            write(output / "ready.json", metadata)
            if args.edition == "fixed":
                served = verify_served_assets(origin, manifest["files"], index)
                write(output / "assets.json", {"wheel": proof, "served_files": served})
            deadline = time.monotonic() + 540
            while not (output / "stop").exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.25)
            if not (output / "stop").exists():
                raise TimeoutError("Story browser replay did not signal completion")
        finally:
            stop(process)
    write(output / "server.json", metadata)


if __name__ == "__main__":
    main()
