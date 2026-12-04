"""Verify native lineage in the pinned Community runtime and an installed Lite wheel."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import signal
import subprocess
from urllib.request import ProxyHandler, build_opener

from smoke_lite_wheel import port, wait_for_api


ROOT = Path(__file__).resolve().parents[1]
COMMUNITY_PIN = "d2bfa4d235dfc4e522fcb94588fe9640c2795cad"
CORE_PIN = "58d9f64b18e46951eb86aecd2df38d7c6c5a99f5"


def pinned_source(path: Path, sha: str) -> str:
    head = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if head != sha:
        raise ValueError(f"Expected {sha} at {path}, found {head}")
    status = subprocess.check_output(
        ["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no"], text=True,
    )
    if status:
        raise ValueError(f"Expected an unmodified tag checkout at {path}")
    return str((path / "src").resolve(strict=True))


def verify(python: Path, work: Path, node: str, sources: list[str]) -> None:
    work.mkdir()
    home = work / "home"
    environment = os.environ.copy()
    for key in (
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "PYTHONPATH",
        "HOST", "MCP_HOST", "PORT", "MCP_PORT", "PUBLIC_HOST", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT",
        "OKTO_PULSE_DATA_HOME", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR",
    ):
        environment.pop(key, None)
    environment.update(
        DATA_DIR=str(home), HOST="127.0.0.1", MCP_HOST="127.0.0.1",
        KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false", OKTO_PULSE_NO_BANNER="1",
    )
    python = python.resolve(strict=True)
    package = "okto_pulse.community" if sources else "pulse_lite"
    cli = [
        str(python), "-I", "-u", "-c",
        f"import runpy, sys; sys.path[:0] = {sources!r}; runpy.run_module('{package}.cli', run_name='__main__')",
    ]
    home_args = [] if sources else ["--home", str(home)]
    with (work / "init.log").open("wb") as log:
        subprocess.run([*cli, "init", *home_args], cwd=work, env=environment,
                       stdout=log, stderr=subprocess.STDOUT, timeout=180, check=True)
    seed_script = ROOT / "scripts" / "seed_lineage_fixture.py"
    seed = [
        str(python), "-I", "-c",
        f"import runpy, sys; sys.path[:0] = {sources!r}; runpy.run_path({str(seed_script)!r}, run_name='__main__')",
        "--home", str(home),
    ]
    if sources:
        seed.append("--baseline")
    subprocess.run(seed, cwd=work, env=environment, capture_output=True, timeout=90, check=True)
    api_port, mcp_port = port(), port()
    while mcp_port == api_port:
        mcp_port = port()
    root = f"http://127.0.0.1:{api_port}"
    process_group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    log_path = work / "server.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [*cli, "serve", *home_args, "--api-port", str(api_port), "--mcp-port", str(mcp_port), "--accept-terms"],
            cwd=work, env=environment, stdout=log, stderr=subprocess.STDOUT, **process_group,
        )
        try:
            wait_for_api(process, build_opener(ProxyHandler({})), root, log_path, 150)
            snapshot_args = {"cwd": work, "env": environment, "timeout": 30}
            before = subprocess.check_output([*seed, "--snapshot"], **snapshot_args)
            frontend = ROOT / "frontend"
            browser_env = {
                **os.environ, "E2E_BASE_URL": root, "PULSE_INSTALLED_LINEAGE_TEST": "1",
                "PULSE_INSTALLED_LINEAGE_NESTED_TEST": "0" if sources else "1",
                "PULSE_INSTALLED_LINEAGE_RESPONSIVE_TEST": "0" if sources else "1",
            }
            browser_env.pop("CI", None)
            subprocess.run([
                node, str(frontend / "node_modules/@playwright/test/cli.js"), "test", "installed-lineage.spec.ts",
                "--project=chromium", "--workers=1", f"--output={work / 'browser'}",
            ], cwd=frontend, env=browser_env, timeout=180, check=True)
            after = subprocess.check_output([*seed, "--snapshot"], **snapshot_args)
            if before != after:
                raise AssertionError("The lineage browser flow changed graph source rows")
            print(f"{work.name}: all five SQLite graph source tables unchanged", flush=True)
        finally:
            if process.poll() is None:
                process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=15)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-community", required=True, type=Path)
    parser.add_argument("--baseline-core", required=True, type=Path)
    parser.add_argument("--baseline-python", required=True, type=Path)
    parser.add_argument("--candidate-python", required=True, type=Path)
    parser.add_argument("--workdir", required=True, type=Path, help="New directory for the disposable stores and captures")
    args = parser.parse_args()
    node = shutil.which("node")
    if not node:
        parser.error("Install the frontend's test dependencies and make Node available")
    sources = [pinned_source(args.baseline_community, COMMUNITY_PIN), pinned_source(args.baseline_core, CORE_PIN)]
    work = args.workdir.resolve()
    work.mkdir()
    verify(args.baseline_python, work / "baseline", node, sources)
    verify(args.candidate_python, work / "lite", node, [])


if __name__ == "__main__":
    main()
