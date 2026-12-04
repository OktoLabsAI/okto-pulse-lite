"""Resolve the remaining pinned gate candidates and verify the census partition."""

import json

from audit_lite_declarations import (
    REVIEW_RECONCILIATION, compare_declaration, declaration_destination, source_declarations,
)
from lite_baseline_inventory import BASELINES, tree_files
from lite_evidence_gate_inventory import REPORT as EVIDENCE_REVIEW
from lite_gate_call_inventory import REPORT as CALL_REVIEW, DELIVERY_REVIEW, DIRECT_ROLES, RESOURCE_REVIEW
from lite_gate_review_tests import verify_gate_review_tests
from lite_governance_gate_inventory import REPORT as GOVERNANCE_REVIEW
from lite_kg_recovery_gate_inventory import REPORT as KG_REVIEW
from lite_projection_gate_inventory import REPORT as PROJECTION_REVIEW
from lite_relocate_sources import transform
from lite_validation_gate_inventory import REPORT as VALIDATION_REVIEW
from verify_lite_file_delta import read_blobs


REPORT = "inventory/r5-gate-candidate-final-review.json"
CORE = "src/okto_pulse/core"
COMMUNITY = "src/okto_pulse/community"
CORE_MODULE_ROLES = {
    "sdlc_and_delivery": (
        "application/delivery_errors", "application/history_pagination", "application/ideation_scope",
        "application/use_cases/allowed_transitions", "application/use_cases/card_crud",
        "application/use_cases/delivery_evidence", "application/use_cases/ideations_crud",
        "application/use_cases/operational_rest", "application/use_cases/refinements_crud",
        "application/use_cases/spec_crud", "application/use_cases/spec_dependencies",
        "domain/card_completion", "domain/delivery_assessment", "domain/delivery_selection",
        "domain/delivery_verification", "domain/effective_delivery_coverage", "domain/ownership",
        "domain/refinement_source_compatibility", "domain/spec_dependency",
        "infra/relational_lifecycle_decomposition", "models/delivery_evidence", "ports/delivery_ledger",
        "services/ambiguity_assessment", "services/bug_regression_scenarios", "services/gate_contracts",
        "services/main", "services/reviewer_separation", "services/spec_dependency",
        "services/spec_dependency_observability", "services/spec_structured_entities",
    ),
    "guideline_policy": (
        "application/use_cases/semantic_guideline_governance", "domain/guideline_impact",
        "domain/guideline_import_export", "domain/guideline_lifecycle", "domain/guideline_policy",
        "domain/guideline_semantic_exceptions", "domain/guideline_semantic_findings_v2",
        "domain/guideline_semantic_v2", "services/ska_observability",
    ),
    "knowledge_graph_and_resources": (
        "application/artifact_propagation", "application/kg_operations", "application/processors/deterministic_kg",
        "application/use_cases/kg_health", "application/use_cases/mcp_resource_stories", "domain/project_structure",
        "events/handlers/discovery_selector_cache", "events/handlers/kg_decay_tick", "mcp/kg_tools",
        "ports/knowledge_propagation", "services/application_kg", "services/architecture", "services/design_system",
        "services/discovery_selector_catalog", "services/effective_resource_propagation", "services/kg_health_service",
        "services/knowledge_propagation", "services/resource_gate_authority", "services/resource_gate_contracts",
        "services/spec_resource_propagation",
    ),
    "analytics_and_activity": (
        "application/use_cases/analytics_helpers", "ports/flow_health", "services/activity_log",
        "services/analytics_service", "services/flow_health", "services/flow_health_read_model",
    ),
    "transport_and_boundaries": (
        "application/purity_gate", "mcp/context_projection", "mcp/server", "ports/relational_boundary",
        "ports/relational_services", "ports/takedown_telemetry", "repositories/core_orm_import_gate",
        "repositories/relational_boundary_gate", "telemetry/event_schema_gate",
    ),
}
COMMUNITY_MODULE_ROLES = {
    "relational_workflow_and_export": (
        "adapters/logical_transfer_schema", "adapters/sqlalchemy_consolidation",
        "adapters/sqlalchemy_delivery_evidence", "adapters/sqlalchemy_entity_export",
        "adapters/sqlalchemy_spec_dependency", "adapters/sqlalchemy_structured_spec", "adapters/test_evidence",
        "api/boards",
    ),
    "guideline_policy": (
        "adapters/sqlalchemy_guideline_policy", "adapters/sqlalchemy_semantic_guideline_assessment",
        "adapters/sqlalchemy_semantic_guideline_v2",
    ),
    "knowledge_graph_and_resources": (
        "adapters/routed_board_graph_facades", "adapters/routed_graph_exploration",
        "adapters/routed_graph_transaction", "adapters/sqlalchemy_design_system",
        "adapters/sqlalchemy_knowledge_propagation",
    ),
    "transport_and_boundaries": (
        "adapters/credential_surface_gate", "adapters/mcp_host", "adapters/product_telemetry",
        "adapters/sqlalchemy_takedown_telemetry", "app", "config",
    ),
}
MODULE_ROLES = {
    f"{prefix}/{path}.py": role
    for prefix, groups in ((CORE, CORE_MODULE_ROLES), (COMMUNITY, COMMUNITY_MODULE_ROLES))
    for role, paths in groups.items()
    for path in paths
}
REVIEWED_CHANGES = {
    f"gate_candidates:core:{CORE}/services/architecture.py#ArchitectureDesignRepository._diagrams_for_validation":
        ("A1-10", REVIEW_RECONCILIATION),
    f"gate_candidates:core:{CORE}/services/effective_resource_propagation.py#propagate_effective_resources_to_spec":
        ("M02/M11/K09/A1-08", REVIEW_RECONCILIATION),
    f"gate_candidates:core:{CORE}/services/reviewer_separation.py#evaluate_decision_reviewer_separation":
        ("M03/M04/R02", REVIEW_RECONCILIATION),
    f"gate_candidates:community:{COMMUNITY}/adapters/credential_surface_gate.py#run_community_credential_surface_gate":
        ("M01/M12/M14/K17", "inventory/r5-lite-credential-surface-verification.json"),
}
SUITES = {
    "core": (
        "upstream.core.tests.test_architecture_propagation_enforcement",
        "upstream.core.tests.test_spec_resource_auto_propagation", "upstream.core.tests.test_decision_review",
    ),
    "community": (
        "tests.test_spec_b_knowledge_propagation_e2e", "tests.test_decision_review_transports",
        "tests.test_hnd2_credential_surface_gate",
    ),
}
PRIOR_REVIEWS = (
    (CALL_REVIEW, ("candidates",)), (RESOURCE_REVIEW, ("semantics", "declarations")),
    (DELIVERY_REVIEW, ("semantics", "declarations")), (GOVERNANCE_REVIEW, ("review", "declarations")),
    (VALIDATION_REVIEW, ("review", "declarations")), (EVIDENCE_REVIEW, ("review", "declarations")),
    (PROJECTION_REVIEW, ("review", "declarations")), (KG_REVIEW, ("review", "declarations")),
)


