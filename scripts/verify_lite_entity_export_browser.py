"""Verify tagged Entity Export inventory bindings and paired browser behavior."""

import json
from pathlib import Path
import re
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git
from verify_lite_a16_gate_coverage import verify_policy_lite_install
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-entity-export-browser-verification.json"
VIEWPORT_REPORT = "inventory/r5-entity-export-viewport-pair.json"
CAPTURE_SOURCE = "entity_export"
CAPTURE_NAMES = {"settings-story-1440.png", "settings-spec-1440.png",
                 "preview-story-390.png", "preview-spec-390.png"}
SUBJECTS = {
    "story": ("markdown", ".md", "The operator can retrieve a stable fixture report."),
    "spec": ("html", ".html", "The preview report must preserve this exact Spec description."),
}
CHECKPOINTS = {
    "modalNamed", "focusEntered", "tabWrap", "previewKeyboard", "previewTitle",
    "closesAfterDownload", "restoredFocus", "restoredParentModal", "downloadBodyVerified",
}
LAUNCHERS = {
    "story": "stories/StoryModal.tsx",
    "ideation": "ideations/IdeationModal.tsx",
    "refinement": "refinements/RefinementModal.tsx",
    "spec": "specs/SpecModal.tsx",
    "card": "kanban/CardModal.tsx",
}


def verify_keyboard_dismissal(root, report):
    evidence = report["keyboard_dismissal"]
    observations = evidence["observations"]
    installed = json.loads((root / report["installation_evidence"]).read_bytes())["editions"]
    cases = [(subject, width, height) for width, height in report["viewports"].values() for subject in SUBJECTS]
    controls = ("escapeFromPreviewTab", "cancelWithEnter", "closeWithSpace")
    require(set(observations) == {"baseline", "lite"}, "Missing paired Entity Export dismissal observations")
    verify_file(root, evidence["browser_driver"])
    browsers = {}
    preview_focus_cases = 0
    for edition, artifacts in observations.items():
        require(artifacts["installation"] == installed[edition], f"Entity Export installation differs for {edition}")
        verify_file(root, artifacts["installation"])
        browser = json.loads(verify_file(root, artifacts["browser"]).read_bytes())
        readbacks = json.loads(verify_file(root, artifacts["readbacks"]).read_bytes())
        require(readbacks["edition"] == edition and readbacks["sqlite_integrity"] == "ok"
                and readbacks["original_stores_used"] is False
                and readbacks["before"] == readbacks["after"] == readbacks["restart"]
                and set(readbacks["before"]) == set(SUBJECTS),
                f"Entity Export dismissal readbacks differ for {edition}")
        runs = browser["runs"]
        require(browser["browserVersion"] and browser["exportDownloads"] == browser["subjectWrites"] == 0
                and [(run["entity"], run["width"], run["height"]) for run in runs] == cases,
                f"Entity Export dismissal coverage differs for {edition}")
        for run in runs:
            require(all(run[key] is True for key in (*controls, "restoredFocusAndParent")),
                    f"Entity Export dialog controls or focus restoration differ for {edition}")
            preview = run["sandboxedPreview"]
            if run["entity"] == "story":
                require(preview is None, f"Markdown preview reported a frame in {edition}")
                continue
            require(preview["tabCount"] > 0 and preview["reachedByTab"] is True and preview["escapeClosed"] is False
                    and preview["tabExit"] == {"presses": 12, "leftFrame": False, "stayedInDialog": True}
                    and preview["recovery"] == "focus-cancel-then-enter" and preview["restored"] is True,
                    f"The inherited HTML preview focus result differs for {edition}")
            preview_focus_cases += 1
        browsers[edition] = browser
    require(browsers["baseline"] == browsers["lite"], "Entity Export dismissal behavior differs between editions")
    return {
        "verified_dismissal_controls": len(controls) * len(cases) * len(observations),
        "inherited_html_preview_focus_cases": preview_focus_cases,
    }


