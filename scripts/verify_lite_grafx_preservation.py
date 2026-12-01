"""Compare persisted Grafx catalogs from disposable baseline and wheel homes."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import okto_grafx
from okto_grafx.domain.errors import GrafxUnsupportedOperation

from core.kg.logical_transfer import schema_digest
from pulse_lite.adapters.grafx_recovery_contracts import grafx_recovery_contract
from pulse_lite.adapters.graph_backend_binding import (
    BOARD_BINDING_FILENAME,
    GLOBAL_BINDING_FILENAME,
    CommunityGraphBackendBindingStore,
)


COMMUNITY_BASELINE = "d2bfa4d235dfc4e522fcb94588fe9640c2795cad"


def measure_home(home: Path, *, definitions: dict | None = None) -> dict[str, dict]:
    store = CommunityGraphBackendBindingStore(home)
    bindings = [
        ("board", store.inspect_board_binding(board.name))
        for board in sorted((home / "boards").iterdir())
        if (board / BOARD_BINDING_FILENAME).is_file()
    ]
    if (home / "global" / GLOBAL_BINDING_FILENAME).is_file():
        bindings.append(("global_discovery", store.inspect_global_binding()))
    measurements = defaultdict(list)
    checkpointed = Counter()
    with TemporaryDirectory(prefix="pulse-lite-grafx-audit-") as directory:
        for index, (scope, binding) in enumerate(bindings):
            copy = Path(directory) / str(index)
            copytree(binding.physical_path, copy)
            try:
                database = okto_grafx.connect(copy, page_size=binding.page_size, read_only=True)
            except GrafxUnsupportedOperation as error:
                if error.details.get("field") != "read_only_consistency":
                    raise
                # Recovery and checkpoint run exclusively on the disposable copy.
                with okto_grafx.connect(copy, page_size=binding.page_size) as writable_copy:
                    writable_copy.checkpoint()
                checkpointed[scope] += 1
                database = okto_grafx.connect(copy, page_size=binding.page_size, read_only=True)
            with database:
                catalog = database.catalog.catalog
                tables = sorted(catalog.tables(), key=lambda table: (table.kind, table.name))
                spaces = sorted(catalog.spaces(), key=lambda space: space.name)
                space_definitions = [asdict(space) for space in spaces]
                for definition in space_definitions:
                    # This is the creation time of a test instance, outside its schema.
                    del definition["created_at_wall"]
                encoded = json.dumps(
                    {"tables": [asdict(table) for table in tables], "embedding_spaces": space_definitions},
                    sort_keys=True, default=str,
                )
                if definitions is not None and scope not in definitions:
                    definitions[scope] = json.loads(encoded)
                contract = grafx_recovery_contract(database, scope=scope)
                measurements[scope].append({
                    "tables": len(tables),
                    "node_tables": sum(table.kind == "node" for table in tables),
                    "relationship_tables": sum(table.kind == "rel" for table in tables),
                    "embedding_spaces": len(spaces),
                    "catalog_sha256": sha256(encoded.encode()).hexdigest(),
                    "logical_schema_sha256": schema_digest(contract.schema),
                })
    if "board" not in measurements:
        raise ValueError(f"No Grafx board catalogs found in {home}")
    result = {}
    for scope, catalogs in measurements.items():
        if any(catalog != catalogs[0] for catalog in catalogs):
            raise ValueError(f"Found multiple physical catalog definitions for {scope} in {home}")
        result[scope] = {"catalogs_checked": len(catalogs), "copies_checkpointed": checkpointed[scope], **catalogs[0]}
    return result


def catalog_definitions(home: dict[str, dict]) -> dict[str, dict]:
    return {scope: {key: value for key, value in metrics.items() if key != "copies_checkpointed"}
            for scope, metrics in home.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "installed", "initialized", "restored", "wheel", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--catalog-output", type=Path, help="Write the complete catalog definitions from each home")
    args = parser.parse_args()
    inputs = {name: getattr(args, name).resolve() for name in ("baseline", "installed", "initialized", "restored")}
    definitions = {name: {} for name in inputs}
    homes = {name: measure_home(home, definitions=definitions[name] if args.catalog_output else None)
             for name, home in inputs.items()}
    expected = catalog_definitions(homes["baseline"])
    if set(expected) != {"board", "global_discovery"}:
        raise ValueError("The baseline must have board and Global Discovery catalogs")
    if catalog_definitions(homes["installed"]) != catalog_definitions(homes["restored"]):
        raise ValueError("The installed and restored homes differ in catalog counts or definitions")
    if set(homes["initialized"]) != set(expected):
        raise ValueError("The initialized home must have board and Global Discovery catalogs")
    for name in ("initialized", "installed", "restored"):
        for scope, measured in homes[name].items():
            baseline = expected.get(scope)
            if baseline is None or measured["catalog_sha256"] != baseline["catalog_sha256"] or (
                measured["logical_schema_sha256"] != baseline["logical_schema_sha256"]
            ):
                raise ValueError(f"The {name} {scope} catalog differs from the baseline Grafx definitions")
    with args.wheel.open("rb") as stream:
        wheel_digest = file_digest(stream, "sha256").hexdigest()
    report = {
        "baseline_community_commit": COMMUNITY_BASELINE,
        "wheel_source_commit": args.source_commit,
        "wheel_sha256": wheel_digest,
        "grafx_version": okto_grafx.__version__,
        "scope": "Physical tables, embedding spaces and recovery contracts opened read-only on copies.",
        "inputs": {name: home.as_posix() for name, home in inputs.items()},
        "homes": homes,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.catalog_output:
        args.catalog_output.write_text(json.dumps(definitions, sort_keys=True) + "\n", encoding="utf-8")
    print("Grafx catalog definitions preserved across baseline, installed and restored homes")


if __name__ == "__main__":
    main()
