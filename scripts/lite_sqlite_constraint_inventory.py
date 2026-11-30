"""Trace SQLite checks and indexes to the domain and the migration evidence."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from lite_sqlite_schema_inventory import (
    CATALOG, REPORT as SCHEMA_REPORT, inspect_schema, read_json, read_storage_artifact, schema_descriptors, schema_identity,
)
from verify_lite_standard_followups import require, verify_file


REPORT = "r5-sqlite-constraint-inventory.json"
INDEX_ORIGINS = {"c": "create_index", "u": "unique_constraint", "pk": "primary_key"}
SQL_TOKEN = re.compile(
    r"""--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'|"(?:""|[^"])*"|`(?:``|[^`])*`|\[[^\]]*\]|\w+|[^\s]"""
)


def table_checks(ddl):
    tokens = [token for token in SQL_TOKEN.finditer(ddl) if not token[0].startswith(("--", "/*"))]
    checks = []
    position = 0
    while position < len(tokens) - 1:
        keyword, opening = tokens[position:position + 2]
        position += 1
        if keyword[0].upper() != "CHECK" or opening[0] != "(":
            continue
        name = None
        if position >= 3 and tokens[position - 3][0].upper() == "CONSTRAINT":
            name = tokens[position - 2][0]
        depth = 1
        start = opening.end()
        for end in range(position + 1, len(tokens)):
            token = tokens[end][0]
            depth += (token == "(") - (token == ")")
            if depth == 0:
                checks.append({"name": name, "expression": ddl[start:tokens[end].start()].strip()})
                position = end + 1
                break
        else:
            raise ValueError("Unclosed CHECK in materialized SQLite definition")
    return checks


def table_constraints(connection, objects):
    definitions = {(kind, name): ddl for kind, name, _, ddl in objects}
    tables = {}
    for kind, table, _, ddl in objects:
        if kind != "table":
            continue
        indexes = {}
        for name, unique, origin, partial in connection.execute(
            'SELECT name, "unique", origin, partial FROM pragma_index_list(?) ORDER BY name', (table,),
        ):
            index_ddl = definitions.get(("index", name))
            require((origin == "c") == (index_ddl is not None),
                    f"SQLite index provenance differs from its catalog: {table}.{name}")
            key_terms = list(connection.execute(
                'SELECT cid, name, "desc", coll FROM pragma_index_xinfo(?) WHERE "key" = 1 ORDER BY seqno', (name,),
            ))
            indexes[name] = {
                "origin": INDEX_ORIGINS[origin],
                "unique": bool(unique),
                "partial": bool(partial),
                "key": [
                    {"column": column, "expression": cid == -2, "descending": bool(desc), "collation": collation}
                    for cid, column, desc, collation in key_terms
                ],
                "sql_sha256": sha256(index_ddl.encode()).hexdigest() if index_ddl else None,
            }
        tables[table] = {
            "checks": table_checks(ddl),
            "primary_key": [
                name for name, in connection.execute(
                    "SELECT name FROM pragma_table_xinfo(?) WHERE pk > 0 ORDER BY pk", (table,),
                )
            ],
            "indexes": indexes,
        }
    explicit_indexes = {name for record in tables.values() for name, index in record["indexes"].items()
                        if index["origin"] == "create_index"}
    require(explicit_indexes == {name for kind, name in definitions if kind == "index"},
            "SQLite index metadata does not cover the complete schema")
    return tables


def counts(tables):
    indexes = [index for table in tables.values() for index in table["indexes"].values()]
    return {
        "tables": len(tables),
        "primary_keys": sum(bool(table["primary_key"]) for table in tables.values()),
        "checks": sum(len(table["checks"]) for table in tables.values()),
        "indexes": len(indexes),
        "unique_indexes": sum(index["unique"] for index in indexes),
        "unique_constraints_with_autoindex": sum(index["origin"] == "unique_constraint" for index in indexes),
        "partial_indexes": sum(index["partial"] for index in indexes),
        "expression_indexes": sum(any(term["expression"] for term in index["key"]) for index in indexes),
    }


def captured_tables(archive, snapshot):
    data = read_storage_artifact(archive, snapshot["database"])
    with NamedTemporaryFile(suffix=".db", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(data)
    try:
        with closing(sqlite3.connect(temporary.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
            schema, objects = inspect_schema(connection, snapshot["database"]["member"])
            require(schema == snapshot["schema"], "Constraint fixture differs from the SQLite schema inventory")
            return table_constraints(connection, objects)
    finally:
        temporary.unlink()


def build(root, catalog, descriptors):
    schema = read_json(root / SCHEMA_REPORT)
    require(schema["original_stores_used"] is False
            and schema["baseline_community_commit"] == catalog["baseline_community_commit"],
            "SQLite constraints do not use the audited tagged and Lite fixtures")
    tables_by_capture = {}
    with ZipFile(verify_file(root, schema["artifact_bundle"])) as archive:
        for name, snapshot in schema["databases"].items():
            tables_by_capture[name] = captured_tables(archive, snapshot)
    tagged = tables_by_capture["tagged"]
    model_path = "src/" + catalog["source_files"]["models"]["path"]
    models_by_table = {model["table"]: name for name, model in catalog["models"].items()}
    require(tagged.keys() == models_by_table.keys(), "SQLite constraint tables differ from the tagged ORM catalog")
    lite_only = {}
    captures = {}
    for name, tables in tables_by_capture.items():
        version = schema["databases"][name]["schema"]["version"]
        require(all(tables.get(table) == record for table, record in tagged.items()),
                f"A tagged SQLite constraint or index changed in {name}")
        additions = {table: record for table, record in tables.items() if table not in tagged}
        expected = {
            row["name"] for row in descriptors.values()
            if row["repository"] == "lite" and row["kind"] == "table" and int(row["introduced_in"]) <= version
        }
        require(additions.keys() == expected, f"Unclassified SQLite constraint tables in {name}")
        for table, record in additions.items():
            require(lite_only.setdefault(table, record) == record, f"SQLite constraint changed after adding {table}")
        captures[name] = {"version": version, **counts(tables)}

    for edition, tables in (("community", tagged), ("lite", lite_only)):
        for table, record in tables.items():
            require(schema_identity(edition, "table", table) in descriptors, f"Unclassified SQLite table: {table}")
            for name, index in record["indexes"].items():
                if index["origin"] == "create_index":
                    row = descriptors[schema_identity(edition, "index", name)]
                    require(row["table"] == table and (not row["sql_sha256"] or row["sql_sha256"] == index["sql_sha256"]),
                            f"SQLite index differs from the classified schema object: {name}")

    return {
        "scope": "Native CHECK expressions, primary-key order and index semantics from read-only disposable SQLite snapshots.",
        "baseline_community_commit": catalog["baseline_community_commit"],
        "sqlite_schema_inventory": SCHEMA_REPORT,
        "relational_catalog": f"inventory/{CATALOG}",
        "captures": captures,
        "tagged_tables": {
            table: {"domain": f"domain:community:{model_path}#{models_by_table[table]}", **record}
            for table, record in tagged.items()
        },
        "lite_tables": lite_only,
    }


def verify_sqlite_constraints(root, catalog, descriptors):
    observed = build(root, catalog, descriptors)
    require(read_json(root / "inventory" / REPORT) == observed, "SQLite constraint inventory differs from native replay")
    return observed["captures"]


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    inventory = root / "inventory"
    report = build(root, read_json(inventory / CATALOG), schema_descriptors(inventory))
    (inventory / REPORT).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["captures"]))
