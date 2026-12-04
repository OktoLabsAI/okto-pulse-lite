"""Physical SQLite/storage reconciliation, including current full ORM schema."""

import asyncio
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest
from sqlalchemy import insert

from pulse_lite.adapters.lite_home_backup import create_home_backup, restore_home_backup
from pulse_lite.adapters.recovery_storage_references import reconcile_recovery_storage_references as reconcile
from pulse_lite.adapters.storage_recovery_snapshot import create_storage_recovery_snapshot
from pulse_lite.adapters.storage import CommunityFileSystemStorage
from pulse_lite.adapters.sqlalchemy_models import Attachment
from pulse_lite.data_home import STORE_FORMAT, STORE_MARKER
import current_storage_test_support as relational


database = relational.database


@pytest.fixture
def captured(tmp_path):
    root, backups = tmp_path / "uploads", tmp_path / "backups"
    root.mkdir()
    backups.mkdir()
    storage = CommunityFileSystemStorage(str(root))
    attachment = asyncio.run(storage.save("a", "binary", b"\x00\xffattachment"))
    asyncio.run(storage.save("unowned", "extra", b"no inferred owner"))
    asyncio.run(storage.purge_board("erased"))
    snapshot = create_storage_recovery_snapshot(root, backups, snapshot_id="copy", board_ids=("a", "b"))
    connection = sqlite3.connect(tmp_path / "source.sqlite")
    connection.executescript("""
        CREATE TABLE boards(id TEXT PRIMARY KEY);
        CREATE TABLE cards(id TEXT PRIMARY KEY, board_id TEXT NOT NULL REFERENCES boards(id));
        CREATE TABLE attachments(id TEXT PRIMARY KEY, card_id TEXT NOT NULL REFERENCES cards(id), path TEXT NOT NULL, size INTEGER NOT NULL);
        INSERT INTO boards VALUES ('a'),('b');
        INSERT INTO cards VALUES ('card','a');
    """)
    connection.execute("INSERT INTO attachments VALUES ('attachment','card',?,?)", (attachment, Path(attachment).stat().st_size))
    connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection, snapshot, root, None
    finally:
        connection.close()


def test_deterministic_offline_certificate_preserves_sql_and_unreferenced_objects(captured):
    connection, snapshot, root, _ = captured
    before = list(connection.iterdump())
    result = reconcile(connection, snapshot)
    assert result["attachment_count"] == result["unreferenced_object_count"] == 1
    root.rename(root.with_name("source-offline"))
    assert reconcile(connection, snapshot) == result  # No reopening source paths.
    assert list(connection.iterdump()) == before
    assert connection.in_transaction


@pytest.mark.parametrize(("statement", "reason"), [
    ("UPDATE attachments SET card_id='absent'", "attachment_owner_missing"),
    ("UPDATE cards SET board_id='absent'", "attachment_owner_missing"),
    ("UPDATE cards SET board_id='b'", "board_path_mismatch"),
    ("UPDATE attachments SET size=size+1", "object_mismatch"),
    ("UPDATE attachments SET size=-1", "object_invalid"),
    ("UPDATE attachments SET path='a/relative'", "absolute_path_required"),
    ("DELETE FROM boards WHERE id='b'", "board_population_mismatch"),
])
def test_invalid_references_fail_without_repair(captured, statement, reason):
    connection, snapshot, _, _ = captured
    connection.execute(statement)
    before = list(connection.iterdump())
    with pytest.raises(ValueError, match=reason):
        reconcile(connection, snapshot)
    assert list(connection.iterdump()) == before


@pytest.mark.parametrize("kind", ["missing", "outside", "nested", "traversal"])
def test_absolute_path_scope_is_checked_lexically(captured, kind):
    connection, snapshot, root, _ = captured
    paths = {"missing": root / "a" / "missing", "outside": root.parent / "outside",
        "nested": root / "a" / "nested" / "file", "traversal": root / "a" / ".." / "b" / "file"}
    connection.execute("UPDATE attachments SET path=?", (str(paths[kind]),))
    with pytest.raises(ValueError, match="object_missing|path_outside_root|board_path_mismatch|absolute_path_required"):
        reconcile(connection, snapshot)




