"""Select a complexity for the synthetic done Ideation used by the context flow."""
import json
from pathlib import Path
import sqlite3
import sys
work = Path(sys.argv[1]).resolve(strict=True)
home = (work/"home").resolve(strict=True)
assert home.is_relative_to(work)
database, = home.rglob("pulse.db")
fixture = json.loads((work/"ready.json").read_bytes())
assert not fixture["original_stores_used"] and database.resolve().is_relative_to(home)
with sqlite3.connect(database, timeout=20) as connection:
    row, = connection.execute(
        "SELECT id, status, complexity, description FROM ideations WHERE board_id = ? AND title = ?",
        (fixture["board"], fixture["ideation_title"]),
    ).fetchall()
    identifier, status, complexity, description = row
    assert status == "done" and description == "Only synthetic context belongs in the refinement draft.", row
    if complexity != "medium":
        connection.execute("UPDATE ideations SET complexity = 'medium' WHERE id = ?", (identifier,))
        assert connection.execute("SELECT changes()").fetchone() == (1,)
    fixture["context_id"] = identifier
    fixture["context_description"] = description
(work/"prepared-context.json").write_text(
    json.dumps(fixture, indent=2)+"\n", encoding="utf-8", newline="\n",
)
