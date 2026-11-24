"""Capture registered 0.4.3 contracts without running startup or opening a store."""

from __future__ import annotations

import argparse
import asyncio
from functools import partial
from importlib.metadata import version
import inspect
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from lite_baseline_inventory import ROOT, write_csv, write_json


def implementation(handler, source_roots: dict[str, Path]) -> tuple[str, str, int]:
    function = inspect.unwrap(handler)
    file_name = inspect.getsourcefile(function)
    if file_name is None:
        raise ValueError(f"Registered callback does not have source: {function}")
    path = Path(file_name).resolve()
    for edition, root in source_roots.items():
        if path.is_relative_to(root):
            return edition, path.relative_to(root).as_posix(), inspect.getsourcelines(function)[1]
    return "dependency", function.__module__, inspect.getsourcelines(function)[1]


async def mcp_contracts(output: Path, source_roots: dict[str, Path], settings) -> tuple[int, int]:
    from okto_pulse.community.adapters.mcp_host import CommunityMcpHostProvider
    from okto_pulse.community.adapters.resources import register_and_freeze_community_resource_catalog
    from okto_pulse.core import configure_settings
    from okto_pulse.core.mcp import server
    from okto_pulse.core.runtime_context import RuntimeValueRegistry, runtime_value_scope

    schemas = {}
    rows = []
    resources = {}
    with runtime_value_scope(RuntimeValueRegistry()) as registry:
        configure_settings(settings)
        transaction = register_and_freeze_community_resource_catalog(registry)
        frozen, identity = transaction.require_frozen_projection()
        host = CommunityMcpHostProvider().materialize_catalog(
            server.mcp, resource_catalog=frozen, projection_identity=identity,
        )
        transaction.commit()
        registered = await server.mcp.get_tools()
        published = await host.get_tools()
        if registered.keys() != published.keys():
            raise ValueError(f"Registry/transport mismatch: {registered.keys() ^ published.keys()}")
        for name, tool in sorted(registered.items()):
            exposed = published[name]
            edition, path, line = implementation(tool.fn, source_roots)
            if edition != "core":
                raise ValueError(f"Unexpected origin for MCP handler: {edition} {path}")
            schemas[name] = {
                "core_input_schema": tool.parameters,
                "published_input_schema": exposed.parameters,
                "published_output_schema": exposed.output_schema,
                "handler_return_annotation": str(inspect.signature(tool.fn).return_annotation),
            }
            rows.append({
                "id": f"mcp_tools:core:{name}",
                "name": name,
                "description": tool.description,
                "path": path,
                "line": line,
                "handler": inspect.unwrap(tool.fn).__qualname__,
                "enabled": str(tool.enabled).lower(),
                "admission": tool.admission_class.value,
                "schema": f"baseline-mcp-schemas.json#/{name}",
                "implementation_disposition": "KEEP",
                "catalog_delta": "M02/R08",
            })
        for resource in sorted((await host.get_resources()).values(), key=lambda item: str(item.uri)):
            resources[str(resource.uri)] = {
                "name": resource.name, "description": resource.description, "mime_type": resource.mime_type,
                "enabled": resource.enabled,
            }

    write_json(output / "baseline-mcp-schemas.json", schemas)
    write_json(output / "baseline-mcp-resources.json", resources)
    write_csv(output / "mcp_tools.csv", " ".join(rows[0]), rows)
    return len(rows), len(resources)


def registered_dependencies(route) -> list[str]:
    dependant = getattr(route, "dependant", None)
    pending = list(dependant.dependencies) if dependant is not None else []
    names = set()
    while pending:
        dependency = pending.pop()
        callback = inspect.unwrap(dependency.call)
        while isinstance(callback, partial):
            callback = inspect.unwrap(callback.func)
        owner = callback if inspect.isroutine(callback) or inspect.isclass(callback) else type(callback)
        names.add(f"{owner.__module__}.{owner.__qualname__}")
        pending.extend(dependency.dependencies)
    return sorted(names)


