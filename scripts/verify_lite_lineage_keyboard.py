"""Verify the installed Lineage disclosure keyboard replay."""

from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from verify_lite_agent_guidance import compare_backend, verify_served_frontend
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json


REPORT = "inventory/r5-lineage-keyboard-verification.json"
HOOK = "frontend/src/hooks/useDialogFocusTrap.ts"
FILES = {HOOK, "frontend/src/hooks/__tests__/useDialogFocusTrap.test.tsx"}
VIEWPORTS = [(1440, 900), (430, 932)]
EDITIONS = {"tagged", "previous", "corrected"}


def verify_lineage_keyboard(root: Path, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    report = read_json(root / REPORT)
    release = read_json(root / "inventory/r5-installed-release-qualification.json")
    require(report["previous_wheel"] == release["wheel"] and report["previous_product"] == release["source_commit"]
            and report["tags"] == {edition: data[1] for edition, data in BASELINES.items()},
            "Lineage comparison used an unexpected baseline")
    changed = git("diff", "--name-only", report["previous_product"], report["product_commit"], "--", "frontend/src/")
    require(set(changed.decode().splitlines()) == FILES, "Unexpected source changes in the Lineage keyboard correction")
    for path in FILES:
        identity = f"files:community:{path}"
        require(matrix[identity]["disposition"] == "MODIFY" and REPORT in entries[identity]["evidence"],
                f"Missing modification authority or Lineage replay for {path}")

    require(set(report["editions"]) == EDITIONS, "A Lineage comparison edition is missing")
    for edition, capture in report["editions"].items():
        observations = capture["observations"]
        cases = observations["results"]
        require(not observations["writes"] and not observations["errors"] and
                [(case["viewport"]["width"], case["viewport"]["height"]) for case in cases] == VIEWPORTS,
                f"Unexpected Lineage browser scope in {edition}")
        for case in cases:
            require(case["exposedPrecedes"] == 7 and case["sourcePathExpanded"] and case["keyboardZoom"]
                    and case["showDetailsKeyboard"] and case["launcherFocused"]
                    and not case["keyboardNodeSelectsDetail"]
                    and (case["pathKeyboardFailure"] is None) == (edition != "previous")
                    and (case["backKeyboardFailure"] is None) == (edition == "corrected"),
                    f"Unexpected Lineage keyboard result in {edition}")
        if verify_artifacts:
            log = verify_file(root, capture["browser_log"]).read_text(encoding="utf-8-sig")
            heading, raw, *_ = log.splitlines()
            require(heading == "### Result" and json.loads(raw) == observations,
                    f"Lineage browser observations differ from the recorded output in {edition}")
            state = read_json(verify_file(root, capture["read_only"]))
            require(state["before_sha256"] == state["after_sha256"] and state["original_stores_used"] is False
                    and state["tables"] == {"ideations": 2, "specs": 5, "cards": 6,
                                            "spec_dependencies": 5, "card_dependencies": 4},
                    f"Lineage fixture tables changed in {edition}")
            for proof in (*capture["screenshots"], capture["browser_runner"], capture["ready"]):
                verify_file(root, proof)
    if verify_artifacts:
        previous = verify_file(root, report["previous_wheel"])
        corrected = verify_file(root, report["wheel"])
        require(compare_backend(previous, corrected) == report["identical_backend_members"],
                "The Lineage wheel changed the packaged backend")
        cases = observe_junit(verify_file(root, report["focused_junit"]))
        require(len(cases) == report["focused_passed"] and all(outcomes == ["passed"] for outcomes in cases.values()),
                "A focused Lineage test is missing or did not pass")
        initial = observe_junit(verify_file(root, report["initial_full_junit"]))
        failures = {name for name, outcomes in initial.items() if {"failure", "error"}.intersection(outcomes)}
        rechecked = observe_junit(verify_file(root, report["reconciliation_junit"]))
        require(len(failures) == 10 and failures <= rechecked.keys()
                and len(rechecked) == report["reconciliation_passed"]
                and all(outcomes == ["passed"] for outcomes in rechecked.values()),
                "The focus-candidate order correction did not pass the affected frontend tests")
        if full := report.get("full_frontend"):
            junit = verify_file(root, full["junit"])
            tests = ElementTree.parse(junit)
            records = tests.findall(".//testcase")
            timed_out = [failure for record in records for failure in record.findall("failure")]
            require(len(tests.findall(".//testsuite")) == full["files"] == 309
                    and len(records) == full["passed"] == 3186
                    and not tests.findall(".//error") and not tests.findall(".//skipped")
                    and len(records) - len(timed_out) == full["initial_passed"]
                    and all("Test timed out in 5000ms" in (failure.get("message", "") + (failure.text or ""))
                            for failure in timed_out), "The complete frontend replay differs from the recorded outcome")
            final_cases = observe_junit(junit)
            timeout_keys = {name for name, outcomes in final_cases.items() if "failure" in outcomes}
            retries = observe_junit(verify_file(root, full["retests"]))
            require(len(timeout_keys) == len(timed_out) == full["retested"]
                    and {name for name, outcomes in retries.items() if outcomes == ["passed"]} == timeout_keys,
                    "The corrected source did not pass every frontend case that timed out in parallel")
            verify_file(root, full["log"])
            verify_file(root, full["retest_log"])
        red = verify_file(root, report["red_log"]).read_text(encoding="utf-8-sig")
        require("Expected element with focus:" in red and "Continue from source" in red and "1 failed | 2 passed" in red,
                "The focus trap regression did not fail before the correction")
        served = read_json(verify_file(root, report["served_assets"]))
        verify_served_frontend(corrected, served)
        require(len(served["served_files"]) == report["served_asset_count"],
                "The corrected installed wheel did not serve its full frontend")
        openapi = read_json(verify_file(root, report["native_openapi"]))
        expected = read_json(root / "inventory/r5-current-release-delta-audit.json")["rest"]["canonical_openapi_sha256"]
        require(sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest() == expected,
                "The corrected Lineage wheel changed the live OpenAPI document")
    return {"browser_views": len(EDITIONS) * len(VIEWPORTS), "focused_passed": report["focused_passed"],
            "served_asset_count": report["served_asset_count"], "original_stores_used": False}
