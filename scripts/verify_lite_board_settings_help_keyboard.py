"""Verify installed Header and Board settings keyboard navigation."""

import json
from pathlib import Path
import struct
from xml.etree import ElementTree

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-board-settings-help-keyboard-verification.json")
VIEWPORTS = {1440: 900, 390: 844}
SOURCE_FILES = {
    "components/layout/Header.tsx": "MODIFY",
    "components/help/HelpPanel.tsx": "MODIFY",
    "components/board/ChecklistBindingSettings.tsx": "KEEP",
    "components/board/DefaultBoardConfigPanel.tsx": "MODIFY",
    "components/shared/AccessibleTabs.tsx": "MODIFY",
}
BASELINE_MISSING = {
    "menuNamed", "settingsInitialFocus", "settingsWrapBackward", "arrowFocusGlobal",
    "homeFocusBoard", "endFocusGlobal", "arrowWraps", "relatedPanel", "settingsReturns",
    "aboutNamed", "aboutInitialFocus", "aboutWraps", "aboutReturns",
}
SHARED_EXPECTATIONS = {
    "settingsName", "settingsWrapForward", "movementKeepsBoardSelected", "globalSelected",
    "helpInitialFocus", "contextHeading", "oneModal", "contextualHelpTabStaysInside",
    "helpEscape", "settingsRestoredAfterHelp", "helpReturns", "globalTabRetained",
    "settingsEscape", "boardPanelReturns", "boardHelpContext", "boardHelpInitialFocus",
    "boardHelpReturns", "settingsInsideViewport", "aboutEscape", "settingsUnchanged",
}
TAB_COUNTS = {"menuToBoardTabs", "menuToAboutTabs", "tabsToSelectedConfig", "tabsToContextHelp", "tabsToBoardHelp"}
FRONTEND_SUITES = {
    "src/components/board/__tests__/ChecklistBindingSettings.test.tsx",
    "src/components/help/__tests__/HelpPanel.curatedSpecChecklist.test.tsx",
    "src/components/layout/Header.board-settings.test.tsx",
    "src/components/shared/__tests__/AccessibleTabs.test.tsx",
    "src/hooks/__tests__/useDialogFocusTrap.test.tsx",
    "src/hooks/__tests__/useEscapeToClose.test.tsx",
}
DISCLOSURE_TEST = "useDialogFocusTrap > includes a native disclosure in Tab wrapping and skips its collapsed content"


def inspect_browser(report, edition):
    require(len(report["results"]) == 2 and {row["width"]: row["height"] for row in report["results"]} == VIEWPORTS,
            f"Board settings replay has unexpected viewports in {edition}")
    require(report["writes"] and all(
        event == {"method": "POST", "route": "/api/v1/boards/<board>/runtime/activate"}
        for event in report["writes"]
    ), f"Board settings keyboard replay made an unexpected write in {edition}")
    for row in report["results"]:
        checks = {key for key, value in row.items() if type(value) is bool}
        missing = {key for key in checks if not row[key]}
        require(checks == BASELINE_MISSING | SHARED_EXPECTATIONS
                and missing == (BASELINE_MISSING if edition == "tagged" else set())
                and all(type(row[key]) is int and row[key] > 0 for key in TAB_COUNTS)
                and row["focusAfterHelp"] == {
                    "tag": "BUTTON", "label": "Learn about Curated Spec Checklist",
                    "testid": "dbc-checklist-help-link", "focusVisible": True,
                }, f"Board settings focus, tab selection or contextual help changed in {edition}")


