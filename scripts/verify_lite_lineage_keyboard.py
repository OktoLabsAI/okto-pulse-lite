"""Verify the installed Lineage disclosure keyboard replay."""

from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from verify_lite_agent_guidance import compare_backend, verify_served_frontend
from verify_lite_frontend_test_qualification import passing_cases, records, verify_terminal_log
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json
from verify_lite_task_threshold_labels import REPORT as TASK_THRESHOLD_REPORT, verify_full_frontend_replay


REPORT = "inventory/r5-lineage-keyboard-verification.json"
NODE_REPORT = "inventory/r5-lineage-node-keyboard-verification.json"
NODE_FILES = {
    "frontend/src/components/traceability/LineageGraphModal.tsx",
    "frontend/src/components/traceability/__tests__/LineageGraphModal.test.tsx",
}
HOOK = "frontend/src/hooks/useDialogFocusTrap.ts"
HOOK_TEST = "frontend/src/hooks/__tests__/useDialogFocusTrap.test.tsx"
FILES = {HOOK, HOOK_TEST}
VIEWPORTS = [(1440, 900), (430, 932)]
EDITIONS = {"tagged", "previous", "corrected"}


def verify_lineage_full_frontend(root, report, release):
    full = report["full_frontend"]
    replay = full["replay"]
    commit = replay["source_commit"]
    require(not git("diff", "--name-only", report["product_commit"], commit, "--", "frontend",
                    "tests/fixtures/guideline_revision_editor_contract.json").strip()
            and replay["frontend_tree"] == git("rev-parse", f"{commit}:frontend").decode().strip(),
            "The Lineage frontend replay used different source or fixture bytes")
    files, cases = passing_cases(verify_file(root, replay["junit"]))
    previous_files, previous_cases = passing_cases(verify_file(root, release["artifacts"]["frontend_junit"]))
    require(files == previous_files and len(files) == full["files"] == 309
            and cases.total() == full["passed"] == 3186 and not previous_cases - cases
            and records(cases - previous_cases) == [{
                "file": HOOK_TEST,
                "title": "useDialogFocusTrap > includes a native disclosure in Tab wrapping and skips its collapsed content",
                "occurrences": 1,
            }], "The Lineage frontend replay lost prior coverage or added an unrelated case")
    verify_terminal_log(verify_file(root, replay["log"]), len(files), cases.total())
    require(verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
            "The complete Lineage frontend replay did not pass")


def verify_focus_order_replay(root, report):
    replay = report["focus_order_replay"]
    before, after = replay["before"], replay["after"]
    require(after["commit"] == report["product_commit"]
            and git("diff", "--name-only", before["commit"], after["commit"], "--", "frontend",
                    "tests/fixtures").decode().splitlines() == [HOOK]
            and git("rev-parse", f'{before["commit"]}:{HOOK}') != git("rev-parse", f'{after["commit"]}:{HOOK}'),
            "The focus order replay changed more than the dialog focus hook")
    initial, reconciled = [observe_junit(verify_file(root, attempt["junit"])) for attempt in (before, after)]
    failures = {case for case, outcome in initial.items() if outcome == ["failure"]}
    historical = verify_file(root, replay["historical_failure_headers"]).read_text(encoding="utf-8").splitlines()
    historical_cases = {tuple(line.split(": FAIL  ", 1)[1].split(" > ", 1)) for line in historical}
    require(initial.keys() == reconciled.keys() and len(reconciled) == report["reconciliation_passed"] == 301
            and len(historical) == len(historical_cases) == 10
            and historical_cases <= initial.keys() and len(failures) == 9 and failures < historical_cases
            and all(outcome in (["passed"], ["failure"]) for outcome in initial.values())
            and all(outcome == ["passed"] for outcome in reconciled.values()),
            "The corrected hook did not pass all cases in the ten affected test files")
    for attempt, status in ((before, "1"), (after, "0")):
        require(verify_file(root, attempt["terminal"]).read_text(encoding="utf-8-sig").strip() == status,
                "Unexpected focus order replay exit status")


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
            ready = read_json(verify_file(root, capture["ready"]))
            if "server_terminal" in capture:
                if edition == "tagged":
                    packages = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")["tagged_wheels"]
                    expected = {wheel["sha256"] for wheel in packages.values()}
                else:
                    wheel = report["previous_wheel" if edition == "previous" else "wheel"]
                    expected = {wheel["sha256"]}
                require(ready["edition"] == edition and ready["original_stores_used"] is False
                        and {wheel["wheel_sha256"] for wheel in ready["packages"]} == expected,
                        f"Unexpected packages or source store in the {edition} Lineage replay")
                for terminal in ("server_terminal", "browser_terminal"):
                    require(verify_file(root, capture[terminal]).read_text(encoding="utf-8-sig").strip() == "0",
                            f"The {edition} Lineage replay did not shut down successfully")
            for proof in (*capture["screenshots"], capture["browser_runner"]):
                verify_file(root, proof)
    if verify_artifacts:
        previous = verify_file(root, report["previous_wheel"])
        corrected = verify_file(root, report["wheel"])
        require(compare_backend(previous, corrected) == report["identical_backend_members"],
                "The Lineage wheel changed the packaged backend")
        cases = observe_junit(verify_file(root, report["focused_junit"]))
        require(len(cases) == report["focused_passed"] and all(outcomes == ["passed"] for outcomes in cases.values()),
                "A focused Lineage test is missing or did not pass")
        if "focus_order_replay" in report:
            verify_focus_order_replay(root, report)
        else:
            initial = observe_junit(verify_file(root, report["initial_full_junit"]))
            failures = {name for name, outcomes in initial.items() if {"failure", "error"}.intersection(outcomes)}
            rechecked = observe_junit(verify_file(root, report["reconciliation_junit"]))
            require(len(failures) == 10 and failures <= rechecked.keys()
                    and len(rechecked) == report["reconciliation_passed"]
                    and all(outcomes == ["passed"] for outcomes in rechecked.values()),
                    "The focus-candidate order correction did not pass the affected frontend tests")
        full = report.get("full_frontend", {})
        if "replay" in full:
            verify_lineage_full_frontend(root, report, release)
        elif full:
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
        if "browser_replay_server" in report:
            verify_file(root, report["browser_replay_server"])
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


