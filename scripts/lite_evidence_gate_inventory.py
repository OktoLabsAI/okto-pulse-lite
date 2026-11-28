"""Reconcile the pinned Code Evidence and cognitive gate declarations."""

import ast
from copy import deepcopy
import json
from pathlib import Path

from audit_lite_declarations import compare_declaration, declaration_destination, source_declarations
from lite_baseline_inventory import BASELINES, tree_files
from lite_gate_call_inventory import REPORT as CALL_REVIEW, DELIVERY_REVIEW, DIRECT_ROLES, RESOURCE_REVIEW
from lite_gate_review_tests import verify_gate_review_tests
from lite_governance_gate_inventory import REPORT as GOVERNANCE_REVIEW
from lite_relocate_sources import transform
from lite_validation_gate_inventory import REPORT as VALIDATION_REVIEW
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import verify_file


REPORT = "inventory/r5-evidence-cognitive-gate-candidate-review.json"
CORE = "src/okto_pulse/core"
COMMUNITY = "src/okto_pulse/community"
COGNITIVE = f"{CORE}/kg/cognitive_readiness.py"
DIAGNOSTIC = "CognitiveReadinessService.evaluate_artifact"
COMPLETION = "CognitiveReadinessService.evaluate_completion"
CLOSEOUT_REPLAY = "inventory/r5-card-cognitive-readiness-restart.json"
MODULES = {
    f"{CORE}/application/use_cases/code_traceability.py": "code_evidence_commands",
    f"{CORE}/application/use_cases/cognitive_readiness.py": "cognitive_readiness_commands",
    f"{CORE}/domain/code_traceability.py": "code_evidence_domain",
    f"{CORE}/kg/bug_cognitive_closure.py": "bug_cognitive_closure",
    f"{CORE}/kg/cognitive_closeout_gate.py": "cognitive_consolidation",
    COGNITIVE: "cognitive_readiness",
    f"{CORE}/mcp/code_traceability_tools.py": "tagged_code_evidence_tool_registration",
    f"{CORE}/ports/code_investigation.py": "code_investigation_port",
    f"{CORE}/services/code_investigation.py": "code_investigation",
    f"{CORE}/services/code_traceability_gate.py": "code_evidence_lifecycle_gate",
    f"{COMMUNITY}/adapters/sqlalchemy_code_traceability.py": "code_evidence_persistence",
    f"{COMMUNITY}/api/cognitive_action_center.py": "cognitive_action_center_http",
    f"{COMMUNITY}/commands/code_traceability_diagnostics.py": "code_evidence_diagnostics_cli",
}
SUITES = {
    "core": (
        "upstream.core.tests.test_code_traceability_gate", "upstream.core.tests.test_code_traceability_contracts",
        "upstream.core.tests.test_code_traceability_application",
        "upstream.core.tests.test_contextual_code_investigation_outcomes",
        "upstream.core.tests.test_cognitive_closeout_gate", "upstream.core.tests.test_cognitive_readiness_s1_2",
    ),
    "community": (
        "tests.test_code_traceability_persistence", "tests.test_code_traceability_transport_parity",
        "tests.test_cognitive_closeout_source_observation", "tests.test_kg_cognitive_source_adapter",
    ),
}
DIAGNOSTIC_READS = ("dead_letters", "canonical_debt", "ledger")
PROVIDER_CASES = {
    **{
        name: {"error": "readiness_source_unavailable", "status": 503, "reads": list(DIAGNOSTIC_READS[:index + 1])}
        for index, name in enumerate(DIAGNOSTIC_READS)
    },
    "evaluate_artifact": {"ready": True, "blocking": False, "tier": "ready", "reads": list(DIAGNOSTIC_READS)},
    "evaluate_completion": {"ready": True, "blocking": False, "tier": "ready", "reads": ["ledger"]},
}


def verify_diagnostic_delta(original, lite):
    before, = original[DIAGNOSTIC]
    after, = lite[DIAGNOSTIC]
    restored = deepcopy(after)
    index, = [index for index, node in enumerate(restored.body) if isinstance(node, ast.Try)]
    wrapper = restored.body[index]
    handler, = wrapper.handlers
    if len(wrapper.body) != len(DIAGNOSTIC_READS) or wrapper.orelse or wrapper.finalbody or (
        not isinstance(handler.type, ast.Name) or handler.type.id != "Exception"
    ):
        raise ValueError("The diagnostic error wrapper differs from the reviewed provider reads")
    restored.body[index:index + 1] = wrapper.body
    if ast.dump(restored) != ast.dump(before):
        raise ValueError("Cognitive diagnostics differ from the tag outside the provider error handling")
    before_completion, = original[COMPLETION]
    after_completion, = lite[COMPLETION]
    if ast.dump(before_completion) != ast.dump(after_completion):
        raise ValueError("The diagnostic provider change also modified completion")