def verify_board_settings_help_keyboard(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    source_paths = {"frontend/src/" + path: disposition for path, disposition in SOURCE_FILES.items()}
    require(set(report["source_bindings"]) == source_paths.keys()
            and report["a62_status"] == "PARTIAL" and set(report["editions"]) == {"tagged", "lite"},
            "Board settings replay lost source bindings, a package or its acceptance status")
    for source, disposition in source_paths.items():
        identity = "files:community:" + source
        row = matrix[identity]
        require(row["disposition"] == disposition and (disposition == "KEEP" or "A62" in row["authority"].split("/"))
                and EVIDENCE.as_posix() in entries[identity]["evidence"]
                and git("rev-parse", f"{report['lite_wheel_source_commit']}:{source}").decode("ascii").strip()
                == report["source_bindings"][source],
                f"Board settings replay lacks a matching preserved source binding for {source}")
    require(report["frontend_tests"]["passed"] == 71 and report["frontend_tests"]["suites"] == 6,
            "Board settings replay omitted frontend test results")
    fresh = report.get("qualified_replay")
    if fresh:
        require(fresh["editions"].keys() == report["editions"].keys(), "Board settings replay must cover both editions")
    expected_test_count = 72 if fresh else report["frontend_tests"]["passed"]
    for edition, data in report["editions"].items():
        inspect_browser(data["observed"], edition)
        require(len(data["screenshots"]) == 4 and {
            (item["width"], item["state"]) for item in data["screenshots"]
        } == {(width, state) for width in VIEWPORTS for state in ("global", "help")},
                f"Board settings screenshots are incomplete in {edition}")
        if verify_artifacts:
            replay = fresh["editions"][edition] if fresh else data
            lines = verify_file(root, replay["browser_log"]).read_text(encoding="utf-8-sig").splitlines()
            require(lines[0] == "### Result", f"Board settings browser output is missing in {edition}")
            observed = json.loads(lines[1])
            inspect_browser(observed, edition)
            if fresh:
                expected = [{**row, "tabsToBoardHelp": 66} for row in data["observed"]["results"]]
                require(observed["results"] == expected, f"Board settings keyboard checkpoints changed in {edition}")
                fixture = json.loads(verify_file(root, replay["fixture"]).read_bytes())
                require(fixture["original_stores_used"] is False and fixture["name"] == "Spec editor keyboard fixture"
                        and bool(fixture["board"]), f"Incorrect Board settings fixture in {edition}")
                require(verify_file(root, replay["terminal"]).read_text().strip() == "0",
                        f"Board settings browser replay exited unsuccessfully in {edition}")
            else:
                require(observed == data["observed"], f"Board settings browser capture does not match {edition}")
                verify_file(root, data["fixture"])
            require(len(replay["screenshots"]) == 4 and {
                (item["width"], item["state"]) for item in replay["screenshots"]
            } == {(width, state) for width in VIEWPORTS for state in ("global", "help")},
                    f"Archived Board settings screenshots are incomplete in {edition}")
            for item in replay["screenshots"]:
                capture = verify_file(root, item).read_bytes()
                require(capture.startswith(b"\x89PNG\r\n\x1a\n")
                        and struct.unpack(">II", capture[16:24]) == (item["width"], VIEWPORTS[item["width"]]),
                        f"Board settings screenshot dimensions do not match {edition}")
    if verify_artifacts:
        runner = fresh["runner"] if fresh else report["runner"]
        for artifact in (runner, *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, artifact)
        test_proof = report["frontend_tests"]
        if fresh:
            require(runner["sha256"] == report["runner"]["sha256"], "Board settings historical runner changed")
            runtime_script = verify_file(root, fresh["runtime_script"]).read_text(encoding="utf-8").rstrip("\n")
            historical = verify_file(root, runner).read_text(encoding="utf-8").rstrip("\n")
            capture = "    await page.screenshot({path: 'output/playwright/' + port + '-' + width + '-global.png'});\n"
            ready = "    await launchHelp.waitFor({timeout: 8000});\n"
            require(historical.count(capture) == historical.count(ready) == 1
                    and runtime_script == historical.replace(capture, "").replace(ready, ready + capture),
                    "Board settings keyboard script differs beyond waiting for the capture to load")
            verify_file(root, fresh["controller"])
            verify_file(root, fresh["helper"])
            test_proof = fresh["frontend_tests"]
            require(verify_file(root, test_proof["terminal"]).read_text().strip() == "0",
                    "Board settings focused tests exited unsuccessfully")
            verify_file(root, test_proof["log"])
            paths = {f"frontend/{path}" for path in FRONTEND_SUITES}
            changes = git("diff", "--name-only", report["lite_wheel_source_commit"], test_proof["source_commit"],
                          "--", *sorted(paths)).decode().splitlines()
            require(changes == ["frontend/src/hooks/__tests__/useDialogFocusTrap.test.tsx"],
                    "Unexpected Board settings test source changes")
        test_file = verify_file(root, test_proof["junit"])
        junit = ElementTree.parse(test_file)
        tests = list(junit.iter("testcase"))
        if fresh:
            require({test.attrib["classname"] for test in tests} == FRONTEND_SUITES
                    and sum(test.attrib["name"] == DISCLOSURE_TEST for test in tests) == 1,
                    "Board settings focused tests lack the six suites or disclosure check")
        require(len(tests) == expected_test_count and len(list(junit.iter("testsuite"))) == 6
                and all(child.tag not in {"failure", "error", "skipped"} for test in tests for child in test),
                "Board settings JUnit outcomes differ from the retained results")
    return {
        "tested_editions": len(report["editions"]),
        "viewports_per_edition": len(VIEWPORTS),
        "lite_checkpoint_passes_per_viewport": len(SHARED_EXPECTATIONS | BASELINE_MISSING),
        "tagged_missing_checkpoints_per_viewport": len(BASELINE_MISSING),
        "frontend_test_passes": expected_test_count,
        "a62_status": report["a62_status"],
    }
