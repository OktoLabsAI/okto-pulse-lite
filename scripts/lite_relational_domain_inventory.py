"""Read the declarative registry and build the relational schema in memory."""

from __future__ import annotations

import argparse
from collections import Counter
from gzip import decompress
from hashlib import sha1, sha256
from importlib import import_module, metadata
import inspect
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import sysconfig

from verify_lite_standard_followups import verify_file


NAVIGATION_REPORT = "inventory/r5-relational-navigation-verification.json"

def model_registry(base) -> dict:
    base.registry.configure()
    models = {}
    for mapper in sorted(base.registry.mappers, key=lambda item: item.class_.__qualname__):
        name = mapper.class_.__qualname__
        if name in models:
            raise ValueError(f"Duplicate declared model: {name}")
        models[name] = {
            "source_line": inspect.getsourcelines(mapper.class_)[1],
            "table": mapper.local_table.fullname,
            "attributes": {
                prop.key: [str(column) for column in prop.columns]
                for prop in mapper.column_attrs
            },
            "relationships": {
                prop.key: {
                    "target": prop.mapper.class_.__qualname__,
                    "direction": prop.direction.name,
                    "local_remote": [[str(local), str(remote)] for local, remote in prop.local_remote_pairs],
                    "primary_join": str(prop.primaryjoin),
                    "secondary_join": str(prop.secondaryjoin) if prop.secondaryjoin is not None else None,
                    "cascade": sorted(prop.cascade),
                    "back_populates": prop.back_populates,
                    "uselist": prop.uselist,
                    "viewonly": prop.viewonly,
                    "lazy": prop.lazy,
                    "passive_deletes": prop.passive_deletes,
                    "passive_updates": prop.passive_updates,
                }
                for prop in mapper.relationships
            },
        }
    return models


def relational_tables(base) -> dict:
    from sqlalchemy.dialects.sqlite import dialect

    sqlite = dialect()
    tables = {}
    for name, table in sorted(base.metadata.tables.items()):
        foreign_keys = [
            {
                "name": constraint.name,
                "columns": [[edge.parent.name, edge.target_fullname] for edge in constraint.elements],
                "on_delete": constraint.ondelete,
                "on_update": constraint.onupdate,
                "deferrable": constraint.deferrable,
                "initially": constraint.initially,
            }
            for constraint in table.foreign_key_constraints
        ]
        tables[name] = {
            "columns": {
                column.name: {
                    "key": column.key, "sqlite_type": column.type.compile(dialect=sqlite),
                    "declared_type": type(column.type).__qualname__,
                    "nullable": column.nullable, "primary_key": column.primary_key,
                }
                for column in table.columns
            },
            "primary_key": [column.name for column in table.primary_key.columns],
            "foreign_keys": sorted(foreign_keys, key=lambda record: json.dumps(record, sort_keys=True)),
        }
    return tables


