"""Verify scoped Delivery and validation changes against current source and package evidence."""

from difflib import SequenceMatcher
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

from lite_baseline_inventory import git, tree_files
from lite_relocate_sources import transform
from verify_lite_file_delta import read_blobs
from verify_lite_file_review_index import WORKFLOWS, pinned_file_deltas
from verify_lite_standard_followups import require, verify_file


DELIVERY = "M02/R08/K17"
VALIDATION = "M03/M04/M08/R01/A1-06"
FRONTEND_DELIVERY = "frontend/src/components/code-traceability/__tests__/DeliveryReadinessIssues.test.tsx"
FRONTEND_DOD = "frontend/src/components/code-traceability/__tests__/DeliveryReadinessDoD.test.tsx"
FRONTEND_SPEC = "frontend/src/components/specs/__tests__/SpecValidationPanel.test.tsx"
FRONTEND_VALIDATION = "frontend/src/components/specs/__tests__/SpecModal.validationTabs.test.tsx"
FRONTEND_QUALITY = "frontend/src/components/quality/__tests__/QualityPanel.test.tsx"
LINT = "tests/test_spec_planning_lint_parity.py"
NATIVE_VALIDATION = "tests/test_spec_validation_lifecycle_gate.py"
QUALITY_ROUTES = "tests/test_quality_assessment_routes_contract.py"
QUALITY_TRANSPORT = "tests/test_lite_quality_assessment_transport.py"
CORE_QUALITY_LIFECYCLE = "upstream/core/tests/test_quality_assessment_lifecycle.py"
CORE_QUALITY_SERVICE = "upstream/core/tests/test_quality_assessment_service.py"
NOTED_DOCS = {"quality-assessments.md", "quality.md", "refinements.md"}
PRODUCTION_SUITES = {
    "DeliveryReadinessIssues.tsx": [FRONTEND_DELIVERY, FRONTEND_DOD],
    "readinessDiagnostic.ts": [FRONTEND_DELIVERY, FRONTEND_DOD],
    "delivery-readiness.ts": [FRONTEND_DELIVERY, FRONTEND_DOD],
    "SpecValidationPanel.tsx": [FRONTEND_SPEC, FRONTEND_VALIDATION, NATIVE_VALIDATION],
    "specValidationAvailability.ts": [FRONTEND_VALIDATION, NATIVE_VALIDATION],
    "sqlalchemy_quality_assessment_lifecycle.py": [LINT, NATIVE_VALIDATION, QUALITY_TRANSPORT],
    "test_evidence.py": ["tests/test_delivery_report.py", "tests/test_delivery_readiness_surfaces.py",
                         "upstream/core/tests/test_card_scenario_invalidation.py"],
    "quality_assessments.py": [QUALITY_ROUTES, QUALITY_TRANSPORT, LINT],
    "quality_assessment_lifecycle.py": [CORE_QUALITY_LIFECYCLE, NATIVE_VALIDATION],
    "spec_planning_readiness.py": [LINT, NATIVE_VALIDATION],
    "spec_validation.py": [LINT, NATIVE_VALIDATION],
    "validation_cycle.py": [LINT, NATIVE_VALIDATION],
    "gate_contracts.py": [LINT, NATIVE_VALIDATION, "upstream/core/tests/test_skb3_semantic_policy_transition_gate.py"],
    "quality_assessment.py": [CORE_QUALITY_SERVICE, QUALITY_TRANSPORT, FRONTEND_QUALITY],
    **{name: [CORE_QUALITY_SERVICE, FRONTEND_QUALITY, NATIVE_VALIDATION] for name in NOTED_DOCS},
}


def workflow_scope(root, matrix):
    rows = [row for row in pinned_file_deltas(root, matrix).values() if row["authority"] in (DELIVERY, VALIDATION)]
    blobs = read_blobs({row[key] for row in rows for key in ("baseline_blob", "candidate_blob")})
    files = {}
    for row in rows:
        identity, path = row["id"], row["candidate_path"]
        before = blobs[row["baseline_blob"]]
        if path.endswith(".py"):
            before = transform(before)
        after = blobs[row["candidate_blob"]]
        edits = [
            [tag, first + 1, last - first, second + 1, end - second]
            for tag, first, last, second, end in
            SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False).get_opcodes()
            if tag != "equal"
        ]
        files[path] = {
            "id": identity, "baseline_blob": row["baseline_blob"], "candidate_blob": row["candidate_blob"],
            "authority": row["authority"], "authorized_delta": matrix[identity]["justification"],
            "normalized_hunks": edits,
            "fresh_test_suites": PRODUCTION_SUITES.get(Path(path).name, [path]),
        }

    addition = "src/pulse_lite/inbound/readiness_rest_actions.py"
    identity = f"files:lite:{addition}"
    require(matrix[identity]["authority"] == DELIVERY and matrix[identity]["disposition"] == "MODIFY",
            "The added Readiness REST action module has no current authority")
    additions = {
        addition: {"id": identity, "candidate_blob": tree_files("HEAD")[addition][1],
                   "fresh_test_suites": ["tests/test_delivery_readiness_surfaces.py",
                                         "tests/test_delivery_readiness_error_routes.py", FRONTEND_DELIVERY]},
    }
    return files, additions


def required_suites(files, added):
    return {test for row in [*files.values(), *added.values()] for test in row["fresh_test_suites"]}


def package_files(files, added):
    return sorted(path for path in {*files, *added} if path.startswith("src/"))


def verify_workflow_file_deltas(root: Path, matrix):
    report = json.loads((root / WORKFLOWS).read_bytes())
    files, additions = workflow_scope(root, matrix)
    require(report["files"] == files and report["authorized_additions"] == additions,
            "Delivery and validation source reviews differ from the pinned files")
    release = json.loads((root / "inventory/r5-f16-readme-wheel-verification.json").read_bytes())
    require(report["wheel_sha256"] == release["wheel"]["after_wheel_sha256"],
            "Delivery and validation package evidence carries an unexpected wheel hash")
    current = tree_files("HEAD")
    observations = json.loads(decompress(verify_file(root, report["observations"]).read_bytes()))
    suites = observations["suites"]
    require(suites.keys() == required_suites(files, additions), "Delivery and validation test scope changed")
    for path, data in suites.items():
        require(data["blob"] == current[path][1] and data["cases"] and len(data["cases"]) == len(set(data["cases"])),
                f"Invalid test evidence for {path}")
    expected_packaged = {
        path: sha256(git("show", f"HEAD:{path}").replace(b"\r\n", b"\n")).hexdigest()
        for path in package_files(files, additions)
    }
    require(observations["packaged_sources"] == expected_packaged,
            "Installed Delivery and validation package sources differ from Git")
    counts = {
        "files": len(files),
        "added_product_files": len(additions),
        "packaged_sources": len(expected_packaged),
        "frontend_passes": sum(len(row["cases"]) for path, row in suites.items() if path.startswith("frontend/")),
        "core_passes": sum(len(row["cases"]) for path, row in suites.items() if path.startswith("upstream/core/")),
        "community_passes": sum(len(row["cases"]) for path, row in suites.items() if path.startswith("tests/")),
    }
    require(counts == report["counts"], "Delivery and validation measured counts changed")
    return counts
