"""Review pinned gates and helpers for KG recovery and graph transactions."""

import json

from audit_lite_declarations import compare_declaration, declaration_destination, source_declarations
from lite_baseline_inventory import BASELINES, tree_files
from lite_evidence_gate_inventory import REPORT as EVIDENCE_REVIEW
from lite_gate_call_inventory import REPORT as CALL_REVIEW, DELIVERY_REVIEW, DIRECT_ROLES, RESOURCE_REVIEW
from lite_gate_review_tests import verify_gate_review_tests
from lite_governance_gate_inventory import REPORT as GOVERNANCE_REVIEW
from lite_projection_gate_inventory import REPORT as PROJECTION_REVIEW
from lite_relocate_sources import transform
from lite_validation_gate_inventory import REPORT as VALIDATION_REVIEW
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-kg-recovery-gate-candidate-review.json"
RECOVERY_REPLAY = "inventory/r5-kg-worker-recovery-replay.json"
CORE = "src/okto_pulse/core"
COMMUNITY = "src/okto_pulse/community"
REBUILD_AUDIT = f"{COMMUNITY}/adapters/rebuild_audit_storage.py"
MODULE_ROLES = {
    f"{CORE}/application/processors/consolidation.py": "consolidation_worker",
    f"{CORE}/ports/consolidation.py": "consolidation_contract",
    f"{CORE}/kg/backpressure.py": "queue_admission",
    f"{CORE}/kg/connectivity_guard.py": "graph_connectivity",
    f"{CORE}/kg/data_provider_ownership_gate.py": "graph_provider_ownership",
    f"{CORE}/kg/global_discovery_recovery.py": "recovery_orchestration",
    f"{CORE}/kg/interfaces/graph_transaction.py": "graph_transaction_contract",
    f"{CORE}/kg/primitives.py": "graph_operation_authority",
    f"{CORE}/kg/rebuild_service.py": "graph_rebuild",
    f"{CORE}/kg/rebuild_sources.py": "rebuild_source_selection",
    f"{CORE}/kg/schema_import_classification_gate.py": "graph_schema_governance",
    f"{CORE}/kg/scoring.py": "graph_scoring",
    f"{CORE}/kg/transaction.py": "graph_transaction",
    f"{COMMUNITY}/adapters/global_discovery_recovery_worker.py": "recovery_worker",
    f"{COMMUNITY}/adapters/global_operation_gate.py": "global_operation_admission",
    f"{COMMUNITY}/adapters/grafx_commit_provenance.py": "graph_commit_provenance",
    f"{COMMUNITY}/adapters/grafx_database_pool.py": "grafx_pool_admission",
    f"{COMMUNITY}/adapters/grafx_graph_store.py": "grafx_graph_persistence",
    f"{COMMUNITY}/adapters/grafx_graph_transaction.py": "grafx_graph_transaction",
    f"{COMMUNITY}/adapters/grafx_ranked_search.py": "grafx_ranked_search",
    REBUILD_AUDIT: "rebuild_audit_persistence",
    f"{COMMUNITY}/adapters/rebuild_effects.py": "rebuild_reconciliation",
}
MODULE_DELTAS = {
    f"{CORE}/kg/primitives.py": "M01/M02/M11/R08/K15/K17",
    f"{COMMUNITY}/adapters/grafx_database_pool.py": "M01/M11/K17/A39",
}
SUITES = {
    "core": (
        "upstream.core.tests.test_kg_backpressure", "upstream.core.tests.test_kg_connectivity_guard",
        "upstream.core.tests.test_kg_rebuild_service", "upstream.core.tests.test_kg_transaction",
        "upstream.core.tests.test_kg_attestation_boost_scoring",
        "upstream.core.tests.test_consolidation_post_commit_transaction_recovery",
    ),
    "community": (
        "tests.test_global_discovery_recovery_worker_failures", "tests.test_grafx_graph_transaction",
        "tests.test_f06_community_rebuild_effects", "tests.test_af27_rebuild_audit_storage_adapter",
        "tests.test_grafx_transaction_orchestrator",
    ),
}


