"""Review pinned readiness projections, publication, and completion preview."""

import ast
from copy import deepcopy
import json
from pathlib import Path

from audit_lite_declarations import compare_declaration, declaration_destination, source_declarations
from lite_baseline_inventory import BASELINES, git, tree_files
from lite_delivery_readiness_inventory import SUITES as DELIVERY_SUITES
from lite_evidence_gate_inventory import REPORT as EVIDENCE_REVIEW
from lite_gate_call_inventory import REPORT as CALL_REVIEW, DELIVERY_REVIEW, DIRECT_ROLES, RESOURCE_REVIEW
from lite_gate_review_tests import passing_tests_by_suite, verify_gate_review_tests
from lite_governance_gate_inventory import REPORT as GOVERNANCE_REVIEW
from lite_relocate_sources import transform
from lite_validation_gate_inventory import REPORT as VALIDATION_REVIEW
from verify_lite_file_delta import read_blobs
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


REPORT = "inventory/r5-projection-gate-candidate-review.json"
CORE = "src/okto_pulse/core"
COMMUNITY = "src/okto_pulse/community"
PREVIEW = f"{CORE}/services/delivery_readiness_lifecycle.py"
METHOD = "DeliveryReadinessLifecycleService.evaluate"
MODULES = {
    f"{CORE}/application/use_cases/readiness_analytics.py": "readiness_analytics",
    f"{CORE}/ports/policy_resource_readiness.py": "policy_resource_contract",
    f"{CORE}/ports/spec_readiness.py": "spec_readiness_contract",
    PREVIEW: "native_completion_preview",
    f"{CORE}/services/kg_health_readiness_service.py": "knowledge_health_projection",
    f"{CORE}/services/policy_resource_readiness.py": "policy_resource_projection",
    f"{CORE}/services/policy_resource_readiness_read_model.py": "policy_resource_read_model",
    f"{CORE}/services/spec_readiness.py": "spec_readiness_projection",
    f"{CORE}/services/spec_readiness_read_model.py": "spec_readiness_read_model",
    f"{COMMUNITY}/adapters/readiness_invalidation_schema.py": "projection_invalidation",
    f"{COMMUNITY}/adapters/readiness_projection_worker.py": "projection_publication_worker",
    f"{COMMUNITY}/adapters/readiness_rollback_assessment.py": "projection_rollback_assessment",
    f"{COMMUNITY}/adapters/readiness_schema_upgrade.py": "projection_storage_upgrade",
}
SUITES = {
    "core": (
        "upstream.core.tests.test_spec_readiness", "upstream.core.tests.test_policy_resource_readiness",
        "upstream.core.tests.test_readiness_read_models",
    ),
    "community": (
        "tests.test_readiness_invalidation", "tests.test_readiness_schema_upgrade", "tests.test_lite_readiness_recovery",
    ),
    "lifecycle": ("upstream.core.tests.test_delivery_readiness_lifecycle", "tests.test_lite_completion"),
}
WORKER_SUITE = "tests.test_readiness_projection_worker"
NATIVE_SCENARIO_SUITE = "upstream.core.tests.test_readiness_native_scenarios.PersistedReadinessNativeScenarios"
PROBE_CASES = {
    "native_blocker": {"status": "blocked", "codes": ["cards_incomplete"], "store_reads": 0,
                       "progress_checks": 0, "traceability_reads": 0},
    "no_store": {"status": "allowed", "codes": [], "store_reads": 1,
                 "progress_checks": 0, "traceability_reads": 1},
    "spec_progress_blocker": {"status": "blocked", "codes": ["scope_progress_incomplete"], "store_reads": 1,
                              "progress_checks": 1, "traceability_reads": 0},
    "spec_progress_pass": {"status": "allowed", "codes": [], "store_reads": 1,
                           "progress_checks": 1, "traceability_reads": 1},
    "card_progress_blocker": {"status": "blocked", "codes": ["scope_progress_incomplete"], "store_reads": 1,
                              "progress_checks": 1, "traceability_reads": 0},
}