def rest_contracts(output: Path, source_roots: dict[str, Path]) -> tuple[int, int]:
    from okto_pulse.community.main import create_community_app

    app = create_community_app()
    openapi = app.openapi()
    paths = openapi["paths"]
    rows = []
    websocket_paths = []
    exposed = set()
    for route in app.routes:
        if not hasattr(route, "endpoint"):
            # Mounts are not OpenAPI operations. The asset tree is in files.csv.
            continue
        edition, path, line = implementation(route.endpoint, source_roots)
        methods = getattr(route, "methods", None)
        if methods is None:
            websocket_paths.append({
                "route": route.path, "repository": edition, "path": path,
                "line": line, "handler": route.endpoint.__name__,
            })
            continue
        route_path = getattr(route, "path_format", route.path)
        schema_visible = bool(getattr(route, "include_in_schema", False))
        dependencies = registered_dependencies(route)
        for method in sorted(methods):
            operation = paths.get(route_path, {}).get(method.lower())
            if (operation is not None) != schema_visible:
                raise ValueError(f"OpenAPI visibility disagrees with the registered route: {method} {route.path}")
            if operation is not None:
                exposed.add((route_path, method.lower()))
            rows.append({
                "id": f"api_routes:{edition}:{method}:{route.path}",
                "repository": edition, "path": path, "line": line,
                "method": method, "route": route.path,
                "handler": route.endpoint.__name__,
                "openapi_path": route_path,
                "include_in_schema": str(schema_visible).lower(),
                "operation_id": operation.get("operationId", "") if operation else "",
                "parameters": json.dumps(operation.get("parameters", [])) if operation else "",
                "request": json.dumps(operation.get("requestBody", {})) if operation else "",
                "responses": json.dumps(operation.get("responses", {})) if operation else "",
                "status": getattr(route, "status_code", None),
                "registered_dependencies": json.dumps(dependencies),
                "disposition": "KEEP",
            })
    expected = {(path, method) for path, operations in paths.items() for method in operations}
    if missing := expected - exposed:
        raise ValueError(f"OpenAPI operations not matched to a route: {sorted(missing)}")
    write_json(output / "baseline-openapi.json", openapi)
    write_json(output / "baseline-websockets.json", websocket_paths)
    write_csv(output / "api_routes.csv", " ".join(rows[0]), rows)
    return len(rows), len(websocket_paths)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "inventory")
    args = parser.parse_args()
    source_roots = {
        edition: (args.snapshots / directory).resolve(strict=True)
        for edition, directory in (("core", "okto-pulse-core"), ("community", "okto-pulse"))
    }
    sys.path[:0] = [str(path / "src") for path in source_roots.values()]
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="pulse-r5-baseline-") as sandbox:
        runtime = Path(sandbox)
        # A fresh process, empty working directory and explicit paths prevent
        # dotenv settings and the user installation from supplying any store.
        os.chdir(runtime)
        os.environ.update({
            "DATA_DIR": str(runtime / "data"),
            "DATABASE_URL": f"sqlite+aiosqlite:///{(runtime / 'fixture.db').as_posix()}",
            "UPLOAD_DIR": str(runtime / "uploads"),
            "METRICS_DIR": str(runtime / "metrics"),
            "KG_BASE_DIR": str(runtime / "graph"),
            "KG_EMBEDDING_MODE": "stub",
            "KG_CLEANUP_ENABLED": "false",
        })
        from okto_pulse import community, core
        from okto_pulse.community.config import CommunitySettings

        for edition, module in (("core", core), ("community", community)):
            if not Path(module.__file__).resolve().is_relative_to(source_roots[edition]):
                raise RuntimeError(f"Imported {edition} from outside the pinned snapshot")
        settings = CommunitySettings(_env_file=None)
        try:
            tools, resources = asyncio.run(mcp_contracts(args.output, source_roots, settings))
            routes, websocket_paths = rest_contracts(args.output, source_roots)
        finally:
            os.chdir(ROOT)
    result = {
        "python": sys.version.split()[0],
        "dependencies": {name: version(name) for name in ("fastapi", "fastmcp", "mcp", "pydantic")},
        "core_and_transport_tool_count": tools,
        "community_resource_count": resources,
        "http_route_method_count": routes,
        "websocket_route_count": websocket_paths,
        "scope": "Registration and contract introspection only. No app lifespan, store, or tools called.",
    }
    write_json(args.output / "baseline-contract-counts.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