def verify_lineage_node_keyboard(root: Path, matrix: dict, entries: dict, *, verify_artifacts: bool) -> dict:
    report = read_json(root / NODE_REPORT)
    earlier = read_json(root / REPORT)
    require(report["previous_product"] == earlier["product_commit"] and report["previous_wheel"] == earlier["wheel"]
            and all(not case["keyboardNodeSelectsDetail"] for capture in earlier["editions"].values()
                    for case in capture["observations"]["results"]),
            "Incorrect pre-correction Lineage node behavior or wheel")
    changed = git("diff", "--name-only", report["previous_product"], report["product_commit"], "--", "frontend/src/")
    require(set(changed.decode().splitlines()) == NODE_FILES, "Unexpected Lineage node source changes")
    linked = {identity for identity, row in matrix.items() if row["path"] in NODE_FILES and row["disposition"] == "MODIFY"}
    require(all(NODE_REPORT in entries[identity]["evidence"] for identity in linked)
            and {f"files:community:{path}" for path in NODE_FILES} <= linked, "Missing Lineage node modification authority")
    browser = report["browser"]
    cases = browser["observations"]["cases"]
    require(not browser["observations"]["writes"] and not browser["observations"]["errors"]
            and [(case["viewport"]["width"], case["viewport"]["height"]) for case in cases] == VIEWPORTS,
            "Unexpected Lineage node browser scope")
    for case in cases:
        require(case["selectedByEnter"] == "Lineage Bug" and case["selectedBySpace"] == "Lineage Test"
                and case["keyboardOpenedDetails"] and case["focusRestored"] and case["sourcePathExpanded"]
                and case["description"] == "Press Enter or Space to select this node. Use Show details to open the selected entity."
                and case["enterTabs"] > 0 and case["spaceTabs"] > 0 and case["exposedPrecedes"] == 7,
                "Lineage keyboard selection, detail opening or graph navigation failed")
    if verify_artifacts:
        old_wheel, wheel = (verify_file(root, report[key]) for key in ("previous_wheel", "wheel"))
        require(compare_backend(old_wheel, wheel) == report["identical_backend_members"],
                "Lineage node correction changed packaged backend members")
        ready = read_json(verify_file(root, browser["ready"]))
        require(ready["wheel"]["wheel_sha256"] == report["wheel"]["sha256"], "Browser used a different wheel")
        served = read_json(verify_file(root, report["served_assets"]))
        require(len(served["served_files"]) == report["served_asset_count"] == 79,
                "Lineage node wheel did not serve every asset")
        verify_served_frontend(wheel, served)
        current_api = read_json(verify_file(root, report["openapi"]))
        previous_api = read_json(verify_file(root, earlier["native_openapi"]))
        require(current_api == previous_api, "Lineage node wheel changed the live OpenAPI document")
        runtime = read_json(verify_file(root, report["live_runtime"]))
        earlier_release = read_json(root / "inventory/r5-lineage-wheel-release-qualification.json")
        prior_runtime = read_json(verify_file(root, earlier_release["artifacts"]["live"]))
        stable = ("openapi_canonical_sha256", "framework_http", "public_tools", "published_and_fallback_resources",
                  "unassigned_board_fallback_refused")
        require(runtime["wheel_source_commit"] == report["product_commit"] and runtime["wheel_sha256"] == report["wheel"]["sha256"]
                and runtime["original_stores_used"] is False and all(runtime[key] == prior_runtime[key] for key in stable)
                and len(runtime["public_tools"]) == 19 and len(runtime["published_and_fallback_resources"]) == 8,
                "Lineage node wheel differs in the authenticated MCP catalog or live REST documentation")
        capture = verify_file(root, browser["log"]).read_text(encoding="utf-8-sig").splitlines()
        require(capture[0] == "### Result" and json.loads(capture[1]) == browser["observations"],
                "Lineage node browser evidence changed")
        if "clean_console" in browser:
            console = verify_file(root, browser["clean_console"]).read_text(encoding="utf-8-sig")
            require(browser["runtime_activation_503"] == 0 and console.strip().splitlines() == [
                "### Result", "Total messages: 0 (Errors: 0, Warnings: 0)",
            ], "Unexpected messages in the installed Lineage browser replay")
        else:
            first_line, last_line = browser["console_span"]
            console = verify_file(root, browser["console"])
            require(any(f"{console.name}#L{first_line}-L{last_line}" in line for line in capture),
                    "Lineage browser console range differs from its capture")
            messages = console.read_text(encoding="utf-8-sig").splitlines()[first_line - 1:last_line]
            activation_errors = [line for line in messages if "[ERROR]" in line]
            require(len(activation_errors) == browser["runtime_activation_503"]
                    and all("status of 503" in line and "/runtime/activate" in line for line in activation_errors),
                    "Unexpected browser runtime recovery evidence")
        state = read_json(verify_file(root, browser["read_only"]))
        require(state["before_sha256"] == state["after_sha256"] and state["original_stores_used"] is False
                and state["tables"] == {"ideations": 2, "specs": 5, "cards": 6,
                                        "spec_dependencies": 5, "card_dependencies": 4},
                "Lineage node navigation did not leave the fixture unchanged")
        for proof in (browser["runner"], report["server_runner"], report["live_runner"], *browser["screenshots"]):
            verify_file(root, proof)
        focused = observe_junit(verify_file(root, report["focused_junit"]))
        red = verify_file(root, report["red_log"]).read_text(encoding="utf-8-sig")
        require(len(focused) == report["focused_passed"] == 31 and all(case == ["passed"] for case in focused.values())
                and "2 failed | 25 skipped" in red and 'data-selected="false"' in red,
                "Lineage node regressions did not fail before and pass after the change")
        full = report["full_frontend"]
        require(full["files"] == 309 and full["passed"] == 3188, "Unexpected Lineage node suite scope")
        if "replay" in full:
            require(full["replay"] == TASK_THRESHOLD_REPORT.as_posix(), "Unknown Lineage node suite replay")
            threshold = read_json(root / TASK_THRESHOLD_REPORT)
            verify_full_frontend_replay(
                root, threshold["release_qualification"]["frontend_replay"],
                {"lineage": report["product_commit"], "threshold": threshold["source_commit"]},
                {"lineage": full["passed"], "threshold": threshold["release_qualification"]["frontend"]["passed"]},
                full["files"],
            )
        else:
            records = ElementTree.parse(verify_file(root, full["junit"]))
            require(len(records.findall(".//testsuite")) == full["files"]
                    and len(records.findall(".//testcase")) == full["passed"]
                    and not any(records.findall(f".//{outcome}") for outcome in ("failure", "error", "skipped")),
                    "Lineage node release frontend suite is incomplete")
    return {"browser_views": len(cases), "focused_passed": report["focused_passed"],
            "frontend_passed": report["full_frontend"]["passed"], "served_asset_count": report["served_asset_count"]}
