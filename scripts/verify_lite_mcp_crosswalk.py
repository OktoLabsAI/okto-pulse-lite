"""Compare the pinned tool inventory, installed contracts and crosswalk."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import csv
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import routing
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
HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
DELIVERY_DESCRIPTIONS = {f"/properties/{field}/description" for field in (
    "completeness", "completeness_justification", "conclusion",
)}
DEPENDENCY_HISTORY_PROPERTIES = {f"/properties/{field}" for field in (
    "source_edition_on_create", "source_edition_on_remove", "source_title_on_create",
    "source_title_on_remove", "target_edition_on_remove", "target_title_on_remove",
)}
DERIVATION_RESOURCE_PROPERTIES = {f"/properties/{field}" for field in (
    "mockup_ids", "architecture_design_ids", "architecture_propagation_mode",
)}
REST_SCHEMA_DELTAS = {
    "BoardSettings": ("M03/M08/R02", {
        "/properties/allow_agent_self_answering/default", "/properties/reviewer_separation_mode/default",
    }),
    "BugCognitiveClosureEvaluateRequest": ("M02/M11/M14/R08/K17", {
        "/properties/evidence/additionalProperties", "/properties/evidence/anyOf", "/properties/evidence/type",
    }),
    "CardMove": ("M07/M08/R05", DELIVERY_DESCRIPTIONS),
    "CoverageObligationDTO": ("M10/K17", {
        "/properties/decision_proof_refs", "/properties/decision_status",
    }),
    "DeliveryReportMove": ("M07/M08/R05", DELIVERY_DESCRIPTIONS),
    "DeriveIdeationSpecRequest": ("M02/R08/K09/K17/A1-10", DERIVATION_RESOURCE_PROPERTIES),
    "DeriveSpecKnowledgeRequest": ("M02/R08/K09/K17/A1-10", DERIVATION_RESOURCE_PROPERTIES | {"/description"}),
    "GuidelineRevisionPatchRequest": ("A1-12", {"/properties/metrics"}),
    "LineagePathStep": ("M07", {"/properties/relation/enum"}),
    "PreviewGuidelineImpactRequest": ("A1-12", {"/properties/proposed_metric_threshold_overrides"}),
    "RequestSemanticWaiverRequest": ("M02/R08/A1-12", {"/required"}),
    "RequirementLintAssessmentInput": ("M02/K17", {"/properties/evaluated_rule_count"}),
    "ResearchDecisionWriteRequest": ("M02/R08/K17/A1-04", {"/properties/expected_refinement_version"}),
    "RetireGuidelineRequest": ("M02/R08/A1-12", {
        "/properties/retirement_id/anyOf", "/properties/retirement_id/maxLength",
        "/properties/retirement_id/minLength", "/properties/retirement_id/type", "/required",
    }),
    "ScenarioEvidenceExecutionRequest": ("M02/R08/K15/K17", {"/description", "/properties/replay"}),
    "SpecDependencyListItemResponse": ("M02/M03/M08/R08/K15/K17", DEPENDENCY_HISTORY_PROPERTIES),
    "SpecDependencyRecordResponse": ("M02/M03/M08/R08/K15/K17", DEPENDENCY_HISTORY_PROPERTIES),
    "SpecValidationConclusionResponse": ("M03/M04/M08/R01/A1-06", {"/properties/spec_status/enum"}),
}
GUIDELINE_SCHEMA_REPLACEMENTS = {
    f"{component}-{direction}": "A1-12/A1-13"
    for component in ("GuidelineExportAggregateV3", "GuidelineExportRevisionV3", "GuidelineExportV3Request")
    for direction in ("Input", "Output")
}
GUIDELINE_SCHEMA_REPLACEMENTS["GuidelineMetricRequest"] = "A1-12"


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


async def reject_dispatch(*_args, **_kwargs):
    raise AssertionError("Catalog inspection must not dispatch tools or open a unit of work")


async def measure_registries() -> tuple[dict, dict, dict, set[str], dict[str, str]]:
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
        app = create_community_app()
        route_contexts = getattr(routing, "iter_route_contexts", None)
        if route_contexts is None:
            api_routes = [route for route in app.routes if isinstance(route, routing.APIRoute)]
        else:
            api_routes = [
                context for context in route_contexts(app.routes)
                if isinstance(context.original_route, routing.APIRoute)
            ]
        route_counts = Counter(
            f"{method}:{route.path}"
            for route in api_routes
            for method in route.methods
        )
        if duplicates := sorted(route for route, count in route_counts.items() if count > 1):
            raise ValueError(f"Duplicate installed REST registrations: {duplicates}")
        registered_routes = set(route_counts)
        framework_routes = {
            f"{method}:{route.path}": route.endpoint.__name__
            for route in app.routes
            if getattr(getattr(route, "endpoint", None), "__module__", None) == "fastapi.applications"
            for method in route.methods
        }
        return native_schemas, public, app.openapi(), registered_routes, framework_routes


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


def openapi_operations(document: dict) -> dict[str, dict]:
    return {
        f"{method.upper()}:{path}": operation
        for path, path_item in document["paths"].items()
        for method, operation in path_item.items() if method in HTTP_METHODS
    }


def pointer_value(document: dict, pointer: str):
    value = document
    for segment in pointer[1:].split("/"):
        value = value[segment.replace("~1", "/").replace("~0", "~")]
    return value


def resolve_local_references(value, document: dict, stack: tuple[str, ...] = ()):
    if isinstance(value, list):
        return [resolve_local_references(item, document, stack) for item in value]
    if not isinstance(value, dict):
        return value
    if "$ref" not in value:
        return {key: resolve_local_references(item, document, stack) for key, item in value.items()}
    ref = value["$ref"]
    if not ref.startswith("#/components/") or ref in stack or len(value) != 1:
        raise ValueError(f"Cannot compare changed reference {ref} safely")
    target = pointer_value(document, ref[1:])
    return resolve_local_references(target, document, (*stack, ref))


def schema_field_changes(before: dict, after: dict, pointers: list[str]) -> list[dict]:
    fields = []
    for pointer in pointers:
        field = {"pointer": pointer}
        for side, schema in (("before", before), ("after", after)):
            try:
                field[side] = pointer_value(schema, pointer)
            except KeyError:
                pass
        fields.append(field)
    return fields


def check_code_traceability_field_bindings(root: Path, installed: dict) -> dict:
    inventory = root / "inventory"
    captured = read_json(inventory / "r5-code-traceability-transport-crosswalk.json")["operations"]
    pinned = read_json(inventory / "baseline-mcp-schemas.json")
    diffs = read_json(root / "contracts/migration/baseline-schema-diffs.json")
    aliases = {"selector_kind": "body.selector.kind", "supersedes_evidence_id": "path.evidence_id"}
    verified = {}
    for name, entry in sorted(captured.items()):
        if entry["formal_receipt_operation"]:
            continue
        route = entry["rest"]
        operation = installed["paths"][route["path"]][route["method"].lower()]
        mapping = diffs[name]["rest_field_mapping"]
        if mapping.keys() != pinned[name]["published_input_schema"]["properties"].keys():
            raise ValueError(f"Code Traceability mapping omitted published MCP fields for {name}")
        if diffs[name]["rest_operations"] != [{key: route[key] for key in ("method", "path")}]:
            raise ValueError(f"Code Traceability mapping changed the retained route for {name}")

        declared = {
            f"{parameter['in']}.{parameter['name']}"
            for parameter in operation.get("parameters", ())
            if parameter["in"] in {"path", "query"}
        }
        if request_body := operation.get("requestBody"):
            body = request_body["content"]["application/json"]["schema"]
            body = pointer_value(installed, body["$ref"][1:]) if "$ref" in body else body
            for field, schema in body["properties"].items():
                if field == "selector":
                    selector = pointer_value(installed, schema["$ref"][1:]) if "$ref" in schema else schema
                    declared.update(f"body.selector.{child}" for child in selector["properties"])
                else:
                    declared.add(f"body.{field}")

        mapped = set(mapping.values())
        if mapped != declared or len(mapped) != len(mapping):
            raise ValueError(f"Code Traceability bindings differ for {name}: {sorted(declared ^ mapped)}")
        fields_with_wrong_names = sorted(
            key for key, address in mapping.items()
            if address.rsplit(".", 1)[-1] != key and aliases.get(key) != address
        )
        if fields_with_wrong_names:
            raise ValueError(f"Code Traceability bindings differ for {name}: {fields_with_wrong_names}")
        verified[name] = {"method": route["method"], "path": route["path"], "input_fields": len(mapped)}
    return verified


def check_rest_contract(
    root: Path, installed: dict, registered_routes: set[str], framework_routes: dict[str, str],
) -> dict:
    baseline_path = root / "inventory" / "baseline-openapi.json"
    baseline = read_json(baseline_path)
    original, candidate = openapi_operations(baseline), openapi_operations(installed)
    with (root / "CHANGE_MATRIX.csv").open(encoding="utf-8", newline="") as stream:
        matrix = {row["id"]: row for row in csv.DictReader(stream) if row["id"].startswith(ROUTE_PREFIXES)}
    source_registrations = {
        key.removeprefix(ROUTE_PREFIXES[0]) for key in matrix if key.startswith(ROUTE_PREFIXES[0])
    }
    source_operation_keys = {route.replace(":path}", "}"): route for route in source_registrations}
    with (root / "inventory/api_routes.csv").open(encoding="utf-8", newline="") as stream:
        baseline_framework = {
            f"{row['method']}:{row['route']}": row["handler"] for row in csv.DictReader(stream)
            if row["repository"] == "dependency"
        }
    if framework_routes != baseline_framework:
        changed_framework = sorted(
            key for key in framework_routes.keys() | baseline_framework.keys()
            if framework_routes.get(key) != baseline_framework.get(key)
        )
        raise ValueError(f"Changed framework REST registrations: {changed_framework}")
    expected_additions = {
        key.removeprefix(ROUTE_PREFIXES[1]) for key in matrix if key.startswith(ROUTE_PREFIXES[1])
        if matrix[key]["disposition"] == "MODIFY"
    }
    if removed := sorted(source_registrations - registered_routes):
        raise ValueError(f"Missing installed REST registrations: {removed}")
    if unexpected := sorted(registered_routes - source_registrations - expected_additions):
        raise ValueError(f"Installed REST registrations without matrix entries: {unexpected}")
    if missing := sorted(original.keys() - candidate.keys()):
        raise ValueError(f"Baseline REST operations missing from OpenAPI: {missing}")

    added = candidate.keys() - original.keys()
    if added != expected_additions:
        raise ValueError(f"Added OpenAPI operations differ from the matrix: {sorted(added ^ expected_additions)}")
    changed = {}
    for key in sorted(original):
        pointers = changed_paths(original[key], candidate[key])
        if not pointers:
            continue
        row = matrix[f"{ROUTE_PREFIXES[0]}{source_operation_keys[key]}"]
        equivalent = None
        if row["disposition"] == "KEEP":
            resolved = resolve_local_references(original[key], baseline)
            if resolved != resolve_local_references(candidate[key], installed):
                raise ValueError(f"Changed KEEP REST contract: {key} {pointers}")
            equivalent = sha256(json.dumps(resolved, sort_keys=True).encode()).hexdigest()
        elif row["disposition"] != "MODIFY" or row["authority"] in ("", "DEFAULT KEEP"):
            raise ValueError(f"Changed REST operation has no declared authority: {key}")
        changed[key] = {"pointers": pointers, "disposition": row["disposition"], "authority": row["authority"]}
        if equivalent:
            changed[key]["identical_resolved_contract_sha256"] = equivalent

    original_schemas = baseline["components"]["schemas"]
    candidate_schemas = installed["components"]["schemas"]
    schema_removals = original_schemas.keys() - candidate_schemas.keys()
    if schema_removals != GUIDELINE_SCHEMA_REPLACEMENTS.keys():
        raise ValueError(f"Unreconciled REST component removals: {sorted(schema_removals ^ GUIDELINE_SCHEMA_REPLACEMENTS.keys())}")
    schema_changes = {}
    for key in sorted(original_schemas.keys() & candidate_schemas.keys()):
        pointers = changed_paths(original_schemas[key], candidate_schemas[key])
        if not pointers:
            continue
        authority, expected = REST_SCHEMA_DELTAS.get(key, (None, set()))
        if set(pointers) != expected:
            raise ValueError(f"Unreconciled REST schema changes in {key}: {sorted(set(pointers) ^ expected)}")
        schema_changes[key] = {
            "authority": authority,
            "fields": schema_field_changes(original_schemas[key], candidate_schemas[key], pointers),
        }
    approved_decision_fields = read_json(
        root / "inventory" / "r5-decision-coverage-transport-verification.json"
    )["openapi"]["added_optional_properties"]
    coverage = candidate_schemas["CoverageObligationDTO"]
    for field, approved in approved_decision_fields.items():
        if coverage["properties"].get(field) != approved or field in coverage["required"]:
            raise ValueError(f"Changed approved optional Decision coverage field: {field}")
    if baseline["components"].get("securitySchemes") != installed["components"].get("securitySchemes"):
        raise ValueError("REST security scheme declarations differ from the baseline")

    return {
        "baseline_openapi_sha256": sha256(baseline_path.read_bytes()).hexdigest(),
        "baseline_openapi_canonical_sha256": sha256(json.dumps(baseline, sort_keys=True).encode()).hexdigest(),
        "installed_openapi_canonical_sha256": sha256(json.dumps(installed, sort_keys=True).encode()).hexdigest(),
        "baseline_route_registrations": len(source_registrations),
        "installed_route_registrations": len(registered_routes),
        "framework_registrations": dict(sorted(framework_routes.items())),
        "baseline_route_registrations_including_framework": len(source_registrations) + len(baseline_framework),
        "installed_route_registrations_including_framework": len(registered_routes) + len(framework_routes),
        "preserved_registrations_outside_openapi": sorted(
            registration for key, registration in source_operation_keys.items() if key not in original
        ),
        "baseline_operations": len(original), "installed_operations": len(candidate),
        "removed_operations": [],
        "added_operations": {key: matrix[f"{ROUTE_PREFIXES[1]}{key}"]["authority"] for key in sorted(added)},
        "changed_operations": changed,
        "baseline_schema_count": len(original_schemas), "installed_schema_count": len(candidate_schemas),
        "added_schemas": sorted(candidate_schemas.keys() - original_schemas.keys()),
        "removed_schema_names": GUIDELINE_SCHEMA_REPLACEMENTS,
        "changed_schemas": schema_changes,
        "verified_code_traceability_input_bindings": check_code_traceability_field_bindings(root, installed),
        "security_schemes_identical": True,
    }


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
    parser.add_argument("--rest-report", type=Path)
    args = parser.parse_args()
    native, public, openapi, routes, framework_routes = asyncio.run(measure_registries())
    report = check_crosswalk(args.source_root, native, public, openapi["paths"])
    with args.wheel.open("rb") as stream:
        wheel_digest = file_digest(stream, "sha256").hexdigest()
    provenance = {
        "baseline_core_commit": CORE_BASELINE,
        "baseline_community_commit": COMMUNITY_BASELINE,
        "wheel_source_commit": args.source_commit,
        "wheel_sha256": wheel_digest,
    }
    report.update({
        **provenance,
        "scope": "Registry, schemas, crosswalk references and installed REST registration. No tool or REST handler dispatched.",
    })
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Checked all {report['baseline_tool_count']} pinned names and {len(report['public_tools'])} installed public tools")
    if args.rest_report:
        rest = check_rest_contract(args.source_root, openapi, routes, framework_routes)
        rest.update({
            **provenance,
            "scope": "Installed route registration and OpenAPI declarations. No application lifespan or HTTP handlers were invoked.",
        })
        args.rest_report.write_text(json.dumps(rest, indent=2) + "\n", encoding="utf-8")
        print(f"Checked {rest['installed_route_registrations']} installed REST registrations")


if __name__ == "__main__":
    main()
