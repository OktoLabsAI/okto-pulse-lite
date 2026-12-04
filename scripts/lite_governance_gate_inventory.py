"""Review the pinned conformance tooling and application adapter declarations."""

import ast
from collections import Counter
import json

from audit_lite_declarations import compare_declaration, declaration_destination, source_declarations
from lite_baseline_inventory import BASELINES, tree_files
from lite_baseline_rest_handlers import reference
from lite_gate_call_inventory import REPORT as CALL_REVIEW, RESOURCE_REVIEW, DELIVERY_REVIEW, DIRECT_ROLES
from lite_gate_review_tests import verify_gate_review_tests
from lite_relocate_sources import transform
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-governance-gate-candidate-review.json"
CORE = "src/okto_pulse/core"
BOUNDARY = f"{CORE}/application/boundary"
SERVICE_CATALOG = f"{CORE}/application/service_catalog.py"
RELATIONAL_ADAPTER = "src/okto_pulse/community/adapters/relational_application.py"
FAKE_RELATIONAL = f"{CORE}/testing/fake_saas_relational.py"
FAKE_GRAPH = f"{CORE}/kg/providers/testing/memory_graph_store.py"
GRAPH_GATE = f"{BOUNDARY}/graph_runtime_surface_gate.py"
RELATIONAL_PORT = f"{CORE}/ports/relational_application.py"
APPLICATION_PORT = f"{CORE}/ports/application_services.py"

BOUNDARY_ROLES = {
    "imports_and_package_layout": (
        "gates", "core_settings_defaults_gate", "core_test_suite_import_gate", "af35_s2_relational_residue_gate",
        "relational_adapter_import_gate", "relational_residue_gate", "telemetry_import_gate",
        "packaging_ownership_gate", "persistence_edition_gate",
    ),
    "runtime_ownership_and_isolation": (
        "agent_secret_surface_gate", "global_discovery_consumer_gate", "graph_runtime_surface_gate",
        "lifecycle_fallback_gate", "mcp_credential_usage_gate", "mcp_runtime_ownership_gate",
        "query_scope_gate", "rebuild_audit_storage_gate", "runtime_worker_gate",
        "scheduler_control_symbol_gate", "singleton_gate", "source_read_consumer_gate", "storage_bypass_gate",
        "telemetry_edition_gate", "telemetry_product_ownership_gate", "telemetry_sender_ownership_gate",
        "telemetry_store_ownership_gate", "transport_session_factory_gate", "uow_session_gate",
    ),
    "adapter_composition_and_conformance": (
        "adapter_readiness_inventory", "af35_s3_rest_residual_manifest", "af35_s5_relational_final_gate",
        "capstone_conformance", "composition_gate", "port_conformance", "provider_backstop_matrix",
    ),
    "audit_reporting_and_execution": (
        "community_boundary_evidence", "community_smoke", "final_clean_core_orchestrator",
        "final_clean_core_runner", "readiness_aggregator", "report",
    ),
}
MODULE_ROLES = {
    **{f"{BOUNDARY}/{name}.py": role for role, names in BOUNDARY_ROLES.items() for name in names},
    SERVICE_CATALOG: "application_service_catalog",
    RELATIONAL_ADAPTER: "relational_adapter",
    FAKE_RELATIONAL: "relational_test_double",
    FAKE_GRAPH: "graph_test_double",
}
PORTS_BY_OWNER = {
    "CoreApplicationServiceCatalog": (APPLICATION_PORT, "ApplicationServiceCatalog"),
    "CoreAnalyticsOperations": (APPLICATION_PORT, "AnalyticsOperations"),
    "CommunityRelationalApplicationAdapter": (RELATIONAL_PORT, "RelationalApplicationAdapter"),
    "FakeSaaSRelationalApplicationAdapter": (RELATIONAL_PORT, "RelationalApplicationAdapter"),
    "CommunityPermissionPresetGateway": (RELATIONAL_PORT, "PermissionPresetGateway"),
    "_FakePermissionPresetGateway": (RELATIONAL_PORT, "PermissionPresetGateway"),
    "CommunityAgentAuthenticationGateway": (RELATIONAL_PORT, "AgentAuthenticationGateway"),
    "_FakeAgentAuthenticationGateway": (RELATIONAL_PORT, "AgentAuthenticationGateway"),
}
GRAPH_REPLACEMENTS = {
    "GraphRuntimeSurfaceGate._source_root": "GraphRuntimeSurfaceGate._core_root",
    "GraphRuntimeSurfaceGate._rel": "GraphRuntimeSurfaceGate._scan_targets",
}
SUITES = {
    "core": (
        "upstream.core.tests.test_boundary_audit_12", "upstream.core.tests.test_af20_import_boundary_governance",
        "upstream.core.tests.test_r05a_adapter_readiness_inventory",
        "upstream.core.tests.test_fcc07b_readiness_aggregator", "upstream.core.tests.test_r15a_boundary_evidence",
    ),
    "community": (
        "tests.test_af21_core_import_boundary", "tests.test_c3_adapter_contract", "tests.test_r05b_community_adapters",
    ),
    "graph": ("upstream.core.tests.test_af17_graph_runtime_store",),
}


