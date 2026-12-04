"""Initialize, seed, and reopen an isolated installed Lineage fixture."""

import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from sqlalchemy.engine import URL

from replay import EDITION, FIXTURES, TAGGED, first_open_file, qualified_packages, serve
from seed_lineage_fixture import seed, snapshot

work = FIXTURES / EDITION
work.mkdir(parents=True)
home = work / "home"
packages = qualified_packages()
with serve(EDITION, work, home, 1, []):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    package = "okto_pulse.community" if TAGGED else "pulse_lite"
    core = "okto_pulse.core" if TAGGED else "core"
    url = URL.create("sqlite+aiosqlite", database=str(database)).render_as_string(hide_password=False)
    board = asyncio.run(seed(package, core, url))
with serve(EDITION, work, home, 2, []):
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        status, = db.execute("SELECT status FROM cards WHERE id = 'lineage-task'").fetchone()
        assert status == "in_progress", status
rows = snapshot(database)
marker = first_open_file(home, board)
assert marker and marker["generation"] == "generation-1", marker
assert {table: len(items) for table, items in rows.items()} == {
    "ideations": 2, "specs": 5, "cards": 6, "spec_dependencies": 5, "card_dependencies": 4,
}
state = {
    "packages": packages,
    "board": board,
    "marker": marker,
    "tables": {table: len(items) for table, items in rows.items()},
    "rows_sha256": sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
    "original_stores_used": False,
}
(work / "fixture.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
print(EDITION, "fixture verified with", len(rows["specs"]), "Specs", flush=True)