def verify_viewport_replay(root, *, verify_artifacts):
    report = json.loads((root / VIEWPORT_REPORT).read_bytes())
    viewports = {"desktop": [1440, 960], "mobile": [390, 844]}
    editions = report["editions"]
    require(report["viewports"] == viewports and report["original_stores_used"] is False
            and report["baseline_commit"] == BASELINES["community"][1]
            and set(editions) == {"baseline", "lite"},
            "Incomplete paired Entity Export viewport replay")
    cases = [(subject, width) for width, _ in viewports.values() for subject in SUBJECTS]
    sizes = {f"{state}-{subject}-{width}.png": (width, height)
             for width, height in viewports.values() for subject in SUBJECTS for state in ("settings", "preview")}
    for edition, evidence in editions.items():
        runs = evidence["browser_observations"]["runs"]
        screenshots = evidence["screenshots"]
        require([(run["entity"], run["width"]) for run in runs] == cases and screenshots.keys() == sizes.keys(),
                f"Unexpected subjects or frames in the Entity Export {edition} viewport replay")
        for name, image in screenshots.items():
            require((image["width"], image["height"]) == sizes[name], f"Entity Export viewport differs for {name}")
            if verify_artifacts:
                verify_file(root, image)
        for run in runs:
            subject, width = run["entity"], run["width"]
            format_name, extension, text = SUBJECTS[subject]
            require(all(run[key] is True for key in CHECKPOINTS - {"downloadBodyVerified"})
                    and run["format"] == format_name and run["scope"] == "current"
                    and run["downloadStatus"] == 200 and run["filename"].endswith(extension)
                    and run["sandboxed"] is (True if format_name == "html" else None),
                    f"Entity Export final browser checks differ for {edition}: {subject} {width}")
            if verify_artifacts:
                download = f"report-{subject}-{width}{extension}"
                raw = verify_file(root, evidence["downloads"][download]).read_bytes()
                require(f"Export audit {subject.capitalize()}".encode() in raw and text.encode() in raw
                        and (format_name != "html" or (b"<!doctype html" in raw.lower() and b"<script" not in raw.lower())),
                        f"Entity Export final download differs for {edition}: {download}")
        if verify_artifacts:
            artifacts = evidence["artifacts"]
            observed = json.loads(verify_file(root, artifacts["observed.json"]).read_bytes())
            log = verify_file(root, artifacts["browser.log"]).read_text(encoding="utf-8-sig")
            browser = re.search(r"### Result\s*(\{[^\n]+\})", log)
            require(browser is not None and json.loads(browser[1]) == evidence["browser_observations"],
                    f"Entity Export final browser log differs for {edition}")
            require(set(observed["before"]) == set(SUBJECTS)
                    and observed["before"] == observed["after"] == observed["restart"]
                    and observed["edition"] == edition and observed["sqlite_integrity"] == "ok"
                    and observed["original_stores_used"] is False,
                    f"Entity Export final source readback differs for {edition}")
            for terminal in (artifacts["browser.exit"], evidence["server_exit"]):
                require(verify_file(root, terminal).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Entity Export final viewport replay exited unsuccessfully for {edition}")
    require(editions["baseline"]["browser_observations"] == editions["lite"]["browser_observations"],
            "Entity Export final viewport outcomes differ")
    if verify_artifacts:
        verify_file(root, report["fixture_runner"])
        verify_file(root, report["browser_driver"])
    return {
        "viewport_cases_per_edition": len(cases), "viewport_captures": len(sizes) * len(editions),
        **verify_keyboard_dismissal(root, report),
    }


def verify_entity_export_browser(root, ui, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    latest = json.loads((root / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
    tagged = json.loads((root / "inventory/r5-bug-learning-board-restart-verification.json").read_bytes())
    require(report["baseline"] == tagged["tagged_commits"] and report["tagged_wheels"] == tagged["tagged_wheels"]
            and report["lite_source_commit"] == latest["source_commit"] and report["lite_wheel"] == latest["wheel"],
            "Entity Export used the wrong pinned or current installed edition")
    sources = report["export_source_blobs"]
    require(set(sources) == {
        "frontend/src/components/export/EntityExportButton.tsx",
        "frontend/src/components/export/EntityExportDialog.tsx",
    }, "Entity Export source identities are incomplete")
    for path, blob in sources.items():
        require(blob == git("rev-parse", f"{report['baseline']['community']}:{path}").decode().strip()
                == git("rev-parse", f"{report['lite_source_commit']}:{path}").decode().strip(),
                f"Tagged and installed entity export source differs for {path}")
    require(report["launcher_sources"] == LAUNCHERS, "Entity Export must retain the five tagged UI launchers")
    for entity, module in LAUNCHERS.items():
        path = f"frontend/src/components/{module}"
        for commit in (report["baseline"]["community"], report["lite_source_commit"]):
            source = git("show", f"{commit}:{path}").decode()
            require(re.search(rf'<EntityExportButton\b[^>]*\bentityType="{entity}"', source) is not None,
                    f"The {entity} export launcher was missing at {commit}")
    captures = json.loads((root / "inventory/ui-baseline-captures.json").read_bytes())
    bound = {key for key, row in captures["entries"].items() if row["source"] == CAPTURE_SOURCE}
    require(bound == set(report["ui_bindings"])
            and {identity for identity, row in entries.items() if REPORT in row["evidence"]} == bound
            and all(ui[identity]["screenshot_baseline"] == report["ui_bindings"][identity] for identity in bound),
            "Entity Export declarations and tagged captures are not linked")

    editions = {"tagged", "lite"}
    require(set(report["browser"]) == set(report["screenshots"]) == editions,
            "Entity Export requires both installed editions")
    fresh = report.get("qualified_replay")
    if fresh:
        require(set(fresh["editions"]) == editions, "Entity Export replay must cover both installed editions")
    outcomes = {}
    for edition, capture in report["browser"].items():
        replay = fresh["editions"][edition] if fresh else None
        runs = capture["runs"]
        require(capture["subject_state_unchanged"]
                and capture["provenance"]["original_stores_used"] is False
                and capture["provenance"]["installed_package_members"] > 0
                and capture["provenance"]["artifacts"] == (
                    {"lite": latest["wheel"]} if edition == "lite" else tagged["tagged_wheels"]
                )
                and [(row["entity"], row["width"]) for row in runs]
                == [(subject, width) for width in (1440, 390) for subject in SUBJECTS]
                and capture["preflight"] == {subject: {"complete": True, "formats": ["html", "markdown"]}
                                              for subject in SUBJECTS},
                f"Entity Export {edition} missed a subject, viewport or scope")
        require(set(report["screenshots"][edition]) == CAPTURE_NAMES, f"Missing Entity Export screenshots for {edition}")
        outcomes[edition] = []
        for row in runs:
            format_name, extension, text = SUBJECTS[row["entity"]]
            require(all(row[key] is True for key in CHECKPOINTS)
                    and row["format"] == format_name and row["scope"] == "current"
                    and row["downloadStatus"] == 200 and row["filename"].endswith(extension)
                    and row["sandboxed"] is (True if format_name == "html" else None),
                    f"Entity Export {edition} lost a native browser or download checkpoint")
            outcomes[edition].append(row)
            if verify_artifacts:
                downloads = replay["downloads"] if replay else report["downloads"][edition]
                evidence = downloads[f"{row['entity']}-{row['width']}"]
                raw = verify_file(root, evidence).read_bytes()
                require(f"Export audit {row['entity'].capitalize()}".encode() in raw
                        and text.encode() in raw and evidence["path"].endswith(extension)
                        and (format_name != "html" or
                             (b"<!doctype html" in raw.lower() and b"<script" not in raw.lower())),
                        f"Downloaded Entity Export contents differ for {edition}")
        if verify_artifacts:
            expected_capture = capture
            observed = report["captures"][edition]
            if replay:
                observed = replay["observed"]
                if edition == "lite":
                    provenance = {**capture["provenance"], "artifacts": {"lite": fresh["lite"]["wheel"]}}
                    expected_capture = {**capture, "provenance": provenance}
                require(verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"Entity Export replay exited unsuccessfully for {edition}")
                verify_file(root, replay["log"])
                require(len(replay["downloads"]) == len(runs), f"Entity Export download count changed for {edition}")
            require(json.loads(verify_file(root, observed).read_bytes()) == expected_capture,
                    f"Raw Entity Export observations differ for {edition}")
            for image in report["screenshots"][edition].values():
                verify_file(root, image)
    require(outcomes["lite"] == outcomes["tagged"], "Entity Export browser outcomes diverged between editions")
    comparison = report["visual_comparison"]
    require({row["image"] for row in comparison["pairs"]} == CAPTURE_NAMES
            and len(comparison["pairs"]) == len(CAPTURE_NAMES)
            and not comparison["unpaired_baseline"]
            and all(0 <= row["pixels_changed"] <= row["pixels_total"]
                    and row["pixels_total"] == row["viewport"][0] * row["viewport"][1] for row in comparison["pairs"]),
            "Entity Export visual comparison omitted a viewport or a measured capture")
    if verify_artifacts:
        tests = report["vitest"]
        if fresh:
            verify_policy_lite_install(root, report["lite_source_commit"], fresh["lite"])
            verify_file(root, fresh["local_runner"])
            verify_file(root, fresh["helper"])
            tests = fresh["vitest"]
            require(not git("diff", "--name-only", report["lite_source_commit"], tests["source_commit"], "--",
                            "frontend/src/components/export", "frontend/src/lib/entity-export",
                            "frontend/vitest.config.ts"),
                    "Entity Export tests differ from the qualified source")
            require(verify_file(root, tests["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    "Entity Export focused tests exited unsuccessfully")
            verify_file(root, tests["log"])
        else:
            verify_file(root, report["lite_wheel"])
        for witness in (*report["tagged_wheels"].values(), *report["runners"]):
            verify_file(root, witness)
        testcases = ElementTree.parse(verify_file(root, tests["junit"])).findall(".//testcase")
        require(len(testcases) == report["vitest"]["passed"] == 21
                and all(child.tag not in {"failure", "error", "skipped"} for case in testcases for child in case),
                "Entity Export focused tests did not all pass")
    viewport_replay = verify_viewport_replay(root, verify_artifacts=verify_artifacts)
    return {"tagged_ui_bindings": len(bound), "retained_launcher_bindings": len(LAUNCHERS),
            "paired_browser_cases": len(outcomes["tagged"]),
            "verified_downloads": sum(map(len, outcomes.values())), "focused_tests": report["vitest"]["passed"],
            **viewport_replay}
