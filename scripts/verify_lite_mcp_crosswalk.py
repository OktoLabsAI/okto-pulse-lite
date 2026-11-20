"""Compare the pinned tool inventory, installed registries and crosswalk."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import csv
from hashlib import file_digest
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastmcp import Client

from core import configure_settings
from core.mcp import server
from core.runtime_context import RuntimeValueRegistry, runtime_value_scope
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.mcp_host import CommunityMcpHostProvider
from pulse_lite.adapters.resources import register_and_freeze_community_resource_catalog
from pulse_lite.config import CommunitySettings
from pulse_lite.main import create_community_app


CORE_BASELINE = "58d9f64b18e46951eb86aecd2df38d7c6c5a99f5"
COMMUNITY_BASELINE = "d2bfa4d235dfc4e522fcb94588fe9640c2795cad"
ROUTE_PREFIXES = ("api_routes:community:", "api_routes:lite:")
REST_ROUTE_FIELDS = ("rest_name_match_candidates", "rest_shared_use_case_routes", "rest_verified_routes")


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


async def reject_dispatch(*_args, **_kwargs):
    raise AssertionError("Catalog inspection must not dispatch tools or open a unit of work")


async def measure_registries() -> tuple[dict, dict, dict]:
    with TemporaryDirectory(prefix="pulse-lite-mcp-crosswalk-") as tmp:
        # This entry point runs in its own interpreter. All writable paths resolve
        # inside the disposable home even if the shell configures another store.
        for name in ("DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "DATA_DIR_ORIGIN"):
            os.environ.pop(name, None)
        os.environ.update(DATA_DIR=tmp, KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false")
        settings = CommunitySettings(_env_file=None)
        with runtime_value_scope(RuntimeValueRegistry()) as registry:
            configure_settings(settings)
            transaction = register_and_freeze_community_resource_catalog(registry)
            resources, identity = transaction.require_frozen_projection()
            native_host = CommunityMcpHostProvider().materialize_catalog(
                server.mcp, resource_catalog=resources, projection_identity=identity,
            )
            transaction.commit()
            registered = await server.mcp.get_tools()
            native = await native_host.get_tools()
            if registered.keys() != native.keys():
                raise ValueError("Native registry and native host advertise different keys")
            native_schemas = {
                name: {
                    "core_input_schema": registered[name].parameters,
                    "published_input_schema": tool.parameters,
                    "published_output_schema": tool.output_schema,
                }
                for name, tool in native.items()
            }

        public_host = build_lite_mcp_host(reject_dispatch, reject_dispatch)
        async with Client(public_host) as client:
            tools = await client.list_tools()
        public = {tool.name: {"input": tool.inputSchema, "output": tool.outputSchema} for tool in tools}
        if len(tools) != len(public):
            raise ValueError("The Lite listener advertises duplicate tools")
        return native_schemas, public, create_community_app().openapi()["paths"]


def changed_paths(before, after, prefix: str = "") -> list[str]:
    if before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        changed = []
        for key in sorted(before.keys() | after.keys()):
            escaped = key.replace("~", "~0").replace("/", "~1")
            path = f"{prefix}/{escaped}"
            if key not in before or key not in after:
                changed.append(path)
            else:
                changed.extend(changed_paths(before[key], after[key], path))
        return changed
    return [prefix]


def check_crosswalk(root: Path, native: dict, public: dict, routes: dict) -> dict:
    with (root / "MCP_TOOL_CROSSWALK.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    baseline = read_json(root / "inventory" / "baseline-mcp-schemas.json")
    if len(rows) != len(baseline) or {row["old_tool"] for row in rows} != baseline.keys():
        raise ValueError("The crosswalk does not enumerate each pinned MCP tool exactly once")
    if native.keys() != baseline.keys():
        raise ValueError(f"Native names differ from the pinned catalog: {sorted(native.keys() ^ baseline.keys())}")

    schema_dir = root / "contracts" / "migration"
    expected_public = {path.name.removesuffix(".input.schema.json") for path in schema_dir.glob("pulse_*.input.schema.json")}
    if public.keys() != expected_public or len(public) != 19 or public.keys() & native.keys():
        raise ValueError("Lite's 19 public tool contracts differ from the packaged schemas or leak a native name")
    for name, directions in public.items():
        for direction, schema in directions.items():
            if schema != read_json(schema_dir / f"{name}.{direction}.schema.json"):
                raise ValueError(f"Advertised {direction} schema differs for {name}")

    stated_rest_destinations = {}
    rest_without_route_candidate = []
    formal_removals = []
    changes = {}
    for row in rows:
        name, destination = row["old_tool"], row["destination"]
        if row["schema_baseline"] != f"baseline-mcp-schemas.json#/{name}":
            raise ValueError(f"Broken pinned schema reference for {name}")
        if destination == "REST/UI-only":
            if not any(json.loads(row[field]) for field in REST_ROUTE_FIELDS):
                rest_without_route_candidate.append(name)
        elif destination == "FORMAL_REMOVAL":
            if "R03" not in row["authority"].split("/"):
                raise ValueError(f"Missing formal removal authority for {name}")
            formal_removals.append(name)
        elif destination not in public:
            raise ValueError(f"Unknown installed MCP destination for {name}: {destination}")
        for route in json.loads(row["rest_verified_routes"]):
            if destination == "FORMAL_REMOVAL" or not route.startswith(ROUTE_PREFIXES):
                raise ValueError(f"Invalid REST route identifier for {name}: {route}")
            _, _, method, path = route.split(":", 3)
            if method.lower() not in routes.get(path, {}):
                raise ValueError(f"The installed OpenAPI omits {method} {path} for {name}")
            stated_rest_destinations.setdefault(name, []).append(f"{method} {path}")
        tool_changes = {
            section: pointers
            for section, current in native[name].items()
            if (pointers := changed_paths(baseline[name][section], current))
        }
        if tool_changes:
            changes[name] = tool_changes
    return {
        "baseline_tool_count": len(baseline),
        "native_tool_count": len(native),
        "unchanged_native_tool_schema_count": len(native) - len(changes),
        "native_schema_changes": changes,
        "public_tools": sorted(public),
        "destination_counts": dict(sorted(Counter(row["destination"] for row in rows).items())),
        "formal_removals": sorted(formal_removals),
        "installed_rest_routes_for_verified_destinations": stated_rest_destinations,
        "rest_ui_only_without_route_candidates": rest_without_route_candidate,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = check_crosswalk(args.source_root, *asyncio.run(measure_registries()))
    with args.wheel.open("rb") as stream:
        wheel_digest = file_digest(stream, "sha256").hexdigest()
    report.update({
        "baseline_core_commit": CORE_BASELINE,
        "baseline_community_commit": COMMUNITY_BASELINE,
        "wheel_source_commit": args.source_commit,
        "wheel_sha256": wheel_digest,
        "scope": "Registry, schemas, crosswalk references and installed REST registration. No tool or REST handler dispatched.",
    })
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Checked all {report['baseline_tool_count']} pinned names and {len(report['public_tools'])} installed public tools")


if __name__ == "__main__":
    main()
