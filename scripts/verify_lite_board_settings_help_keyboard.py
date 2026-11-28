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
    for edition, data in report["editions"].items():
        inspect_browser(data["observed"], edition)
        require(len(data["screenshots"]) == 4 and {
            (item["width"], item["state"]) for item in data["screenshots"]
        } == {(width, state) for width in VIEWPORTS for state in ("global", "help")},
                f"Board settings screenshots are incomplete in {edition}")
        if verify_artifacts:
            lines = verify_file(root, data["browser_log"]).read_text(encoding="utf-8-sig").splitlines()
            require(lines[0] == "### Result" and json.loads(lines[1]) == data["observed"],
                    f"Board settings browser capture does not match {edition}")
            verify_file(root, data["fixture"])
            for item in data["screenshots"]:
                capture = verify_file(root, item).read_bytes()
                require(capture.startswith(b"\x89PNG\r\n\x1a\n")
                        and struct.unpack(">II", capture[16:24]) == (item["width"], VIEWPORTS[item["width"]]),
                        f"Board settings screenshot dimensions do not match {edition}")
    if verify_artifacts:
        for artifact in (report["runner"], *report["tagged_wheels"].values(), report["lite_wheel"]):
            verify_file(root, artifact)
        test_file = verify_file(root, report["frontend_tests"]["junit"])
        junit = ElementTree.parse(test_file)
        tests = list(junit.iter("testcase"))
        require(len(tests) == 71 and len(list(junit.iter("testsuite"))) == 6
                and all(child.tag not in {"failure", "error", "skipped"} for test in tests for child in test),
                "Board settings JUnit outcomes differ from the retained results")
    return {
        "tested_editions": len(report["editions"]),
        "viewports_per_edition": len(VIEWPORTS),
        "lite_checkpoint_passes_per_viewport": len(SHARED_EXPECTATIONS | BASELINE_MISSING),
        "tagged_missing_checkpoints_per_viewport": len(BASELINE_MISSING),
        "frontend_test_passes": report["frontend_tests"]["passed"],
        "a62_status": report["a62_status"],
    }
