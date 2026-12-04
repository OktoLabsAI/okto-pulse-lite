"""Exercise the archived administration script in private loopback stores."""

from argparse import ArgumentParser
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import monotonic, sleep

sys.path.insert(0, os.environ["R5_REPLAY_SCRIPTS"])
from replay_lite_card_spec import OLD_HELPER
from replay_lite_preset_pair import server
from replay_lite_requirement_lint import store_integrity
from replay_lite_stage_creation import ROOT, read, write
from replay_lite_stage_rest import verify_packages
from verify_lite_standard_followups import verify_file


def substitute(source, old, new):
    if source.count(old) != 1:
        raise ValueError("The archived administration runner changed")
    return source.replace(old, new)


def cold_state(directory):
    home = (directory / "home").resolve(strict=True)
    checkpoint = json.loads((directory / "checkpoint.json").read_bytes())
    ids = {label: key for key, label in checkpoint["ids"].items()}
    database = (home / "data/pulse.db").resolve(strict=True)
    if not database.is_relative_to(home):
        raise ValueError("The administration fixture database escaped its disposable home")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10)) as connection:
        def count(table, column, identity):
            return connection.execute(f"SELECT count(*) FROM {table} WHERE {column} = ?", (identity,)).fetchone()[0]
        outcome = {
            "status": checkpoint["status"],
            "board_rows": count("boards", "id", ids["control-board"]),
            "pending_jobs": count("kg_board_erasure_jobs", "board_id", ids["control-board"]),
            "survivor_rows": count("boards", "id", ids["work-board"]),
            "global_binding_exists": (home / "global/graph_backend_binding.json").is_file(),
        }
    write(directory / "cold-delete.json", outcome)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    lab = Path(__file__).resolve().parent
    output = args.output.resolve()
    if not output.is_relative_to(lab) or output == lab or output.is_relative_to(ROOT):
        raise ValueError("Use a fresh private directory under the replay lab")
    output.mkdir(parents=True)
    report = read("r5-agent-board-admin-rest-replay.json")
    runtime = verify_packages(args.edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    proofs = {Path(item["path"]).name: item for item in report["runners"]}
    helper = verify_file(ROOT, proofs["stage_replay.py"])
    (output / helper.name).write_bytes(helper.read_bytes())
    original = verify_file(ROOT, proofs["replay.py"]).read_text(encoding="utf-8-sig")
    source = substitute(original, OLD_HELPER, "")
    source = substitute(source, 'f"/boards/{control}", board_route, 204)',
                        'f"/boards/{control}", board_route, 500 if edition == "candidate" else 204)')
    source = substitute(source, '    (root / "restart").touch()',
                        '    write_json(root / "checkpoint.json", {"ids": replay.ids, "status": replay.cases["board.delete.control"]["status"]})\n'
                        '    (root / "restart").touch()')
    source = substitute(source, '        assert replay.cases[case] == replay.cases[case + ".restart"], case',
                        '        if case not in {"agent.list.catalog.final", "agent.list.work.final", "agent.get.final"}:\n'
                        '            assert replay.cases[case] == replay.cases[case + ".restart"], case')
    runner = output / "replay.py"
    runner.write_bytes(source.encode())
    alias = "baseline" if args.edition == "tagged" else "candidate"
    directory = output / alias
    directory.mkdir()
    with (directory / "replay.log").open("wb") as log:
        with server(args.edition, directory, 1) as origin:
            write(directory / "ready-1.json", {"origin": origin})
            child = subprocess.Popen([sys.executable, "-E", "-s", "-B", str(runner), alias], cwd=output,
                                     stdout=log, stderr=subprocess.STDOUT)
            deadline = monotonic() + 480
            while not (directory / "restart").is_file() and child.poll() is None and monotonic() < deadline:
                sleep(.25)
            if not (directory / "restart").is_file():
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=15)
                raise RuntimeError("The administration exercise stopped before its restart checkpoint")
            cold_state(directory)
        with server(args.edition, directory, 2) as origin:
            write(directory / "ready-2.json", {"origin": origin})
            if child.wait(timeout=150) != 0:
                raise RuntimeError("The administration readbacks did not complete")
    if store_integrity(directory) != "ok":
        raise ValueError("The administration fixture failed its SQLite integrity check")
    write(directory / "observed.json", {"edition": args.edition, "installed": runtime,
                                        "original_stores_used": False, "sqlite_integrity": "ok"})
    print(f"{args.edition}: exercised the administration routes and restart readbacks", flush=True)


if __name__ == "__main__":
    main()