def evidence_gate_review(root, candidates, bindings, matrix, entries, commit):
    reviewed = set()
    for path, fields in (
        (CALL_REVIEW, ("candidates",)), (RESOURCE_REVIEW, ("semantics", "declarations")),
        (DELIVERY_REVIEW, ("semantics", "declarations")), (GOVERNANCE_REVIEW, ("review", "declarations")),
        (VALIDATION_REVIEW, ("review", "declarations")),
    ):
        data = json.loads((root / path).read_bytes())
        for field in fields:
            data = data[field]
        reviewed.update(data)
    remaining = {key: row for key, row in candidates.items() if key not in reviewed
                 and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)}
    selected = {key: row for key, row in remaining.items() if row["path"] in MODULES}
    if set(MODULES) != {row["path"] for row in selected.values()}:
        raise ValueError("The Code Evidence and cognitive review differs from the pinned candidate scope")
    trees = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files(commit)
    originals = {(row["repository"], row["path"]): trees[row["repository"]][row["path"]][1]
                 for row in selected.values()}
    targets = {declaration_destination(row): current[declaration_destination(row)][1] for row in selected.values()}
    blobs = read_blobs(set(originals.values()) | set(targets.values()))
    before = {location: source_declarations(transform(blobs[oid]), location[1]) for location, oid in originals.items()}
    after = {path: source_declarations(blobs[oid], path) for path, oid in targets.items()}
    diagnostic_key = f"gate_candidates:core:{COGNITIVE}#{DIAGNOSTIC}"
    declarations = {}
    differences = set()
    for key, row in sorted(selected.items()):
        location = row["repository"], row["path"]
        path = declaration_destination(row)
        outcome, line = compare_declaration(row, before[location], after[path])
        if outcome not in {"unchanged_declaration", "changed_declaration"}:
            raise ValueError(f"Evidence or cognitive candidate cannot be reconciled: {key} ({outcome})")
        item = {"role": MODULES[row["path"]], "git_blob": originals[location],
                "lite_path": path, "lite_blob": targets[path], "lite_line": int(line), "comparison": outcome}
        if outcome == "changed_declaration":
            authority = matrix[key]
            proofs = sorted(set(entries[key]["evidence"]) - {REPORT})
            if (key != diagnostic_key or authority["disposition"] != "MODIFY"
                    or authority["authority"] != "M02/M11/K15" or not proofs):
                raise ValueError(f"Unreconciled Code Evidence or cognitive change: {key}")
            item.update(authority=authority["authority"], prior_evidence=proofs)
            differences.add(key)
        declarations[key] = item
    if differences != {diagnostic_key}:
        raise ValueError("The Code Evidence and cognitive review lost the expected diagnostic change")
    cognitive_path = declarations[diagnostic_key]["lite_path"]
    verify_diagnostic_delta(before["core", COGNITIVE], after[cognitive_path])
    closeout_commit = json.loads((root / CLOSEOUT_REPLAY).read_bytes())["source_commit"]
    closeout_blob = tree_files(closeout_commit)[cognitive_path][1]
    old = source_declarations(read_blobs({closeout_blob})[closeout_blob], cognitive_path)
    installed_completion, = old[COMPLETION]
    current_completion, = after[cognitive_path][COMPLETION]
    if ast.dump(installed_completion) != ast.dump(current_completion):
        raise ValueError("The installed cognitive closeout replay uses a different completion method")
    return {
        "counts": {"previously_without_direct_binding_or_review": len(remaining), "modules": len(originals),
                   "declarations": len(declarations), "changes": len(differences),
                   "remaining": len(remaining) - len(declarations)},
        "closeout_replay": {"report": CLOSEOUT_REPLAY, "source_commit": closeout_commit, "method": COMPLETION},
        "declarations": declarations,
    }


def verify_evidence_gate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = evidence_gate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if review != report["review"]:
        raise ValueError("Code Evidence and cognitive declarations differ from the recorded scope")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("Code Evidence and cognitive declarations have missing or unrelated evidence links")
    paths = sorted({row["lite_path"] for row in review["declarations"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    probe = report["provider_probe"]
    if probe["cases"] != PROVIDER_CASES:
        raise ValueError("The cognitive readiness provider outcomes differ from the recorded decisions")
    if verify_artifacts:
        verify_file(root, probe["runner"])
        for edition in ("source", "installed"):
            capture = json.loads(verify_file(root, probe[edition]).read_bytes())
            path = Path(capture["module"])
            from_source = path.is_relative_to(root / "src")
            if (capture["cases"] != PROVIDER_CASES or from_source != (edition == "source")
                    or path.parts[-3:] != ("core", "kg", "cognitive_readiness.py")
                    or (edition == "installed" and "site-packages" not in path.parts)):
                raise ValueError(f"The {edition} cognitive readiness provider probe disagrees with the review")
    return {**review["counts"], "passing_tests": passed, "provider_cases_per_environment": len(PROVIDER_CASES)}
