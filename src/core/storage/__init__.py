"""SQLite persistence and transaction boundary for Lite."""
import json
import sqlite3
from contextlib import contextmanager
from importlib.resources import files

from core.contracts import json_bytes


def connect(path, *, existing=True):
    uri = path.resolve().as_uri() + ("?mode=rw" if existing else "?mode=rwc")
    db = sqlite3.connect(uri, uri=True, timeout=10)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(db, token):
    migration = files(__package__).joinpath("migrations", "001_initial.sql").read_text()
    db.executescript("BEGIN IMMEDIATE;\n" + migration)
    db.execute("INSERT INTO installation VALUES (1, 'okto-pulse-lite', ?)", (token,))
    db.commit()


@contextmanager
def transaction(path, write):
    db = connect(path)
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield Store(db)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


class Store:
    def __init__(self, db):
        self.db = db

    def _one(self, sql, args):
        result = self.db.execute(sql, args).fetchone()
        return json.loads(result[0]) if result else None

    def get(self, entity_id):
        return self._one("SELECT body FROM entity WHERE id=?", (entity_id,))

    def ref(self, ref):
        return self._one("SELECT body FROM entity WHERE ref=?", (ref,))

    def list(self, project=None, kind=None, spec=None):
        query = "SELECT body FROM entity"
        fields = [(key, val) for key, val in (
            ("project_id", project), ("kind", kind), ("spec_id", spec)
        ) if val is not None]
        if fields:
            query += " WHERE " + " AND ".join(f"{key}=?" for key, _ in fields)
        return [json.loads(item[0]) for item in self.db.execute(query + " ORDER BY rowid", [val for _, val in fields])]

    def save(self, value):
        raw = json_bytes(value).decode()
        self.db.execute(
            "INSERT INTO entity VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "spec_id=excluded.spec_id,body=excluded.body",
            (value["id"], value["project_id"], value["entity_type"], value["ref"], value.get("spec_id"), raw),
        )
        self.db.execute(
            "INSERT INTO entity_revision VALUES(?,?,?)",
            (value["id"], value["revision"], raw),
        )
        if value["entity_type"] == "resource":
            self.db.execute("INSERT OR IGNORE INTO resource_revision VALUES(?,?,?)",
                            (value["id"], value["content_revision"], raw))
        return value

    def version(self, entity_id, revision, *, resource=False):
        table = "resource_revision" if resource else "entity_revision"
        return self._one(f"SELECT snapshot FROM {table} WHERE entity_id=? AND revision=?", (entity_id, revision))

    def history(self, entity_id):
        return [json.loads(item[0]) for item in self.db.execute(
            "SELECT snapshot FROM entity_revision WHERE entity_id=? ORDER BY revision DESC", (entity_id,)
        )]
