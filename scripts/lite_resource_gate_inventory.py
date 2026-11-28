"""Record the native Resource Gate declarations and their passing test suites."""

from collections import Counter
from hashlib import sha256
import json

from lite_baseline_inventory import BASELINES, git
from verify_lite_file_delta import destination
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


REPORT = "inventory/r5-resource-gate-candidate-review.json"
CORE_SERVICE = "src/okto_pulse/core/services/resource_gate.py"
COMMUNITY_ADAPTER = "src/okto_pulse/community/adapters/sqlalchemy_resource_gate_service.py"
REST_HANDLER = "src/okto_pulse/community/api/resource_gate.py"
MODULES = {
    ("core", CORE_SERVICE): "ResourceGateService.",
    ("community", COMMUNITY_ADAPTER): "CommunitySqlAlchemyResourceGateAdapter.",
    ("community", REST_HANDLER): "",
}
ROLES = {
    CORE_SERVICE: {
        "board_policy": (
            "is_spec_resource_task_coverage_required", "is_spec_architecture_required_for_validation",
        ),
        "architecture_enforcement": (
            "_architecture_findings_metadata", "_architecture_propagation_block",
            "_architecture_propagation_block_metadata", "_effective_architecture_refs",
            "_metadata_non_negative_int", "_metadata_run_block_reason",
            "_raise_architecture_findings_block", "_raise_architecture_propagation_block",
            "validate_or_raise_architecture_findings", "validate_or_raise_spec_architecture_validation_resource",
        ),
        "entity_completion": ("_remediation", "validate_entity_completion", "validate_or_raise_entity_completion"),
        "task_coverage": (
            "_coverage_obligation_refs", "validate_spec_resource_task_coverage",
            "validate_or_raise_spec_resource_task_coverage",
        ),
        "lineage_projection": (
            "_effective_resource_item", "_hydrate_effective_resource", "_legacy_resource_state_from_lineage_state",
            "_project_lineage_authority", "_project_resource_authority", "_resolve_resource_lineage",
            "_resolve_state", "_resource_identity_values", "_resource_label", "_source_ref_values",
            "_summary_from_lineage", "get_effective_resources", "get_summary",
        ),
        "not_applicable_command": (
            "_validate_entity_type", "_validate_resource_type", "_validate_source_channel",
            "clear_not_applicable", "mark_not_applicable",
        ),
        "adapter_delegation": (
            "__init__", "collect_refs", "collect_refs_metadata", "filter_inherited_refs",
            "filter_inherited_refs_metadata", "load_active_marks", "load_entity_ref", "load_entity_ref_metadata",
            "load_parent_refs", "load_parent_refs_metadata", "serialize_na_mark", "supports_metadata_lineage",
        ),
    },
    COMMUNITY_ADAPTER: {
        "relational_lookup": (
            "__init__", "_architecture_parent_column", "_artifact_ref", "_dump_model", "_isoformat",
            "_load_entity_ref", "_load_parent_refs", "_load_source_entity_ref", "_model_options",
            "_resource_identity_values", "_source_ref_values", "_validate_entity_type", "load_entity_ref",
            "load_parent_refs",
        ),
        "metadata_projection": (
            "_architecture_refs_metadata", "_assignment_ref_metadata", "_bounded_metadata_rows",
            "_json_array_metadata_rows", "_knowledge_refs_metadata", "_knowledge_scope_metadata",
            "_metadata_assignment_matches_ref", "_metadata_assignments_share_identity",
            "_metadata_is_local_spec_attachment", "_mockup_refs_metadata", "collect_refs_metadata",
            "filter_inherited_refs_metadata", "load_entity_ref_metadata", "load_parent_refs_metadata",
        ),
        "not_applicable_persistence": (
            "_deactivate_marks", "_load_active_marks", "_serialize_na_mark", "clear_not_applicable",
            "load_active_marks", "save_not_applicable", "serialize_na_mark",
        ),
        "task_coverage_lookup": (
            "_collect_task_resource_id_coverage", "_load_spec_task_cards",
            "collect_task_resource_id_coverage", "load_spec_task_cards",
        ),
        "resource_hydration": (
            "_active_knowledge_read", "_apply_physical_knowledge_authority", "_architecture_refs",
            "_assignment_ref", "_collect_refs", "_hydrate_architecture_ref", "_hydrate_effective_resource",
            "_hydrate_knowledge_ref", "_hydrate_mockup_ref", "_is_immediate_knowledge_parent",
            "_knowledge_refs", "_mockup_refs", "collect_refs", "filter_inherited_refs", "hydrate_effective_resource",
        ),
    },
    REST_HANDLER: {
        "rest_error": ("_resource_gate_exception",),
        "rest_summary": ("get_resource_gate_summary",),
        "rest_settings": ("update_resource_gate_board_settings",),
    },
}
SUITES = {
    "core": (
        "upstream.core.tests.test_resource_gate_service",
        "upstream.core.tests.test_resource_gate_na_inheritance",
        "upstream.core.tests.test_spec_resource_auto_propagation",
    ),
    "community": (
        "tests.test_resource_gate_metadata_only_adapter",
        "tests.test_ts_2215bcca_b7_selector_resource_gate_evidence",
        "tests.test_spec_planning_resource_parity",
    ),
}
RESOURCE_GATES = {
    "gate_contract:resource_gate",
    "gate_contract:spec_planning_architecture",
    "gate_contract:spec_planning_resource_coverage",
    "gate_contract:architecture_findings_closeout",
    "gate_contract:architecture_propagation_closeout",
}