def full_candidate_review(root, candidates, bindings, matrix, entries, commit):
    prior = set()
    for file, fields in PRIOR_REVIEWS:
        document = json.loads((root / file).read_bytes())
        for field in fields:
            document = document[field]
        prior.update(document)
    if bindings["candidates"].keys() != candidates.keys() or prior - candidates.keys():
        raise ValueError("The gate source reviews do not cover the pinned candidate index")
    direct = {key for key, row in bindings["candidates"].items() if any(row[field] for field in DIRECT_ROLES)}
    remaining = {key: row for key, row in candidates.items() if key not in prior and key not in direct}
    if set(MODULE_ROLES) != {row["path"] for row in remaining.values()}:
        raise ValueError("The final gate candidate roles differ from the unreviewed modules")

    prior_deltas = json.loads((root / REVIEW_RECONCILIATION).read_bytes())["declarations"]
    pins = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    tree = tree_files(commit)
    originals = {(row["repository"], row["path"]): pins[row["repository"]][row["path"]][1]
                 for row in remaining.values()}
    targets = {declaration_destination(row): tree[declaration_destination(row)][1] for row in remaining.values()}
    blobs = read_blobs(set(originals.values()) | set(targets.values()))
    before = {location: source_declarations(transform(blobs[oid]), location[1]) for location, oid in originals.items()}
    after = {path: source_declarations(blobs[oid], path) for path, oid in targets.items()}
    declarations = {}
    changed = set()
    for key, row in sorted(remaining.items()):
        location = row["repository"], row["path"]
        target = declaration_destination(row)
        outcome, line = compare_declaration(row, before[location], after[target])
        if outcome not in {"unchanged_declaration", "changed_declaration"}:
            raise ValueError(f"Gate candidate remains unresolved: {key} ({outcome})")
        item = {"role": MODULE_ROLES[row["path"]], "git_blob": originals[location], "lite_path": target,
                "lite_blob": targets[target], "lite_line": int(line), "comparison": outcome}
        if outcome == "changed_declaration":
            authority, evidence = REVIEWED_CHANGES.get(key, (None, None))
            if (not authority or matrix[key]["disposition"] != "MODIFY" or matrix[key]["authority"] != authority
                    or evidence not in entries[key]["evidence"]):
                raise ValueError(f"Unreviewed gate candidate change: {key}")
            if evidence == REVIEW_RECONCILIATION:
                reviewed = prior_deltas[key]
                if (reviewed["current_blob"] != targets[target] or reviewed["authority"] != authority
                        or reviewed["outcome"] != "same_reviewed_declaration"):
                    raise ValueError(f"Source differs from the prior gate candidate review: {key}")
            item.update(authority=authority, prior_evidence=evidence)
            changed.add(key)
        declarations[key] = item
    if changed != REVIEWED_CHANGES.keys() or (direct | prior | declarations.keys()) != candidates.keys():
        raise ValueError("The final candidate inventory omits a tagged declaration or reviewed change")
    return {
        "counts": {"total": len(candidates), "direct_bindings": len(direct), "prior_reviews": len(prior - direct),
                   "final_review": len(declarations), "final_review_modules": len(originals),
                   "relocated_declarations": len(declarations) - len(changed), "authorized_changes": len(changed)},
        "declarations": declarations,
    }


def verify_final_gate_candidate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = full_candidate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if review != report["review"]:
        raise ValueError("Final gate candidate evidence differs from the tagged declarations")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("Final gate candidate evidence has missing or unrelated inventory links")
    paths = sorted({row["lite_path"] for row in review["declarations"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    return {**review["counts"], "passing_tests": passed}