def graph_replacement(symbol, declarations):
    replacement = GRAPH_REPLACEMENTS[symbol]
    method, = declarations[replacement]
    runner, = declarations["GraphRuntimeSurfaceGate.run"]
    calls = {reference(node.func) for node in ast.walk(runner) if isinstance(node, ast.Call)}
    if f"self.{replacement.rsplit('.', 1)[1]}" not in calls:
        raise ValueError(f"The graph boundary runner no longer calls {replacement}")
    if replacement.endswith("._scan_targets"):
        path_calls = [node for node in ast.walk(method) if isinstance(node, ast.Call) and reference(node.func) == "Path"]
        if not any(node.args and isinstance(node.args[0], ast.Constant)
                   and node.args[0].value == "okto_pulse/core" for node in path_calls):
            raise ValueError("The graph boundary scanner no longer preserves the tagged path labels")
    return {"symbol": replacement, "line": method.lineno}


def check_port_method(row, source, ports, port_blobs):
    owner, _, method = row["symbol"].rpartition(".")
    if owner not in PORTS_BY_OWNER:
        return None
    path, protocol = PORTS_BY_OWNER[owner]
    symbol = f"{protocol}.{method}"
    if symbol not in ports[path]:
        return None
    declared, = ports[path][symbol]
    if type(declared) is not type(source):
        raise ValueError(f"Port and implementation differ in async behavior: {row['id']}")
    return {"path": path, "symbol": symbol, "line": declared.lineno, "git_blob": port_blobs[path]}


def governance_gate_review(root, candidates, bindings, matrix, entries, commit):
    reviewed_elsewhere = set(json.loads((root / CALL_REVIEW).read_bytes())["candidates"])
    for path in (RESOURCE_REVIEW, DELIVERY_REVIEW):
        reviewed_elsewhere.update(json.loads((root / path).read_bytes())["semantics"]["declarations"])
    remaining = {key: row for key, row in candidates.items() if key not in reviewed_elsewhere
                 and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)}
    selected = {key: row for key, row in remaining.items() if row["path"] in MODULE_ROLES}
    if set(MODULE_ROLES) != {row["path"] for row in selected.values()}:
        raise ValueError("Governance review modules do not match the remaining candidate inventory")
    pins = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    tree = tree_files(commit)
    original = {(row["repository"], row["path"]): pins[row["repository"]][row["path"]][1]
                for row in selected.values()}
    targets = {declaration_destination(row): tree[declaration_destination(row)][1] for row in selected.values()}
    port_blobs = {path: pins["core"][path][1] for path in (APPLICATION_PORT, RELATIONAL_PORT)}
    blobs = read_blobs(set(original.values()) | set(targets.values()) | set(port_blobs.values()))
    ports = {path: source_declarations(blobs[oid], path) for path, oid in port_blobs.items()}
    before = {location: source_declarations(transform(blobs[oid]), location[1]) for location, oid in original.items()}
    after = {path: source_declarations(blobs[oid], path) for path, oid in targets.items()}
    review = {}
    for key, row in sorted(selected.items()):
        location = row["repository"], row["path"]
        path = declaration_destination(row)
        old = before[location]
        current = after[path]
        outcome, line = compare_declaration(row, old, current)
        pinned, = [node for node in old[row["symbol"]] if node.lineno == int(row["line"])]
        item = {
            "role": MODULE_ROLES[row["path"]], "git_blob": original[location],
            "lite_path": path, "lite_blob": targets[path], "lite_line": int(line) if line else None,
            "comparison": outcome,
        }
        port = check_port_method(row, pinned, ports, port_blobs)
        if port:
            item["baseline_port"] = port
        if outcome != "unchanged_declaration":
            disposition = matrix[key]
            evidence = sorted(set(entries[key]["evidence"]) - {REPORT})
            if disposition["disposition"] != "MODIFY" or not evidence:
                raise ValueError(f"Governance declaration delta lacks matrix authority or prior evidence: {key}")
            item.update(authority=disposition["authority"], prior_evidence=evidence)
            if outcome == "missing_declaration" and row["path"] == GRAPH_GATE and row["symbol"] in GRAPH_REPLACEMENTS:
                item["replacement"] = graph_replacement(row["symbol"], current)
            elif outcome != "changed_declaration":
                raise ValueError(f"Unreviewed governance declaration delta: {key} ({outcome})")
        review[key] = item
    return {
        "counts": {
            "previously_without_direct_binding_or_review": len(remaining),
            "modules": len(original), "declarations": len(review), "remaining": len(remaining) - len(review),
            "comparisons": dict(sorted(Counter(row["comparison"] for row in review.values()).items())),
            "with_port_declaration": sum("baseline_port" in row for row in review.values()),
        },
        "declarations": review,
    }


def verify_governance_gate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = governance_gate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if report["review"] != review:
        raise ValueError("Governance gate evidence differs from the pinned declarations or current authority")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("Governance gate evidence has missing or unrelated inventory links")
    paths = sorted({row["lite_path"] for row in review["declarations"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    return {**review["counts"], "passing_tests": passed}