def verify_progress_preview(original, lite):
    before, = original[METHOD]
    after, = lite[METHOD]
    restored = deepcopy(after)
    progress = ast.parse(
        "store = completion_store(self.context)\n"
        "if store is not None:\n"
        "    await require_lite_completion(store, spec=spec, board=board, card=subject if card else None)\n"
    ).body
    matching = [node for node in restored.body if isinstance(node, ast.Try)
                and [ast.dump(statement) for statement in node.body[-2:]] == [ast.dump(statement) for statement in progress]]
    if len(matching) != 1:
        raise ValueError("The completion preview no longer checks Lite progress after the native prerequisites")
    del matching[0].body[-2:]
    if ast.dump(restored) != ast.dump(before):
        raise ValueError("The completion preview differs outside the authorized Lite scope check")


def projection_gate_review(root, candidates, bindings, matrix, entries, commit):
    reviewed = set()
    for path, fields in (
        (CALL_REVIEW, ("candidates",)), (RESOURCE_REVIEW, ("semantics", "declarations")),
        (DELIVERY_REVIEW, ("semantics", "declarations")), (GOVERNANCE_REVIEW, ("review", "declarations")),
        (VALIDATION_REVIEW, ("review", "declarations")), (EVIDENCE_REVIEW, ("review", "declarations")),
    ):
        data = json.loads((root / path).read_bytes())
        for field in fields:
            data = data[field]
        reviewed.update(data)
    remaining = {key: row for key, row in candidates.items() if key not in reviewed
                 and not any(bindings["candidates"][key][role] for role in DIRECT_ROLES)}
    selected = {key: row for key, row in remaining.items() if row["path"] in MODULES}
    if set(MODULES) != {row["path"] for row in selected.values()}:
        raise ValueError("Readiness projection modules differ from the pinned candidate scope")
    trees = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files(commit)
    originals = {(row["repository"], row["path"]): trees[row["repository"]][row["path"]][1]
                 for row in selected.values()}
    targets = {declaration_destination(row): current[declaration_destination(row)][1] for row in selected.values()}
    blobs = read_blobs(set(originals.values()) | set(targets.values()))
    before = {location: source_declarations(transform(blobs[oid]), location[1]) for location, oid in originals.items()}
    after = {path: source_declarations(blobs[oid], path) for path, oid in targets.items()}
    progress_key = f"gate_candidates:core:{PREVIEW}#{METHOD}"
    declarations = {}
    changes = set()
    for key, row in sorted(selected.items()):
        location = row["repository"], row["path"]
        path = declaration_destination(row)
        comparison, line = compare_declaration(row, before[location], after[path])
        if comparison not in {"unchanged_declaration", "changed_declaration"}:
            raise ValueError(f"Readiness projection declaration cannot be reconciled: {key}")
        result = {"role": MODULES[row["path"]], "git_blob": originals[location],
                  "lite_path": path, "lite_blob": targets[path], "lite_line": int(line), "comparison": comparison}
        if comparison == "changed_declaration":
            authority = matrix[key]
            prior = sorted(set(entries[key]["evidence"]) - {REPORT})
            if (key != progress_key or authority["disposition"] != "MODIFY"
                    or authority["authority"] != "M05/M08" or not prior):
                raise ValueError(f"Readiness declaration change lacks its reviewed authority: {key}")
            result.update(authority=authority["authority"], prior_evidence=prior)
            changes.add(key)
        declarations[key] = result
    if changes != {progress_key}:
        raise ValueError("The readiness review lost its single authorized preview change")
    verify_progress_preview(before["core", PREVIEW], after[declarations[progress_key]["lite_path"]])
    return {
        "counts": {"previously_without_direct_binding_or_review": len(remaining), "modules": len(originals),
                   "declarations": len(declarations), "changes": len(changes),
                   "remaining": len(remaining) - len(declarations)},
        "declarations": declarations,
    }