@pytest.mark.parametrize("kind", ["row", "aggregate", "cell", "table", "fk", "transaction"])
def test_bounds_and_physical_schema_fail_closed(captured, kind):
    connection, snapshot, _, _ = captured
    options = {}
    if kind == "row":
        options["max_rows"] = 2  # Two Boards leave no attachment slot.
    elif kind == "aggregate":
        options["max_bytes"] = 30
    elif kind == "cell":
        connection.execute("UPDATE attachments SET path=?", (" " * (1024 * 1024 + 1),))
    elif kind == "table":
        connection.execute("DROP TABLE attachments")
    elif kind == "fk":
        connection.execute("ALTER TABLE attachments RENAME TO old_attachments")
        connection.execute("CREATE TABLE attachments(id TEXT PRIMARY KEY,card_id TEXT,path TEXT,size INTEGER)")
    else:
        connection.rollback()
    with pytest.raises(ValueError, match="content_limit|table_required|foreign_key_drift|transaction_required"):
        reconcile(connection, snapshot, **options)


@pytest.mark.asyncio
async def test_current_schema_and_real_attachment_writer_reconcile(database, tmp_path):
    engine, path = database
    await relational.add_card(engine)
    root, backup = tmp_path / "uploads", tmp_path / "backups"
    backup.mkdir()
    storage = CommunityFileSystemStorage(str(root))
    attachment = await storage.save("board-a", "attachment", b"proof\r\n")
    async with engine.begin() as connection:
        await connection.execute(insert(Attachment.__table__).values(id="attachment", card_id="card", filename=Path(attachment).name,
            original_filename="attachment", mime_type="application/octet-stream", size=7, path=attachment, uploaded_by="owner"))
    with sqlite3.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        before = list(connection.iterdump())
        snapshot = create_storage_recovery_snapshot(root, backup, snapshot_id="copy", board_ids=("board-a", "board-b"))
        result = reconcile(connection, snapshot)
        assert result["attachment_count"] == 1
        assert "historical_archive_count" not in result
        assert result["unreferenced_object_count"] == 0
        assert list(connection.iterdump()) == before


@pytest.mark.asyncio
async def test_restore_copy_rebases_attached_files_without_changing_the_original_or_backup(database, tmp_path):
    engine, source = database
    await relational.add_card(engine)
    home = tmp_path / "original"
    uploads = home / "local-files"
    storage = CommunityFileSystemStorage(str(uploads))
    content = b"stored attachment\x00\xff"
    original_path = Path(await storage.save("board-a", "attachment.bin", content))
    async with engine.begin() as connection:
        await connection.execute(insert(Attachment).values(
            id="attachment", card_id="card", filename=original_path.name, original_filename="attachment.bin",
            mime_type="application/octet-stream", size=len(content), path=str(original_path), uploaded_by="owner",
        ))
    db = home / "data" / "pulse.db"
    db.parent.mkdir()
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(db)) as copy:
        original.backup(copy)
    identity = {"format": STORE_FORMAT, "database": "data/pulse.db", "graph": "kg", "uploads": "local-files", "metrics": "metrics"}
    (home / STORE_MARKER).write_text(json.dumps(identity), encoding="utf-8")
    backup_root = tmp_path / "backups"
    backup_root.mkdir()
    old_database = db.read_bytes()
    snapshot = create_home_backup(home, db, home / "kg", backup_root, snapshot_id="whole")
    captured = Path(snapshot["directory"])
    old_backup_db = (captured / "home" / "data" / "pulse.db").read_bytes()
    target = tmp_path / "restored"
    restored = restore_home_backup(captured, target)
    assert restored["restored_attachments"] == 1
    assert restored["manifest_sha256"] == snapshot["manifest_sha256"]
    restored_db = target / "data" / "pulse.db"
    with closing(sqlite3.connect(restored_db)) as connection:
        new_path = Path(connection.execute("SELECT path FROM attachments").fetchone()[0])
        assert new_path == target / original_path.relative_to(home)
        assert new_path.read_bytes() == content
        assert connection.execute("SELECT COUNT(*) FROM boards").fetchone() == (2,)
    assert db.read_bytes() == old_database
    assert original_path.read_bytes() == content
    assert (captured / "home" / "data" / "pulse.db").read_bytes() == old_backup_db
    with pytest.raises(FileExistsError, match="already exists"):
        restore_home_backup(captured, target)
    with pytest.raises(ValueError, match="initialized Pulse Lite home"):
        restore_home_backup(captured, home / "nested")

    tampered = captured / "home" / original_path.relative_to(home)
    tampered.write_bytes(content[:-1] + b"\xfe")
    rejected = tmp_path / "bad-copy"
    with pytest.raises(ValueError, match="checksum"):
        restore_home_backup(captured, rejected)
    assert not rejected.exists()
