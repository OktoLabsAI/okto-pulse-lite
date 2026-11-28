"""Check the installed New Story form and its packaged frontend."""

import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-story-form-accessibility-verification.json")
FIELDS = ["title", "topic", "status", "actor", "goal", "benefit", "description", "labels"]
STATUS_HELP = "Converted is set when an ideation is linked through the conversion workflow."
FILES = {
    "frontend/src/components/stories/StoryModal.tsx",
    "frontend/src/components/stories/__tests__/StoriesPanel.test.tsx",
}


def verify_story_form_accessibility(root, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    commit = report["source_commit"]
    require(set(report["source_blobs"]) == FILES
            and set(git("diff", "--name-only", report["preceding_checkout"], commit, "--", "frontend/src")
                    .decode().splitlines()) == FILES,
            "New Story fix must be limited to the approved source and case")
    for path, blob in report["source_blobs"].items():
        row = matrix[f"files:community:{path}"]
        require(row["disposition"] == "MODIFY" and row["authority"] == "K01/A62"
                and git("rev-parse", f"{commit}:{path}").decode().strip() == blob,
                f"New Story proof is missing the authorization or source blob for {path}")

    require(set(report["browser"]) == {"control", "fixed"}, "Missing installed Story comparison")
    for edition, observed in report["browser"].items():
        require([row["width"] for row in observed] == [1440, 390], f"Missing Story viewport for {edition}")
        for row in observed:
            fixed = edition == "fixed"
            require(row["present"] == (FIELDS if fixed else ["status"]) and row["required"] == (3 if fixed else 0)
                    and row["statusHelp"] == (STATUS_HELP if fixed else None)
                    and row["wrapsForward"] and row["wrapsBack"] and row["restored"],
                    f"New Story accessibility changed in {edition} at {row['width']}px")
            require((row["created"] == {"title": f"Keyboard Story at {row['width']}"} and row["read_back"])
                    if fixed else row["created"] is None, "New Story keyboard write lacks native readback")
        if verify_artifacts:
            raw = json.loads(verify_file(root, report["observations"][edition]).read_bytes())
            require(raw["runs"] == observed, f"Installed Story capture differs for {edition}")

    package = report["package"]
    require(package["frontend_tree"] == git("rev-parse", f"{commit}:src/pulse_lite/frontend_dist").decode().strip()
            and package["packaged_frontend_files"] == 80 and package["http_manifest_entries"] == 79
            and package["diagram_modules"] == 27 and not report["fixture"]["original_stores_used"],
            "Packaged Story evidence does not match the installed build")
    if verify_artifacts:
        for item in (report["wheel"], report["prior_wheel"], package["diagram_source"], *report["runners"]):
            verify_file(root, item)
        served = json.loads(verify_file(root, package["served_assets"]).read_bytes())
        require(served["wheel"] == report["wheel"] and len(served["served_files"]) == 79,
                "New Story asset probe used a different wheel")
        cases = ElementTree.parse(verify_file(root, report["vitest"]["junit"])).findall(".//testcase")
        require(len(cases) == report["vitest"]["passed"] == 19
                and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case),
                "New Story test report is incomplete")
    return {"viewports": 2, "named_controls": len(FIELDS), "stories_read_back": 2,
            "focused_tests": report["vitest"]["passed"], "served_assets": package["http_manifest_entries"]}
