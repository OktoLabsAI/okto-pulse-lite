"""Checkpoint disposable SQLite artifacts while preserving the input DB and WAL."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from shutil import copy2
import sqlite3
import sys

lab = Path(__file__).resolve().parent
source_arg, name = sys.argv[1:]
source = Path(source_arg).resolve(strict=True)
archive = lab.parent / "lineage-keyboard-7f11a7bd/baseline/home"
assert source.is_relative_to(lab / "smoke-home") or source.is_relative_to(archive)
assert name in {"baseline", "installed", "restored"}
destination = lab / "storage-fixtures" / f"{name}.db"
destination.parent.mkdir(exist_ok=True)
assert not destination.exists()
sources = [source]
wal = source.with_name(source.name + "-wal")
if wal.is_file() and wal.stat().st_size:
    sources.append(wal)
digests = {item: sha256(item.read_bytes()).hexdigest() for item in sources}
for path in sources:
    suffix = path.name.removeprefix(source.name)
    copy2(path, destination.with_name(destination.name + suffix))
with closing(sqlite3.connect(destination, timeout=30)) as db:
    assert db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
    assert db.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
    assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    schema_version, = db.execute("PRAGMA user_version").fetchone()
assert all(sha256(path.read_bytes()).hexdigest() == digest for path, digest in digests.items())
report = {
    "input": {path.as_posix(): digest for path, digest in digests.items()},
    "input_unchanged": True,
    "version": schema_version,
    "copied_database_sha256": sha256(destination.read_bytes()).hexdigest(),
}
(destination.parent / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(f"{name}: SQLite {schema_version} copy verified")