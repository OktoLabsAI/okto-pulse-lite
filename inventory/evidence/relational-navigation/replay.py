"""Replay every retained relationship using the installed ORM and SQLite."""

from argparse import ArgumentParser
from collections import Counter
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sysconfig

from sqlalchemy import Column, MetaData, Table, create_engine, event, inspect
from sqlalchemy.orm import Session


def fixture_table(source, metadata):
    # Keep the columns and identity used by SQLAlchemy. Each projection fixture
    # can then include an unmatched reference without disabling native constraints.
    return Table(
        source.name, metadata,
        *(Column(column.name, column.type, primary_key=column.primary_key)
          for column in source.columns),
    )


def row(table, ordinal, join_column, join_value):
    identity = {
        column.name: ordinal if column.type.python_type is int else f"fixture-{ordinal}-{column.name}"
        for column in table.primary_key
    }
    values = {**identity, join_column: join_value}
    return values, tuple(values[column.name] for column in table.primary_key)


def read_relationship(engine, mapper, relationship, identity, target):
    statements = []

    def observe(_connection, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    with Session(engine) as session:
        owner = session.get(mapper.class_, identity)
        assert owner is not None
        event.listen(engine, "before_cursor_execute", observe)
        try:
            linked = getattr(owner, relationship.key)
        finally:
            event.remove(engine, "before_cursor_execute", observe)
        if not relationship.uselist:
            linked = [] if linked is None else [linked]
        assert len(statements) == 1 and statements[0].lstrip().startswith("SELECT"), statements
        assert f"FROM {target}" in statements[0], statements[0]
        return sorted(inspect(item).identity for item in linked)


def replay_relationship(engine, mapper, relationship, definition):
    target = relationship.mapper
    local, remote = relationship.local_remote_pairs[0]
    assert (relationship.direction.name, relationship.uselist, relationship.lazy) == (
        definition["direction"], definition["uselist"], definition["lazy"],
    )
    assert relationship.secondary is None and len(relationship.local_remote_pairs) == 1
    assert [[str(local), str(remote)]] == definition["local_remote"], (
        f"Pinned join mismatch: {mapper.class_.__qualname__}.{relationship.key}"
    )
    assert target.class_.__qualname__ == definition["target"]
    assert mapper.local_table is local.table and target.local_table is remote.table
    assert local.table is not remote.table

    metadata = MetaData()
    owners = fixture_table(local.table, metadata)
    targets = fixture_table(remote.table, metadata)
    metadata.create_all(engine)
    try:
        matching, matching_id = row(owners, 1, local.name, "linked")
        unmatched, unmatched_id = row(owners, 2, local.name, "missing")
        decoy, decoy_id = row(owners, 3, local.name, "other")
        target_rows = [row(targets, 4, remote.name, "linked")]
        if relationship.uselist:
            target_rows.append(row(targets, 5, remote.name, "linked"))
        other_target, other_id = row(targets, 6, remote.name, "other")

        with engine.begin() as connection:
            connection.execute(owners.insert(), [matching, unmatched, decoy])
            connection.execute(targets.insert(), [other_target, *(values for values, _ in target_rows)])
        expected = {
            "matching": (matching_id, sorted(identity for _, identity in target_rows)),
            "unmatched": (unmatched_id, []),
            "decoy": (decoy_id, [other_id]),
        }
        counts = {}
        for case, (owner, relation) in expected.items():
            actual = read_relationship(engine, mapper, relationship, owner, targets.name)
            assert actual == relation, (mapper.class_.__name__, relationship.key, case, relation, actual)
            counts[case] = len(actual)
        return counts
    finally:
        metadata.drop_all(engine)


def native_foreign_keys(engine, schema):
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        schema.create_current_schema_objects(connection)
        names = connection.exec_driver_sql(
            "SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name",
        ).scalars()
        observed = {}
        for name in names:
            assert name.isidentifier(), name
            groups = {}
            for row in connection.exec_driver_sql(f'PRAGMA foreign_key_list("{name}")'):
                key, position, target, local, remote, update, delete, match = row
                groups.setdefault((key, target, update, delete, match), []).append((position, local, remote))
            definitions = [
                {"target": target, "on_update": update, "on_delete": delete, "match": match,
                 "columns": [[local, remote] for _, local, remote in sorted(columns)]}
                for (_, target, update, delete, match), columns in groups.items()
            ]
            observed[name] = sorted(definitions, key=lambda value: json.dumps(value, sort_keys=True))
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        return observed


def declared_foreign_keys(table):
    records = []
    for constraint in table["foreign_keys"]:
        target, _ = constraint["columns"][0][1].rsplit(".", 1)
        columns = []
        for local, reference in constraint["columns"]:
            target_table, remote = reference.rsplit(".", 1)
            assert target_table == target
            columns.append([local, remote])
        records.append({
            "target": target, "columns": columns, "match": "NONE",
            "on_update": (constraint["on_update"] or "NO ACTION").upper(),
            "on_delete": (constraint["on_delete"] or "NO ACTION").upper(),
        })
    return sorted(records, key=lambda value: json.dumps(value, sort_keys=True))


def run(edition, catalog):
    package = {"tagged": "okto_pulse.community", "lite": "pulse_lite"}[edition]
    model = import_module(f"{package}.adapters.sqlalchemy_models")
    schema = import_module(f"{package}.adapters.current_relational_schema")
    installed = Path(sysconfig.get_path("purelib")).resolve(strict=True)
    assert all(Path(module.__file__).resolve(strict=True).is_relative_to(installed) for module in (model, schema))
    model.Base.registry.configure()
    mappers = {item.class_.__qualname__: item for item in model.Base.registry.mappers}
    assert set(catalog["models"]) <= mappers.keys()
    relations = {}
    navigation_engine = create_engine("sqlite://")
    try:
        for name, mapper in sorted(mappers.items()):
            declarations = catalog["models"].get(name, {}).get("relationships", {})
            assert set(mapper.relationships.keys()) == declarations.keys(), name
            for key, definition in declarations.items():
                relation = mapper.relationships[key]
                relations[f"{name}.{key}"] = {
                    "target": definition["target"], "direction": definition["direction"],
                    "cases": replay_relationship(navigation_engine, mapper, relation, definition),
                }
    finally:
        navigation_engine.dispose()

    constraints_engine = create_engine("sqlite://")
    try:
        constraints = native_foreign_keys(constraints_engine, schema)
    finally:
        constraints_engine.dispose()
    assert set(catalog["tables"]) <= constraints.keys()
    for name, definition in catalog["tables"].items():
        expected = declared_foreign_keys(definition)
        assert constraints[name] == expected, (name, expected, constraints[name])
    inherited = {name: constraints[name] for name in catalog["tables"]}
    additions = {name: value for name, value in constraints.items() if name not in inherited}
    return {
        "edition": edition, "format": schema.SCHEMA_VERSION, "sqlite": sqlite3.sqlite_version,
        "original_stores_used": False,
        "relationships": relations,
        "counts": {
            "relationships": len(relations), "navigation_reads": sum(len(item["cases"]) for item in relations.values()),
            "by_direction": dict(Counter(item["direction"] for item in relations.values())),
            "native_tables": len(constraints),
            "native_foreign_keys": sum(len(keys) for keys in constraints.values()),
            "inherited_foreign_keys": sum(len(keys) for keys in inherited.values()),
        },
        "inherited_native_foreign_keys": inherited,
        "additional_table_foreign_keys": additions,
        "native_integrity_check": "ok", "native_foreign_key_check": [],
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    catalog = json.loads(arguments.catalog.read_bytes())
    result = run(arguments.edition, catalog)
    arguments.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n",
    )
    print(arguments.edition, result["counts"])


if __name__ == "__main__":
    main()
