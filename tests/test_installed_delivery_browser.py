"""Opt-in single-wheel SPA qualification over disposable native Delivery data."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.request
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from scripts.verify_lite_wheel import verify_installed_wheel
from test_global_discovery_recovery_installed_e2e import (
    _free_port, _isolated_runtime_environment, _run_checked, _stop_server,
)

@pytest.mark.e2e
def test_installed_spa_preserves_native_partial_delivery(tmp_path):
    required = ("PULSE_NATIVE_INSTALLED_PYTHON", "PULSE_LITE_WHEEL", "PULSE_NATIVE_DELIVERY_FIXTURE")
    if not all(os.environ.get(key) for key in required):
        pytest.skip("Set installed Python, the Lite wheel and the native Delivery fixture paths")
    python = Path(os.environ[required[0]]).resolve()
    wheel = Path(os.environ[required[1]]).resolve()
    source = Path(os.environ[required[2]]).resolve()
    assert (source / "native-context.json").is_file()
    assert (source / "partial-proof/receipt.key").is_file()
    root = Path(__file__).resolve().parents[1]
    provenance = verify_installed_wheel(wheel, root, python)
    fixture_db = source / "candidates.sqlite"
    fixture_sha256 = hashlib.sha256(fixture_db.read_bytes()).hexdigest()
    data = tmp_path / "runtime"
    env = _isolated_runtime_environment(data)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               KG_EMBEDDING_MODE="stub", KG_EMBEDDING_DIM="384",
               OKTO_PULSE_SKIP_DEMO_SEED="1", OKTO_PULSE_TERMS_ACCEPTED="1",
               OKTO_PULSE_NO_BANNER="1", OKTO_PULSE_METRICS_BEACON_STARTUP_DELAY_SECONDS="600",
               PYTHONUNBUFFERED="1", NO_PROXY="127.0.0.1,localhost")
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PUBLIC_HOST", "PUBLIC_API_PORT",
                "PUBLIC_MCP_PORT", "HOST", "MCP_HOST", "MCP_TRACE_DIR", "MCP_TRACE_ENABLED"):
        env.pop(key, None)
    cli = [str(python), "-I", "-m", "pulse_lite.cli"]
    initialized = _run_checked(cli + ["init", "--home", str(data)],
                               cwd=tmp_path, env=env, timeout=240)
    (tmp_path / "init.log").write_text(initialized.stdout + initialized.stderr, encoding="utf-8")
    # Initialize the new Lite home before loading the same-format test snapshot.
    database = data / "data/pulse.db"
    assert database.is_file()
    with closing(sqlite3.connect(fixture_db.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(database)) as copied, copied:
            original.backup(copied)
            # Local UI identity owns the disposable Board; proof authors untouched.
            copied.execute("UPDATE boards SET owner_id='local-user' WHERE id='board'")
            previous_records = dict(copied.execute("SELECT id, payload FROM card_delivery_evidence_records").fetchall())
    shutil.copytree(source / "partial-proof", data / "evidence")
    api_port, mcp_port = _free_port(), _free_port()
    assert api_port != mcp_port
    env.update(OKTO_PULSE_PORT=str(api_port), OKTO_PULSE_MCP_PORT=str(mcp_port))
    log = tmp_path / "server.log"
    with log.open("x", encoding="utf-8") as stream:
        process = subprocess.Popen(cli + ["serve", "--home", str(data), "--api-port", str(api_port),
                                         "--mcp-port", str(mcp_port), "--accept-terms"],
            cwd=tmp_path, env=env, stdout=stream, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        server = SimpleNamespace(process=process)
        try:
            deadline = time.monotonic() + 180
            while True:
                assert process.poll() is None, log.read_text(encoding="utf-8")[-8000:]
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{api_port}/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    pass
                assert time.monotonic() < deadline, log.read_text(encoding="utf-8")[-8000:]
                time.sleep(0.25)
            origin = f"http://127.0.0.1:{api_port}"
            with urllib.request.urlopen(origin + "/", timeout=10) as response:
                html = response.read()
            with ZipFile(wheel) as archive:
                index = archive.read("pulse_lite/frontend_dist/index.html")
                index = index.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                assert html == index.replace(b"</head>", b'  <script src="/config.js"></script>\n</head>')
                entrypoint = re.search(rb'src="(/assets/[^"]+\.js)"', index)
                assert entrypoint is not None
                asset = entrypoint[1].decode("ascii")
                with urllib.request.urlopen(origin + asset, timeout=10) as response:
                    javascript = response.read()
                assert javascript == archive.read("pulse_lite/frontend_dist" + asset)
            # Coverage takes one snapshot when opened. Let the restored fixture's
            # first native generation finish before asserting its browser metrics.
            readiness_url = origin + "/api/v1/boards/board/specs/spec/delivery-readiness-projection?unit_limit=250"
            deadline = time.monotonic() + 90
            while True:
                with urllib.request.urlopen(readiness_url, timeout=10) as response:
                    projection = json.load(response)["projection"]
                if projection["freshness"] == "current":
                    break
                assert process.poll() is None and time.monotonic() < deadline, projection
                time.sleep(0.25)
            browser_env = dict(env, CI="1", PULSE_INSTALLED_DELIVERY_TEST="1", E2E_BASE_URL=origin,
                               PLAYWRIGHT_JUNIT_OUTPUT_FILE=str(tmp_path / "browser.xml"))
            result = subprocess.run(
                ["node", "node_modules/@playwright/test/cli.js", "test",
                 "--config=playwright.installed-delivery.config.ts", "--reporter=list,junit",
                 "--output=" + str(tmp_path / "browser")],
                cwd=root / "frontend", env=browser_env, capture_output=True, timeout=120)
            (tmp_path / "browser.log").write_bytes(result.stdout + result.stderr)
            assert result.returncode == 0, (result.stdout + result.stderr).decode("utf-8", errors="replace")
            with closing(sqlite3.connect(database)) as persisted:
                rows = persisted.execute("SELECT id,payload,actor_id,actor_kind,kind,card_id FROM card_delivery_evidence_records").fetchall()
            assert {row[0]: row[1] for row in rows if row[0] in previous_records} == previous_records
            added = [row for row in rows if row[0] not in previous_records]
            assert len(added) == 1
            assert added[0][2:] == ("local-user", "human", "test", "test-card")
            assert hashlib.sha256(fixture_db.read_bytes()).hexdigest() == fixture_sha256
            (tmp_path / "installed-browser-result.json").write_text(json.dumps({
                "wheel_provenance": provenance,
                "served_index_sha256": hashlib.sha256(html).hexdigest(),
                "served_entrypoint_matches_wheel": True,
                "served_entrypoint_sha256": hashlib.sha256(javascript).hexdigest(),
                "fixture_sha256": fixture_sha256, "browser_returncode": result.returncode,
                "prior_records_preserved": len(previous_records), "new_records": len(added),
                "recorded_id": added[0][0], "recorded_actor": added[0][2],
                "embedding": "deterministic stub; graph semantics not under test",
            }, indent=2), encoding="utf-8")
        finally:
            _stop_server(server)
