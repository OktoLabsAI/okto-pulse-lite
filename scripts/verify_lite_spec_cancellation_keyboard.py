"""Verify installed Spec cancellation focus and the packaged frontend delta."""

from collections import Counter
import json
from pathlib import Path
import struct
from xml.etree import ElementTree

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-spec-cancellation-keyboard-verification.json")
SOURCE = "frontend/src/components/specs/SpecModal.tsx"
IDENTITY = "files:community:" + SOURCE
EXPECTATIONS = {
    "parentSuspended", "initialReasonFocus", "childModal", "childNamed", "reasonNamed",
    "confirmDisabled", "cancellationBackwardWrap", "cancellationForwardWrap", "escapeDismissed",
    "cancellationReturns", "parentModalRestored", "cancellationDraftCleared", "cancellationKeepReturns",
}
VIEWPORTS = {(1440, 900), (390, 844)}
BEFORE_FAILURES = {
    "tagged": {"parentSuspended", "childModal", "reasonNamed", "cancellationBackwardWrap",
               "cancellationReturns", "cancellationKeepReturns"},
    "previous_lite": {"parentSuspended"},
    "corrected_lite": set(),
}
REGRESSION = "exposes only the cancellation dialog as modal until it closes"


def inspect_browser(path, edition):
    data = path.read_text(encoding="utf8").split("### Result", 1)[1].split("### Ran Playwright code", 1)[0]
    results = json.loads(data)
    require(not results["writes"] and len(results["results"]) == len(VIEWPORTS),
            f"Unexpected Spec writes or missing viewport in {edition}")
    require({(view["width"], view["height"]) for view in results["results"]} == VIEWPORTS,
            f"Unexpected viewport in {edition}")
    for view in results["results"]:
        require(set(view) == EXPECTATIONS | {"width", "height"}
                and all(type(view[key]) is bool for key in EXPECTATIONS)
                and {key for key in EXPECTATIONS if not view[key]} == BEFORE_FAILURES[edition],
                f"Cancellation keyboard observations changed in {edition}")
    return results


def verify_spec_cancellation_keyboard(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    require(IDENTITY in entries and EVIDENCE.as_posix() in entries[IDENTITY]["evidence"]
            and matrix[IDENTITY]["disposition"] == "MODIFY"
            and {"K01", "A62"} <= set(matrix[IDENTITY]["authority"].split("/")),
            "Cancellation focus is missing its existing matrix authority")
    require(set(report["editions"]) == set(BEFORE_FAILURES) and report["focused_frontend_tests"] == 140,
            "Expected three installed browser comparisons and 140 frontend tests")
    package = report["package"]
    require(package["assets_verified"] == 79 and package["same_openapi_operations"] == 463
            and package["metadata_changes"] == {"metadata_version": ["2.5", "2.4"], "hatchling": ["1.33.0", "1.29.0"]},
            "The rebuilt package has an unexpected manifest or build metadata delta")
    if verify_artifacts:
        original = git("show", f"{report['input_commit']}:{SOURCE}")
        fixed = git("cat-file", "blob", report["source_blob"])
        before = b"aria-modal={submitValidationOpen ? undefined : true}"
        after = b"aria-modal={submitValidationOpen || cancelDialogOpen ? undefined : true}"
        require(original.count(before) == 1 and original.replace(before, after) == fixed,
                "The referenced Spec source contains changes beyond the modal handoff")
        for runner in report["runners"]:
            verify_file(root, runner)
        if installed := report.get("installed_replay"):
            wheels = {**report["tagged_wheels"], "previous_lite": report["previous_lite_wheel"],
                      "corrected_lite": package["wheel"]}
            require(installed["wheel_paths"].keys() == wheels.keys(), "Incomplete cancellation package lineage")
            for label, wheel in wheels.items():
                verify_file(root, {**wheel, "path": installed["wheel_paths"][label]})
            for runner in installed["runners"]:
                verify_file(root, runner)
            expected_runs = {"tagged": 3, "previous_lite": 3, "corrected_lite": 4, "frontend": 1, "package": 1}
            require({label: len(proofs) for label, proofs in installed["terminals"].items()} == expected_runs,
                    "Missing cancellation replay process outcomes")
            for label, proofs in installed["terminals"].items():
                require(all(verify_file(root, proof).read_text(encoding="utf-8-sig").strip() == "0" for proof in proofs),
                        f"Cancellation replay process failed for {label}")
        for edition, bundle in report["editions"].items():
            require(inspect_browser(verify_file(root, bundle["browser_log"]), edition) == bundle["observed"],
                    f"Cancellation observations changed for {edition}")
            captures = set()
            for proof in bundle["screenshots"]:
                raw = verify_file(root, proof).read_bytes()
                require(raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR",
                        "Expected a Chromium PNG capture")
                size = struct.unpack_from(">II", raw, 16)
                require(list(size) == proof["viewport"], "PNG viewport does not match")
                captures.add((*size, proof["state"]))
            require(captures == {(w, h, state) for w, h in VIEWPORTS for state in ("open", "dismissed")},
                    "Cancellation screenshot coverage is incomplete")

        before_read, after_read = (verify_file(root, report["readback"][phase]).read_bytes()
                                   for phase in ("before", "after"))
        require(before_read == after_read and json.loads(after_read)["status"] == "draft",
                "Dismissing cancellation mutated the installed Spec fixture")
        observed = ElementTree.parse(verify_file(root, report["junit"])).findall(".//testcase")
        require(len(observed) == 140 and all(
            case.find(item) is None for case in observed for item in ("failure", "error", "skipped")
        )
                and any(case.get("name", "").endswith(REGRESSION) for case in observed),
                "Cancellation regression or focused frontend results are missing")
        measure = json.loads(verify_file(root, package["asset_observations"]).read_bytes())
        if not installed:
            verify_file(root, package["wheel"])
        require(len(measure["assets"]) == package["assets_verified"]
                and measure["openapi_operations"] == package["same_openapi_operations"]
                and measure["openapi_sha256"] == package["openapi_sha256"]
                and measure["candidate_installed"]["wheel_sha256"] == package["wheel"]["sha256"]
                and measure["unchanged_non_frontend_members"] == package["unchanged_non_frontend_members"]
                and measure["metadata_changes"] == package["metadata_changes"],
                "Observed package contents differ from the verification report")
    return {"viewports": len(VIEWPORTS), "focused_frontend_tests": report["focused_frontend_tests"],
            "assets_verified": package["assets_verified"], "api_operations": package["same_openapi_operations"]}