def verify_relational_domain(domain: dict, files: dict, catalog: dict, storage_report: dict) -> dict:
    previous = storage_report["databases"]["baseline"]
    if (catalog["baseline_community_commit"] != storage_report["baseline_community_commit"]
            or catalog["format"] != previous["version"]):
        raise ValueError("Relational inventory refers to a different baseline")
    objects = catalog["schema_objects"]
    fingerprint = sha256(json.dumps(objects, ensure_ascii=True).encode()).hexdigest()
    if fingerprint != catalog["schema_sha256"] or fingerprint != previous["schema_sha256"]:
        raise ValueError("Relational inventory disagrees with the preserved SQLite fingerprint")
    identities = [(kind, name) for kind, name, _, _ in objects]
    if len(identities) != len(set(identities)) or len(identities) != storage_report["baseline_objects_preserved"]:
        raise ValueError("Invalid SQLite object identities in the relational inventory")

    for source in catalog["source_files"].values():
        key = f"files:community:src/{source['path']}"
        if key not in files or files[key]["git_blob"] != source["git_blob"]:
            raise ValueError(f"Relational inventory source is outside the pinned file census: {key}")
    path = "src/" + catalog["source_files"]["models"]["path"]
    models, tables = catalog["models"], catalog["tables"]
    available_tables = {name for kind, name in identities if kind == "table"}
    if tables.keys() != available_tables:
        raise ValueError("Declared relational tables disagree with the materialized SQLite schema")
    model_tables = [record["table"] for record in models.values()]
    if len(model_tables) != len(set(model_tables)) or set(model_tables) != available_tables:
        raise ValueError("Relational models do not cover each pinned table exactly once")
    mapped_rows = {key for key, row in domain.items() if row["storage_table"]}
    expected_rows = {f"domain:community:{path}#{name}" for name in models}
    if mapped_rows != expected_rows:
        raise ValueError("Mapped relational declarations disagree with the source domain inventory")

    columns = {f"{table}.{name}" for table, record in tables.items() for name in record["columns"]}
    for name, model in models.items():
        row = domain[f"domain:community:{path}#{name}"]
        if row["storage_table"] != model["table"] or int(row["line"]) != model["source_line"]:
            raise ValueError(f"Relational model source or table mismatch: {name}")
        if any(column not in columns for refs in model["attributes"].values() for column in refs):
            raise ValueError(f"Unknown mapped relational attribute on {name}")
        for prop in model["relationships"].values():
            if prop["target"] not in models or any(column not in columns for pair in prop["local_remote"] for column in pair):
                raise ValueError(f"Unknown ORM relationship target or column on {name}")
    for table, definition in tables.items():
        for constraint in definition["foreign_keys"]:
            for local, remote in constraint["columns"]:
                if local not in definition["columns"] or remote not in columns:
                    raise ValueError(f"Unknown foreign key column on {table}")
    return {
        "relational_models": len(models),
        "relational_tables": len(tables),
        "relational_columns": len(columns),
        "relational_foreign_keys": sum(len(table["foreign_keys"]) for table in tables.values()),
        "relational_relationships": sum(len(model["relationships"]) for model in models.values()),
        "relational_sqlite_objects": len(objects),
    }


def verify_relational_navigation(root: Path, catalog: dict, *, verify_artifacts: bool) -> dict:
    report = json.loads((root / NAVIGATION_REPORT).read_bytes())
    authority = json.loads((root / "inventory/r5-current-generated-frontend-review.json").read_bytes())
    structure = json.loads((root / "inventory/r5-relational-domain-verification.json").read_bytes())
    additions = set(structure["comparison"]["lite_only_mapped_classes"].values())
    if (report["baseline_commit"] != catalog["baseline_community_commit"]
            or report["source_commit"] != authority["source_commit"]
            or set(report["authorized_lite_tables"]) != additions
            or report["original_stores_used"] is not False):
        raise ValueError("Relational navigation did not use the qualified installed sources")

    expected = {
        f"{name}.{key}": {
            "target": definition["target"],
            "direction": definition["direction"],
            "cases": {"matching": 2 if definition["uselist"] else 1, "unmatched": 0, "decoy": 1},
        }
        for name, model in catalog["models"].items()
        for key, definition in model["relationships"].items()
    }
    inherited = sum(len(table["foreign_keys"]) for table in catalog["tables"].values())
    formats = {"tagged": catalog["format"], "lite": structure["recorded_runtime"]["lite"]["format"]}
    if set(report["editions"]) != formats.keys():
        raise ValueError("Relational navigation requires both installed editions")
    counts = {
        "relationships": len(expected),
        "navigation_reads": sum(len(record["cases"]) for record in expected.values()),
        "by_direction": dict(Counter(record["direction"] for record in expected.values())),
        "inherited_foreign_keys": inherited,
    }
    if verify_artifacts:
        verify_file(root, report["runner"])
        control = report["negative_control"]
        error = verify_file(root, control["log"]).read_text(encoding="utf-8")
        exit_code = verify_file(root, control["exit"]).read_text().strip()
        if (exit_code != "1" or not error.rstrip().endswith("AssertionError: Pinned join mismatch: Agent.board_grants")):
            raise ValueError("The relational navigation replay accepted an incorrect join")

    native_by_edition = {}
    for edition, record in report["editions"].items():
        if record["format"] != formats[edition] or any(record["counts"][key] != value for key, value in counts.items()):
            raise ValueError(f"Incomplete relational navigation census in {edition}")
        if not verify_artifacts:
            continue
        raw = json.loads(decompress(verify_file(root, record["observation"]).read_bytes()))
        installed = json.loads(verify_file(root, record["installed"]).read_bytes())
        qualified = root / f"inventory/evidence/current-writer-authority/{edition}/installed.json"
        if installed != json.loads(qualified.read_bytes()):
            raise ValueError(f"Relational navigation used different installed {edition} packages")
        log = verify_file(root, record["terminal_log"]).read_text(encoding="utf-8")
        exit_code = verify_file(root, record["exit"]).read_text().strip()
        if (exit_code != "0" or not log.startswith(edition)
                or raw["edition"] != edition or raw["format"] != formats[edition]
                or raw["relationships"] != expected or raw["counts"] != record["counts"]
                or raw["original_stores_used"] is not False or raw["native_integrity_check"] != "ok"
                or raw["native_foreign_key_check"] != []):
            raise ValueError(f"Relational navigation or SQLite integrity replay differs for {edition}")
        native = raw["inherited_native_foreign_keys"]
        additional = raw["additional_table_foreign_keys"]
        if (native.keys() != catalog["tables"].keys() or native.keys() & additional.keys()
                or len(native) + len(additional) != record["counts"]["native_tables"]
                or sum(map(len, native.values())) != inherited
                or sum(map(len, additional.values())) + inherited != record["counts"]["native_foreign_keys"]):
            raise ValueError(f"Native SQLite foreign key accounting disagrees in {edition}")
        native_by_edition[edition] = native
        if edition == "tagged" and additional:
            raise ValueError("Unexpected additional tables in tagged SQLite")
        if edition == "lite" and additional.keys() != additions:
            raise ValueError("Unexpected additional tables in Lite SQLite")

    if verify_artifacts and native_by_edition["tagged"] != native_by_edition["lite"]:
        raise ValueError("Native SQLite changed a retained foreign key")
    return {**counts, "installed_editions": len(formats)}


