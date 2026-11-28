"""Reconcile Spec validation, checklist, and assessment declarations with R5."""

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
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import verify_file


REPORT = "inventory/r5-validation-gate-candidate-review.json"
CORE = "src/okto_pulse/core"
COMMUNITY = "src/okto_pulse/community"
READER = f"{COMMUNITY}/adapters/sqlalchemy_validation_cycle.py"
PLANNING = f"{CORE}/domain/spec_planning_readiness.py"
CYCLE_RUNTIME = "inventory/r5-spec-validation-cycle-review-projection.json"
LINT_RUNTIME = "inventory/r5-requirement-lint-edition-restart.json"
READINESS_METHOD = "CommunitySqlAlchemyValidationCycleReader._spec_checks"
MODULES = {
    **{f"{CORE}/{path}.py": role for role, paths in {
        "validation_commands": (
            "application/use_cases/submit_spec_validation", "application/use_cases/validation_cycle",
        ),
        "validation_domain": (
            "domain/human_validation_cycle", "domain/spec_planning_readiness",
            "domain/spec_validation", "domain/validation_cycle",
        ),
        "validation_contract": ("models/validation_cycle", "ports/validation_cycle"),
        "quality_assessment": (
            "application/use_cases/quality_assessment", "domain/quality_assessment",
            "domain/quality_assessment_lifecycle", "models/quality_assessment",
            "ports/quality_assessment", "services/quality_assessment",
        ),
        "checklist": ("domain/checklist", "services/checklist"),
    }.items() for path in paths},
    READER: "validation_cycle_projection",
    f"{COMMUNITY}/adapters/sqlalchemy_spec_validation_receipts.py": "validation_receipt_persistence",
    f"{COMMUNITY}/adapters/sqlite_validation_revisions.py": "validation_revision_tracking",
    f"{COMMUNITY}/adapters/sqlalchemy_quality_assessment.py": "quality_assessment_persistence",
    f"{COMMUNITY}/adapters/sqlalchemy_checklist.py": "checklist_persistence",
    f"{COMMUNITY}/api/checklists.py": "checklist_http_boundary",
}
AUTHORIZED_DELTAS = {
    (PLANNING, "build_spec_validation_summary"): "M03/M08/R01",
    (READER, "_ValidationCycleAccess.has"): "M02/M14",
    (READER, "CommunitySqlAlchemyValidationCycleReader._get_validation_cycles_in_session"): "M02/M03/M08/R01",
    (READER, "CommunitySqlAlchemyValidationCycleReader._spec_cycle"): "M02/M03/M08/R01",
    (READER, READINESS_METHOD): "M01/M02",
}
SUITES = {
    "core": (
        "upstream.core.tests.test_validation_cycle_contract", "upstream.core.tests.test_spec_validation_composition",
        "upstream.core.tests.test_spec_validation_current_input", "upstream.core.tests.test_quality_assessment_lifecycle",
        "upstream.core.tests.test_quality_assessment_currentness",
    ),
    "community": (
        "tests.test_sqlalchemy_validation_cycle", "tests.test_validation_cycle_routes_authorization",
        "tests.test_spec_validation_lifecycle_gate", "tests.test_spec_validation_native_gate",
        "tests.test_sqlalchemy_quality_assessment", "tests.test_lite_quality_assessment_transport",
        "tests.test_checklist_routes_contract",
    ),
}
PERMISSION_DECISIONS = {
    "native_permissions": [True, False], "callable_permissions": [True, False],
    "unknown_permissions": [False, False], "native_method_takes_precedence": [False, False],
    "invalid_native_method": [False, False],
}


def verify_shared_spec_checks(original, lite):
    source, = original[READINESS_METHOD]
    target, = lite[READINESS_METHOD]
    expected = deepcopy(source)
    receiver = expected.args.args.pop(0)
    expected.decorator_list.append(ast.Name(id="staticmethod", ctx=ast.Load()))
    if receiver.arg != "self" or ast.dump(expected) != ast.dump(target):
        raise ValueError("The shared Spec checks differ from the pinned instance method")