def resource_gate_semantics(candidates, bindings, source_commit):
    modules = {}
    reviewed = {}
    for (edition, path), owner in MODULES.items():
        pinned = git("show", f"{BASELINES[edition][1]}:{path}")
        current_path = destination(edition, path)
        current = git("show", f"{source_commit}:{current_path}")
        relocated = pinned.replace(b"okto_pulse.core.", b"core.").replace(b"okto_pulse.community.", b"pulse_lite.")
        if current != relocated:
            raise ValueError(f"Resource Gate module differs after package relocation: {path}")
        modules[f"files:{edition}:{path}"] = {
            "baseline_sha256": sha256(pinned).hexdigest(), "lite_path": current_path,
            "lite_sha256": sha256(current).hexdigest(),
        }
        roles = {owner + name: role for role, names in ROLES[path].items() for name in names}
        selected = {key: row for key, row in candidates.items() if (row["repository"], row["path"]) == (edition, path)}
        if len(roles) != len(selected) or set(roles) != {row["symbol"] for row in selected.values()}:
            raise ValueError(f"Resource Gate source review differs from the pinned candidate set: {path}")
        for key, row in selected.items():
            direct = bindings["candidates"][key]
            reviewed[key] = {
                "role": roles[row["symbol"]], "git_blob": direct["git_blob"],
                "gate_contracts": direct["gate_contracts"], "rest_routes": direct["rest_routes"],
            }
    without_direct_binding = sum(not (row["gate_contracts"] or row["rest_routes"]) for row in reviewed.values())
    return {
        "modules": modules, "declarations": dict(sorted(reviewed.items())),
        "counts": {"modules": len(modules), "declarations": len(reviewed), "without_direct_binding": without_direct_binding},
    }


def resource_gate_test_counts(path, edition):
    observed = observe_junit(path)
    if any(outcomes != ["passed"] for outcomes in observed.values()):
        raise ValueError(f"Resource Gate tests contain a nonpassing variant for {edition}")
    counts = Counter(owner for owner, _ in observed)
    if counts.keys() != set(SUITES[edition]):
        raise ValueError(f"Resource Gate test report does not cover the expected suites for {edition}")
    return dict(sorted(counts.items()))


def verify_resource_gate_inventory(root, candidates, bindings, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    source_commit = report["source_commit"]
    semantic = resource_gate_semantics(candidates, bindings, source_commit)
    if report["semantics"] != semantic:
        raise ValueError("Recorded Resource Gate roles differ from the pinned declarations")
    related = semantic["declarations"].keys() | semantic["modules"].keys() | RESOURCE_GATES
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != related:
        raise ValueError("The Resource Gate review does not link to exactly its declarations, files and gates")
    suites = report["tests"]
    if suites.keys() != SUITES.keys() or any(run["counts"].keys() != set(SUITES[edition]) for edition, run in suites.items()):
        raise ValueError("The Resource Gate report omits a reviewed suite")
    paths = [item["lite_path"] for item in semantic["modules"].values()]
    paths.extend(owner.replace(".", "/") + ".py" for owners in SUITES.values() for owner in owners)
    if git("diff", "--name-only", source_commit, "--", *paths).strip():
        raise ValueError("The reviewed Resource Gate modules or tests differ from the tested revision")
    if verify_artifacts:
        verify_file(root, report["distribution_metadata"])
        for edition, evidence in suites.items():
            verify_file(root, evidence["log"])
            terminal = verify_file(root, evidence["terminal"]).read_text(encoding="utf-8-sig")
            if terminal.strip() != "0" or resource_gate_test_counts(verify_file(root, evidence["junit"]), edition) != evidence["counts"]:
                raise ValueError(f"Resource Gate execution differs from the recorded passing tests: {edition}")
    return {**semantic["counts"], "passing_tests": sum(sum(run["counts"].values()) for run in suites.values())}