def worker_test_evidence(root, commit, *, verify_artifacts):
    archive = json.loads((root / DELIVERY_REVIEW).read_bytes())
    source = archive["source_commit"]
    inputs = ("src", "tests", "upstream/core/tests", "frontend", "pyproject.toml", "uv.lock")
    if (git("diff", "--name-only", source, commit, "--", *inputs).strip()
            or git("diff", "--name-only", commit, "--", *inputs).strip()):
        raise ValueError("The archived worker test source or configuration differs from this candidate")
    community = archive["tests"]["community"]
    count = community["counts"][WORKER_SUITE]
    if verify_artifacts:
        report_path = verify_file(root, community["junit"])
        terminal = verify_file(root, community["terminal"]).read_text(encoding="utf-8-sig")
        if terminal.strip() != "0" or passing_tests_by_suite(report_path, DELIVERY_SUITES["community"])[WORKER_SUITE] != count:
            raise ValueError("The archived worker tests differ from the recorded passing results")
    return {"report": DELIVERY_REVIEW, "source_commit": source, "suite": WORKER_SUITE, "passed": count}


def verify_native_scenarios(root, evidence):
    def cases(proof):
        return {name: outcomes for (owner, name), outcomes in observe_junit(verify_file(root, proof)).items()
                if owner == NATIVE_SCENARIO_SUITE}

    def terminal(proof):
        return verify_file(root, proof).read_text(encoding="utf-8-sig").strip()

    initial = cases(evidence["initial"]["junit"])
    retries = cases(evidence["database_fixture"]["junit"])
    predecessor = cases(evidence["predecessor_pair"]["junit"])
    failures = {name for name, outcomes in initial.items() if outcomes == ["failure"]}
    pair = json.loads(verify_file(root, evidence["predecessor_pair"]["terminal"]).read_bytes())
    expected_pair = json.loads((root / "inventory/r5-current-historical-failure-replay.json").read_bytes())[
        "sc24_predecessor_pair"
    ]
    observed_ids = sorted(name.removeprefix("test_sc").partition("_")[0] for name in initial)
    if (observed_ids != [f"{index:02d}" for index in range(1, 28)] or len(failures) != 6
            or any(outcome not in (["passed"], ["failure"]) for outcome in initial.values())
            or failures != retries.keys() | predecessor.keys() or retries.keys() & predecessor.keys()
            or any(outcome != ["passed"] for outcome in (*retries.values(), *predecessor.values()))
            or len(predecessor) != 1 or not next(iter(predecessor)).startswith("test_sc24_")
            or terminal(evidence["initial"]["terminal"]) != "1"
            or terminal(evidence["database_fixture"]["terminal"]) != "0" or pair != expected_pair):
        raise ValueError("The native readiness replay does not reconcile all 27 scenarios")
    for run in evidence.values():
        verify_file(root, run["log"])


def verify_projection_gate_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = projection_gate_review(root, candidates, bindings, matrix, entries, report["source_commit"])
    if review != report["review"]:
        raise ValueError("Readiness projection evidence differs from the reviewed declarations")
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != review["declarations"].keys():
        raise ValueError("Readiness projection evidence has missing or unrelated links")
    paths = sorted({row["lite_path"] for row in review["declarations"].values()})
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    worker = worker_test_evidence(root, report["source_commit"], verify_artifacts=verify_artifacts)
    if worker != report["worker_tests"]:
        raise ValueError("The readiness report has a different archived worker suite")
    probe = report["scope_probe"]
    if probe["cases"] != PROBE_CASES:
        raise ValueError("Recorded readiness scope decisions differ from the expected cases")
    if verify_artifacts:
        verify_file(root, probe["runner"])
        for edition in ("source", "installed"):
            capture = json.loads(verify_file(root, probe[edition]).read_bytes())
            path = Path(capture["module"])
            from_source = path.is_relative_to(root / "src")
            if (capture["cases"] != PROBE_CASES or from_source != (edition == "source")
                    or path.parts[-3:] != ("core", "services", "delivery_readiness_lifecycle.py")
                    or (edition == "installed" and "site-packages" not in path.parts)):
                raise ValueError(f"The {edition} readiness scope probe disagrees with the review")
        verify_native_scenarios(root, report["native_scenarios"])
    return {**review["counts"], "passing_tests": passed, "reused_worker_tests": worker["passed"],
            "scope_cases_per_environment": len(PROBE_CASES)}