def validation_gate_review(root, candidates, bindings, matrix, entries, commit):
    reviewed = set()
    for path, fields in (
        (CALL_REVIEW, ("candidates",)), (GOVERNANCE_REVIEW, ("review", "declarations")),
        (RESOURCE_REVIEW, ("semantics", "declarations")), (DELIVERY_REVIEW, ("semantics", "declarations")),
    ):
        data = json.loads((root / path).read_bytes())
        for field in fields:
            data = data[field]
        reviewed.update(data)
    remaining = {key: row for key, row in candidates.items() if key not in reviewed
                 and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)}
    selected = {key: row for key, row in remaining.items() if row["path"] in MODULES}
    if set(MODULES) != {row["path"] for row in selected.values()}:
        raise ValueError("Spec validation review modules differ from the pinned candidate scope")
    trees = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files(commit)
    originals = {(row["repository"], row["path"]): trees[row["repository"]][row["path"]][1]
                 for row in selected.values()}
    targets = {declaration_destination(row): current[declaration_destination(row)][1] for row in selected.values()}
    blobs = read_blobs(set(originals.values()) | set(targets.values()))
    before = {location: source_declarations(transform(blobs[oid]), location[1]) for location, oid in originals.items()}
    after = {path: source_declarations(blobs[oid], path) for path, oid in targets.items()}
    declarations = {}
    changed = set()
    for key, row in sorted(selected.items()):
        location = row["repository"], row["path"]
        path = declaration_destination(row)
        outcome, line = compare_declaration(row, before[location], after[path])
        if outcome not in {"unchanged_declaration", "changed_declaration"}:
            raise ValueError(f"Spec validation declaration cannot be reconciled: {key} ({outcome})")
        item = {"role": MODULES[row["path"]], "git_blob": originals[location],
                "lite_path": path, "lite_blob": targets[path], "lite_line": int(line), "comparison": outcome}
        if outcome != "unchanged_declaration":
            delta = row["path"], row["symbol"]
            authority = AUTHORIZED_DELTAS.get(delta)
            prior = sorted(set(entries[key]["evidence"]) - {REPORT})
            if (not authority or matrix[key]["disposition"] != "MODIFY"
                    or matrix[key]["authority"] != authority or not prior):
                raise ValueError(f"Unreconciled Spec validation candidate change: {key}")
            item.update(authority=authority, prior_evidence=prior)
            changed.add(delta)
        declarations[key] = item
    if changed != AUTHORIZED_DELTAS.keys():
        raise ValueError("Spec validation candidate changes differ from the reviewed matrix rows")

    installed = json.loads((root / LINT_RUNTIME).read_bytes())["lite_source_commit"]
    installed_tree = tree_files(installed)
    runtime_paths = {item["lite_path"] for item in declarations.values() if item["comparison"] == "changed_declaration"}
    if any(installed_tree[path][1] != targets[path] for path in runtime_paths):
        raise ValueError("Installed Review evidence uses a different validation projection")
    reader = next(item["lite_path"] for key, item in declarations.items()
                  if key.endswith(f"{READER}#{READINESS_METHOD}"))
    verify_shared_spec_checks(before["community", READER], after[reader])
    return {
        "counts": {"previously_without_direct_binding_or_review": len(remaining), "modules": len(originals),
                   "declarations": len(declarations), "changes": len(changed),
                   "remaining": len(remaining) - len(declarations)},
        "installed_review": {"report": CYCLE_RUNTIME, "source_commit": installed, "identical_modules": sorted(runtime_paths)},
        "declarations": declarations,
    }


def verify_validation_gate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = validation_gate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if report["review"] != review:
        raise ValueError("Spec validation source evidence differs from the reviewed declarations")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("Spec validation declaration evidence has missing or unrelated links")
    paths = sorted({row["lite_path"] for row in review["declarations"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    probe = report["permission_probe"]
    if probe["decisions"] != PERMISSION_DECISIONS:
        raise ValueError("The Spec validation permission cases differ from the expected decisions")
    if verify_artifacts:
        verify_file(root, probe["runner"])
        for edition in ("source", "installed"):
            capture = json.loads(verify_file(root, probe[edition]).read_bytes())
            path = Path(capture["module"])
            from_source = path.is_relative_to(root / "src")
            if (capture["decisions"] != PERMISSION_DECISIONS or from_source != (edition == "source")
                    or (edition == "installed" and "site-packages" not in path.parts)):
                raise ValueError(f"The {edition} permission probe differs from the expected behavior")
    return {**review["counts"], "passing_tests": passed, "permission_cases_per_environment": len(PERMISSION_DECISIONS)}