def kg_recovery_gate_review(root, candidates, bindings, matrix, entries, commit):
    reviewed = set()
    for report, fields in (
        (CALL_REVIEW, ("candidates",)), (RESOURCE_REVIEW, ("semantics", "declarations")),
        (DELIVERY_REVIEW, ("semantics", "declarations")), (GOVERNANCE_REVIEW, ("review", "declarations")),
        (VALIDATION_REVIEW, ("review", "declarations")), (EVIDENCE_REVIEW, ("review", "declarations")),
        (PROJECTION_REVIEW, ("review", "declarations")),
    ):
        data = json.loads((root / report).read_bytes())
        for field in fields:
            data = data[field]
        reviewed.update(data)
    remaining = {key: row for key, row in candidates.items() if key not in reviewed
                 and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)}
    selected = {key: row for key, row in remaining.items() if row["path"] in MODULE_ROLES}
    if set(MODULE_ROLES) != {row["path"] for row in selected.values()}:
        raise ValueError("KG recovery review modules differ from the pinned candidate scope")
    baseline = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files(commit)
    archives = json.loads((root / RECOVERY_REPLAY).read_bytes())
    installed_commit = archives["wheel_source_commit"]
    installed = tree_files(installed_commit)
    originals = {(row["repository"], row["path"]): baseline[row["repository"]][row["path"]][1]
                 for row in selected.values()}
    destinations = {(row["repository"], row["path"]): declaration_destination(row) for row in selected.values()}
    targets = {path: current[path][1] for path in destinations.values()}
    if any(installed[path][1] != oid for path, oid in targets.items()):
        raise ValueError("The reviewed KG modules differ from the installed worker recovery source")
    blobs = read_blobs(set(originals.values()) | set(targets.values()))
    modules, before, after = {}, {}, {}
    for (edition, path), oid in sorted(originals.items()):
        target = destinations[edition, path]
        active = blobs[targets[target]]
        relocated = transform(blobs[oid])
        if path == REBUILD_AUDIT:
            relocated = relocated.replace(b'version("okto-pulse-core")', b'version("okto-pulse-lite")')
        identical = relocated == active
        relocation_only = path not in MODULE_DELTAS
        if identical != relocation_only:
            raise ValueError(f"Unexpected module delta in the KG recovery scope: {path}")
        evidence = {"role": MODULE_ROLES[path], "git_blob": oid,
                    "lite_path": target, "lite_blob": targets[target], "relocation_match": identical}
        if not identical:
            identity = f"files:{edition}:{path}"
            row = matrix[identity]
            if row["disposition"] != "MODIFY" or row["authority"] != MODULE_DELTAS[path] or not entries[identity]["evidence"]:
                raise ValueError(f"Contextual module delta has no reviewed matrix authority: {identity}")
            evidence["module_authority"] = row["authority"]
        modules[f"files:{edition}:{path}"] = evidence
        before[edition, path] = source_declarations(relocated, path)
        after[target] = source_declarations(active, target)
    declarations = {}
    for key, row in sorted(selected.items()):
        location = row["repository"], row["path"]
        target = destinations[location]
        outcome, line = compare_declaration(row, before[location], after[target])
        if outcome != "unchanged_declaration" or matrix[key]["disposition"] != "KEEP":
            raise ValueError(f"KG recovery declaration no longer matches the pinned KEEP scope: {key}")
        declarations[key] = {"role": MODULE_ROLES[row["path"]], "git_blob": originals[location],
                             "lite_path": target, "lite_blob": targets[target], "lite_line": int(line)}
    return {
        "counts": {"previously_without_direct_binding_or_review": len(remaining), "modules": len(modules),
                   "declarations": len(declarations), "relocation_only_modules": sum(
                       row["relocation_match"] for row in modules.values()), "remaining": len(remaining) - len(declarations)},
        "installed_worker_replay": {"report": RECOVERY_REPLAY, "source_commit": installed_commit},
        "modules": modules, "declarations": declarations,
    }


def verify_kg_recovery_gate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = kg_recovery_gate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if review != report["review"]:
        raise ValueError("KG recovery evidence differs from the reviewed declarations and modules")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("KG recovery declaration evidence has missing or unrelated links")
    paths = sorted({row["lite_path"] for row in review["modules"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    return {**review["counts"], "passing_tests": passed}
