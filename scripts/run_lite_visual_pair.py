"""Capture the tagged server and installed Lite wheel on separate fresh stores."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import signal
import subprocess
from urllib.request import ProxyHandler, build_opener

from smoke_lite_wheel import port, wait_for_api


def run_server(repo: Path, work: Path, screenshots: Path, python: Path, *, baseline: bool) -> None:
    label = "baseline" if baseline else "candidate"
    home = work / label
    home.mkdir()
    screenshots.mkdir(parents=True)
    api_port, mcp_port = port(), port()
    while api_port == mcp_port:
        mcp_port = port()
    base = f"http://127.0.0.1:{api_port}"
    env = os.environ.copy()
    for key in (
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST",
        "MCP_TRACE_ENABLED", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR",
    ):
        env.pop(key, None)
    env.update(HOST="127.0.0.1", MCP_HOST="127.0.0.1", KG_EMBEDDING_MODE="stub",
               KG_CLEANUP_ENABLED="false", OKTO_PULSE_NO_BANNER="1", PYTHONIOENCODING="utf-8")
    command = [str(python), "-I", "-u"]
    if baseline:
        data = home / "data"
        data.mkdir()
        env.update(DATA_DIR=str(data), DATABASE_URL=f"sqlite+aiosqlite:///{(data / 'pulse.db').as_posix()}",
                   KG_BASE_DIR=str(home / "kg"), UPLOAD_DIR=str(home / "uploads"), METRICS_DIR=str(home / "metrics"))
        command.extend(("-c", "from okto_pulse.community.cli import main; main()"))
        # The tagged CLI prepares the Board graph in init. Lite does it in serve.
        with (work / "baseline-init.log").open("wb") as log:
            subprocess.run([*command, "init"], cwd=home, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=180, check=True)
    else:
        command.extend(("-m", "pulse_lite.cli"))
    command.extend(("serve", "--api-port", str(api_port), "--mcp-port", str(mcp_port), "--accept-terms"))
    if not baseline:
        command.extend(("--home", str(home / "lite-home")))
    process_group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    server_log = work / f"{label}-server.log"
    with server_log.open("wb") as log:
        process = subprocess.Popen(command, cwd=home, env=env, stdout=log, stderr=subprocess.STDOUT, **process_group)
        try:
            wait_for_api(process, build_opener(ProxyHandler({})), base, server_log, 125)
            frontend = repo / "frontend"
            browser_env = os.environ.copy()
            browser_env.pop("CI", None)
            browser_env.update(
                E2E_BASE_URL=base, PULSE_R5_SCREENSHOTS=str(screenshots),
                PULSE_R5_EXPECT_LITE_HELP="0" if baseline else "1",
            )
            node = shutil.which("node")
            if node is None:
                raise RuntimeError("Node is required to run the browser tests")
            tests = [node, str(frontend / "node_modules/@playwright/test/cli.js"), "test", "r5-preservation.spec.ts",
                     "--project=visual-regression", "--workers=1", f"--output={work / f'{label}-reports'}"]
            test_log = work / f"{label}-playwright.log"
            with test_log.open("wb") as output:
                result = subprocess.run(tests, cwd=frontend, env=browser_env,
                                        stdout=output, stderr=subprocess.STDOUT, timeout=270)
            print(f"{label} Playwright exit code {result.returncode}. Report at {test_log}", flush=True)
            result.check_returncode()
        finally:
            if process.poll() is None:
                process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                try:
                    process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise RuntimeError(f"{label} server did not shut down gracefully")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-python", type=Path, required=True)
    parser.add_argument("--candidate-python", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--baseline-captures", type=Path, required=True)
    parser.add_argument("--candidate-captures", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir()
    repo = Path(__file__).resolve().parents[1]
    run_server(repo, work, args.baseline_captures.resolve(), args.baseline_python.resolve(strict=True), baseline=True)
    run_server(repo, work, args.candidate_captures.resolve(), args.candidate_python.resolve(strict=True), baseline=False)


if __name__ == "__main__":
    main()
