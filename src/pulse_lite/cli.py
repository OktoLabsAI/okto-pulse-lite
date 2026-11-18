"""Command line entry point for one local UI, API and MCP process."""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime

from core.application.workspace import Workspace
from core.storage import connect

from .config import resolve_home
from .resources import catalogue
from .startup import configuration, ensure_initialized, installation, locked


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pulse-lite")
    parser.add_argument("--home", "--data-dir", dest="global_home", action="append", default=[])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("serve", "init", "status", "backup", "export", "mcp-config"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--home", "--data-dir", action="append", default=[])
        if name in {"serve", "mcp-config"}:
            cmd.add_argument("--port", type=int)
    args = parser.parse_args(argv)
    try:
        home = resolve_home([*args.global_home, *args.home])
        port_override = getattr(args, "port", None)
        if port_override is not None and not 1 <= port_override <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        if args.command in {"serve", "init"}:
            with locked(home):
                path, token, config = ensure_initialized(home)
                if args.command == "init":
                    print(home)
                else:
                    import uvicorn
                    from .server import create_app

                    print(f"Pulse Lite home: {home}", flush=True)
                    uvicorn.run(create_app(Workspace(path, catalogue()), token),
                                host=config["host"], port=port_override or config["port"])
        else:
            path, token = installation(home)
            if args.command == "status":
                print(home)
            elif args.command == "mcp-config":
                config = configuration(home)
                host = "[::1]" if config["host"] == "::1" else config["host"]
                port = port_override or config["port"]
                print(json.dumps({"mcpServers": {"pulse-lite": {"url": f"http://{host}:{port}/mcp",
                     "headers": {"Authorization": f"Bearer {token}"}}}}, indent=2))
            else:
                with closing(connect(path)) as db:
                    target = home / "backups"
                    target.mkdir(exist_ok=True)
                    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
                    if args.command == "backup":
                        result = target / f"{timestamp}.sqlite3"
                        if result.exists():
                            raise ValueError("The backup destination already exists.")
                        with closing(sqlite3.connect(result)) as backup:
                            db.backup(backup)
                    else:
                        result = target / f"{timestamp}.json"
                        with result.open("x", encoding="utf-8") as file:
                            json.dump([json.loads(row[0]) for row in db.execute("SELECT body FROM entity")], file, indent=2)
                    print(result)
        return 0
    except (ValueError, OSError, sqlite3.DatabaseError) as error:
        print(f"pulse-lite: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
