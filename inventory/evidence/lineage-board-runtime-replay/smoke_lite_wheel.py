"""Exercise an installed wheel from a new directory outside the source tree."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from compare_lite_transplant_runtime import mcp, origin
from verify_lite_wheel import verify_installed_wheel


def port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def read(path: Path) -> str:
    return re.sub(r"dash_[a-zA-Z0-9]+", "[local test key]", path.read_text(encoding="utf-8", errors="replace"))


def wait_for_api(process: subprocess.Popen, opener, url: str, log: Path, startup_timeout: float) -> None:
    deadline = time.monotonic() + startup_timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Installed application exited:\n{read(log)}")
        try:
            with opener.open(url + "/health", timeout=2) as response:
                if json.load(response)["status"] == "healthy":
                    return
        except (OSError, URLError):
            time.sleep(0.5)
    raise TimeoutError(f"Installed server did not become healthy:\n{read(log)}")


def verify_registry(registry: dict) -> None:
    root = Path(__file__).resolve().parents[1]
    contracts = root / "contracts" / "migration"
    expected_tools = {path.name.removesuffix(".input.schema.json") for path in contracts.glob("*.input.schema.json")}
    manifest = json.loads((root / "src/pulse_lite/resources/lite/manifest.json").read_text(encoding="utf-8"))
    expected_resources = {entry["uri"] for entry in manifest["resources"]}
    assert len(registry["tools"]) == len(expected_tools) == 19
    assert len(registry["resources"]) == len(expected_resources) == 8
    assert {entry["name"] for entry in registry["tools"]} == expected_tools
    assert {entry["uri"] for entry in registry["resources"]} == expected_resources
    for tool in registry["tools"]:
        name = tool["name"]
        for field, direction in (("inputSchema", "input"), ("outputSchema", "output")):
            path = contracts / f"{name}.{direction}.schema.json"
            assert tool[field] == json.loads(path.read_text(encoding="utf-8")), path.name


def smoke_live(api_origin: str, mcp_origin: str, version: str, key: str) -> dict:
    api, mcp_url = origin(api_origin), origin(mcp_origin) + "/mcp"
    opener = build_opener(ProxyHandler({}))
    with opener.open(api + "/health", timeout=10) as response:
        assert json.load(response)["status"] == "healthy"
    with opener.open(api, timeout=10) as response:
        assert b"Okto Pulse" in response.read(), "Packaged SPA was not served"
    with opener.open(api + "/api/v1/boards", timeout=10) as response:
        board, = json.load(response)
    registry = mcp(opener, mcp_url, api_key=key, probe_board_id=board["id"])
    assert registry["server"]["version"] == version, registry["server"]
    verify_registry(registry)
    return {
        "version": version,
        "ui_rest_health_verified": True,
        "authenticated_project_read": registry["authenticated_project_read"],
        "tools": len(registry["tools"]),
        "resources": len(registry["resources"]),
    }


def activate_board_graph(opener, url: str, board_id: str) -> None:
    activation = Request(f"{url}/api/v1/boards/{board_id}/runtime/activate", method="POST")
    # Match the Board UI's bounded retry schedule for explicit pre-work contention.
    for delay in (1, 2, 4, None):
        try:
            with opener.open(activation, timeout=30) as response:
                assert json.load(response) == {"board_id": board_id, "state": "ready"}
            return
        except HTTPError as error:
            with error:
                if error.code != 503 or delay is None or error.headers.get("Retry-After") != "1":
                    raise
                try:
                    payload = json.load(error)
                except ValueError:
                    raise error from None
                detail = payload.get("detail") if isinstance(payload, dict) else None
                if (not isinstance(detail, dict) or detail.get("code") != "board_runtime_busy"
                        or detail.get("retryable") is not True):
                    raise
        time.sleep(delay)


def smoke(python: Path, workdir: Path, startup_timeout: float) -> dict:
    scripts = python.parent
    executable = scripts / ("pulse-lite.exe" if os.name == "nt" else "pulse-lite")
    environment = os.environ.copy()
    for key in (
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
        "PYTHONPATH", "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT",
        "PUBLIC_HOST", "HOST", "MCP_HOST", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR",
    ):
        environment.pop(key, None)
    environment.update(
        PATH=os.defpath,
        KG_EMBEDDING_MODE="stub",
        KG_CLEANUP_ENABLED="false",
        OKTO_PULSE_NO_BANNER="1",
        PYTHONIOENCODING="utf-8",
    )
    workdir.mkdir(parents=True, exist_ok=False)

    def cli(*arguments: str, expect: int = 0) -> str:
        result = subprocess.run(
            [str(executable), *arguments], cwd=workdir, env=environment, capture_output=True,
            text=True, encoding="utf-8", timeout=120,
        )
        if result.returncode != expect:
            detail = re.sub(r"dash_[a-zA-Z0-9]+", "[local test key]", result.stderr)
            raise RuntimeError(f"{arguments[0]} exited with {result.returncode}:\n{detail}")
        return result.stderr if expect else result.stdout

    home = workdir / "serve-home"
    backups = workdir / "backups"
    backups.mkdir()
    opener = build_opener(ProxyHandler({}))
    credential: str | None = None
    starter_board_id: str | None = None

    def require_ready_graph(url: str, board_id: str) -> None:
        activate_board_graph(opener, url, board_id)
        with opener.open(f"{url}/api/v1/kg/boards/{board_id}/graph", timeout=20) as response:
            graph = json.load(response)
            assert graph["nodes"] == [] and graph["edges"] == []

    def serve(attempt: int, selected_home: Path = home) -> dict:
        nonlocal credential, starter_board_id
        api_port, mcp_port = port(), port()
        while api_port == mcp_port:
            mcp_port = port()
        url = f"http://127.0.0.1:{api_port}"
        log = workdir / f"serve-{attempt}.log"
        args = [
            str(python), "-I", "-u", "-m", "pulse_lite.cli", "serve", "--home", str(selected_home),
            "--api-port", str(api_port), "--mcp-port", str(mcp_port), "--accept-terms",
        ]
        kwargs = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt" else {"start_new_session": True}
        )
        with log.open("wb") as output:
            process = subprocess.Popen(args, cwd=workdir, env=environment, stdout=output,
                                       stderr=subprocess.STDOUT, **kwargs)
            try:
                wait_for_api(process, opener, url, log, startup_timeout)
                with opener.open(url, timeout=10) as response:
                    html = response.read()
                assert b"Okto Pulse" in html, "Packaged SPA was not served"
                with opener.open(url + "/api/v1/boards", timeout=10) as response:
                    board_ids = sorted(board["id"] for board in json.load(response))
                if starter_board_id is None:
                    starter_board_id, = board_ids
                assert starter_board_id in board_ids
                require_ready_graph(url, starter_board_id)
                assert (selected_home / "global" / "graph_backend_binding.json").is_file()
                if attempt == 1:
                    create_board = Request(
                        url + "/api/v1/boards", b'{"name":"Disposable cold-start Board"}',
                        {"Content-Type": "application/json"}, method="POST",
                    )
                    with opener.open(create_board, timeout=30) as response:
                        assert response.status == 201
                        disposable_board_id = json.load(response)["id"]
                    delete_board = Request(f"{url}/api/v1/boards/{disposable_board_id}", method="DELETE")
                    with opener.open(delete_board, timeout=30) as response:
                        assert response.status == 204 and response.read() == b""
                    try:
                        with opener.open(delete_board, timeout=30) as response:
                            raise AssertionError(f"Deleted Board returned HTTP {response.status}")
                    except HTTPError as error:
                        with error:
                            assert error.code == 404
                            assert json.load(error) == {"detail": "Board not found"}
                    database = selected_home / "data" / "pulse.db"
                    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
                        assert db.execute(
                            "SELECT board_id FROM kg_board_erasure_jobs WHERE board_id = ?",
                            (disposable_board_id,),
                        ).fetchone() is None
                if credential is None:
                    legacy_flags = {
                        "board": {"read": False, "admin": {"create": False}},
                        "topic": {"entity": {"create": False}},
                    }
                    with opener.open(url + "/api/v1/agents", timeout=10) as response:
                        for existing_agent in json.load(response):
                            patch = Request(
                                f"{url}/api/v1/agents/{existing_agent['id']}",
                                json.dumps({"permission_flags": legacy_flags}).encode("utf-8"),
                                {"Content-Type": "application/json"}, method="PATCH",
                            )
                            with opener.open(patch, timeout=10) as updated:
                                assert json.load(updated)["permission_flags"] == legacy_flags
                    enrollment = Request(
                        url + "/api/v1/agents", json.dumps({
                            "name": "Disposable MCP smoke", "permission_flags": legacy_flags,
                        }).encode("utf-8"),
                        {"Content-Type": "application/json"}, method="POST",
                    )
                    with opener.open(enrollment, timeout=10) as response:
                        agent = json.load(response)
                    assert agent["agent"]["permission_flags"] == legacy_flags
                    grant = Request(f"{url}/api/v1/agents/{agent['agent']['id']}/boards/{starter_board_id}", method="POST")
                    with opener.open(grant, timeout=10) as response:
                        assert response.status == 201
                    credential = agent["reveal_once_secret"]
                    topic = Request(
                        f"{url}/api/v1/boards/{starter_board_id}/topics", b'{"name":"Local operator smoke"}',
                        {"Content-Type": "application/json"}, method="POST",
                    )
                    with opener.open(topic, timeout=10) as response:
                        assert response.status == 201
                with opener.open(url + f"/api/v1/me/permissions?board_id={starter_board_id}", timeout=10) as response:
                    permissions = json.load(response)
                    assert permissions["preset_name"] is None
                    assert permissions["flags"]["board"]["read"] is True
                    assert permissions["flags"]["topic"]["entity"]["create"] is True
                with opener.open(f"{url}/api/v1/boards/{starter_board_id}/topics", timeout=10) as response:
                    assert "Local operator smoke" in {topic["name"] for topic in json.load(response)}
                registry = mcp(
                    opener, f"http://127.0.0.1:{mcp_port}/mcp", api_key=credential,
                    probe_board_id=starter_board_id, probe_project_create=True,
                )
                project_id = registry["created_project_id"]
                require_ready_graph(url, project_id)
                with opener.open(url + "/api/v1/boards", timeout=10) as response:
                    board_ids = sorted(board["id"] for board in json.load(response))
                assert board_ids == sorted([starter_board_id, project_id])
                verify_registry(registry)
                if attempt == 1:
                    refused = cli(
                        "storage", "backup", "--home", str(selected_home), "--output", str(backups),
                        "--snapshot-id", "active", "--full", expect=2,
                    )
                    assert "offline recovery" in refused
                    assert not (backups / "active").exists()
                return {
                    "boards": board_ids, "html_sha256": hashlib.sha256(html).hexdigest(),
                    "tools": len(registry["tools"]), "resources": len(registry["resources"]),
                    "authenticated_project_read": registry["authenticated_project_read"],
                    "board_graph_ready": True,
                    "created_project_id": project_id,
                    "created_project_graph_ready": True,
                    "local_operator_topic_persisted": True,
                }
            finally:
                if process.poll() is None:
                    process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                    try:
                        process.wait(timeout=45)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                        raise RuntimeError("Installed app did not shut down gracefully")

    version = cli("--version").strip()
    first, second = serve(1), serve(2)
    assert first == second, "Restart changed board identity or distribution payload"
    assert (home / ".pulse-lite-store.json").is_file()
    assert (home / "data" / "pulse.db").is_file()
    init_home = workdir / "init-home"
    cli("init", "--home", str(init_home))
    assert (init_home / ".pulse-lite-store.json").is_file()

    previous = workdir / "old-home"
    database = previous / "data" / "pulse.db"
    database.parent.mkdir(parents=True)
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE untouched(value TEXT)")
        connection.execute("INSERT INTO untouched VALUES ('original')")
    before = database.read_bytes()
    refusal = cli("serve", "--home", str(previous), expect=2)
    assert "STORE_INCOMPATIBLE" in refusal
    assert database.read_bytes() == before
    assert sorted(path.name for path in previous.iterdir()) == ["data"]

    recovery = json.loads(cli(
        "storage", "backup", "--home", str(home), "--output", str(backups), "--snapshot-id", "first",
    ))
    tree = Path(recovery["directory"])
    for file, attribute in (("manifest.json", "manifest_sha256"), ("database.sqlite3", "database_sha256")):
        assert hashlib.sha256((tree / file).read_bytes()).hexdigest() == recovery[attribute]
    local_file = home / "uploads" / "local-smoke-fixture.bin"
    local_file.write_bytes(b"example local artifact\x00\xff")
    full_command = (
        "storage", "backup", "--home", str(home), "--output", str(backups),
        "--snapshot-id", "complete", "--full",
    )
    recovery = json.loads(cli(*full_command))
    tree = Path(recovery["directory"])
    encoded = (tree / "manifest.json").read_bytes()
    assert hashlib.sha256(encoded).hexdigest() == recovery["manifest_sha256"]
    complete = json.loads(encoded)
    for file, checksum in complete["sha256"].items():
        with (tree / "home" / file).open("rb") as reader:
            assert hashlib.file_digest(reader, "sha256").hexdigest() == checksum
    assert complete["sha256"][complete["database"]] == recovery["database_sha256"]
    assert "uploads/local-smoke-fixture.bin" in complete["sha256"]
    assert "already in use" in cli(*full_command, expect=2)
    assert (tree / "manifest.json").read_bytes() == encoded
    recovered_home = workdir / "recovered-home"
    restored = json.loads(cli("storage", "restore-copy", "--snapshot", str(tree), "--output-home", str(recovered_home)))
    assert restored["manifest_sha256"] == recovery["manifest_sha256"]
    assert (tree / "manifest.json").read_bytes() == encoded
    assert serve(3, recovered_home) == first
    assert (recovered_home / "uploads" / local_file.name).read_bytes() == local_file.read_bytes()
    return {"version": version, "runtime": first, "restart": True, "init": True,
            "cold_board_deletion_verified": True,
            "preserved_unmarked_store": True, "sqlite_backup_verified": True,
            "full_backup_verified": True, "full_backup_restored": True,
            "backup_source_files": len(complete["sha256"])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--source-root", type=Path, help="Exact build tree, defaulting to this checkout")
    parser.add_argument("--workdir", type=Path)
    parser.add_argument("--startup-timeout", type=float, default=90)
    parser.add_argument("--api-origin")
    parser.add_argument("--mcp-origin")
    parser.add_argument("--version")
    args = parser.parse_args()
    if args.api_origin or args.mcp_origin or args.version:
        if not (args.api_origin and args.mcp_origin and args.version) or any(
            (args.python, args.wheel, args.source_root, args.workdir)
        ):
            parser.error("pass --api-origin, --mcp-origin and --version together for a running server")
        api_key = os.environ.get("API_KEY")
        if not api_key:
            parser.error("API_KEY is required for a running server")
        result = smoke_live(args.api_origin, args.mcp_origin, args.version, api_key)
    else:
        if not args.python or not args.wheel or not args.workdir:
            parser.error("pass --python, --wheel and --workdir for an installed wheel")
        # Invoke the venv path even when its Python executable is a symlink.
        python = args.python.absolute()
        root = args.source_root or Path(__file__).resolve().parents[1]
        provenance = verify_installed_wheel(args.wheel.resolve(strict=True), root, python)
        result = smoke(python, args.workdir.resolve(), args.startup_timeout)
        result["provenance"] = provenance
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