def add_baseline_provenance(output: dict, files: dict, root: Path) -> None:
    for edition in ("core", "community"):
        ref = f"refs/tags/upstream/{edition}/v0.4.3"
        output[f"baseline_{edition}_commit"] = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", f"{ref}^{{commit}}"], text=True,
        ).strip()
    for name, path in files.items():
        source = output["source_files"][name]
        blob = subprocess.check_output([
            "git", "-C", str(root), "rev-parse",
            f"refs/tags/upstream/community/v0.4.3:src/{source['path']}",
        ], text=True).strip()
        raw = path.read_bytes()
        if sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != blob:
            raise ValueError(f"Snapshot bytes differ from the pinned relational source: {path}")
        source["git_blob"] = blob


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, help="Read the pinned source archives. Otherwise use the installed Lite wheel.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.snapshots is not None:
        core = (args.snapshots / "okto-pulse-core" / "src").resolve(strict=True)
        community = (args.snapshots / "okto-pulse" / "src").resolve(strict=True)
        sys.path[:0] = [str(core), str(community)]
        prefix = "okto_pulse.community"
        source_root = community
        core_module = import_module("okto_pulse.core")
        if not Path(core_module.__file__).resolve().is_relative_to(core):
            raise RuntimeError("Core resolves outside the pinned source archive")
    else:
        prefix = "pulse_lite"
        source_root = Path(sysconfig.get_path("purelib")).resolve(strict=True)

    model_module = import_module(f"{prefix}.adapters.sqlalchemy_models")
    schema_module = import_module(f"{prefix}.adapters.current_relational_schema")
    files = {
        name: Path(module.__file__).resolve(strict=True)
        for name, module in (("models", model_module), ("schema", schema_module))
    }
    if any(not path.is_relative_to(source_root) for path in files.values()):
        raise RuntimeError(f"Relational source resolves outside {source_root}")

    models = model_registry(model_module.Base)
    tables = relational_tables(model_module.Base)
    contract = schema_module.current_schema_contract()
    output = {
        "python": sys.version.split()[0],
        "sqlalchemy": metadata.version("SQLAlchemy"),
        "sqlite": sqlite3.sqlite_version,
        "source_files": {
            name: {
                "path": path.relative_to(source_root).as_posix(),
                "sha256": sha256(path.read_bytes()).hexdigest(),
            }
            for name, path in files.items()
        },
        "format": schema_module.SCHEMA_VERSION,
        "schema_sha256": contract.sha256,
        "models": models,
        "tables": tables,
        "schema_objects": contract.objects,
    }
    if args.snapshots is not None:
        add_baseline_provenance(output, files, Path(__file__).resolve().parents[1])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{prefix}: {len(models)} models, {len(tables)} tables, {len(contract.objects)} SQLite objects")


if __name__ == "__main__":
    main()
