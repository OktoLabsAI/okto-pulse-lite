"""Check the installed New Story form and its packaged frontend."""

from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-story-form-accessibility-verification.json")
FIELDS = ["title", "topic", "status", "actor", "goal", "benefit", "description", "labels"]
STATUS_HELP = "Converted is set when an ideation is linked through the conversion workflow."
FRONTEND = "pulse_lite/frontend_dist/"
CONTRACT = FRONTEND + "pulse-frontend-contract.json"
FILES = {
    "frontend/src/components/stories/StoryModal.tsx",
    "frontend/src/components/stories/__tests__/StoriesPanel.test.tsx",
}


def verify_story_form_accessibility(root, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    commit = report["source_commit"]
    rebuilt = report["rebuilt_wheels"]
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
            expected_commit = commit if edition == "fixed" else report["preceding_checkout"]
            require(raw["runs"] == observed and raw["wheel"] == rebuilt[edition] and raw["source_commit"] == expected_commit
                    and raw["created_count"] == (2 if edition == "fixed" else 0)
                    and raw["original_stores_used"] is False and raw["installed_package_members"] > 0,
                    f"Installed Story capture differs for {edition}")

    package = report["package"]
    require(package["frontend_tree"] == git("rev-parse", f"{commit}:src/pulse_lite/frontend_dist").decode().strip()
            and package["packaged_frontend_files"] == 80 and package["http_manifest_entries"] == 79
            and package["diagram_modules"] == 27 and not report["fixture"]["original_stores_used"],
            "Packaged Story evidence does not match the installed build")
    if verify_artifacts:
        for item in report["runners"]:
            source = (root / item["path"]).read_text(encoding="utf-8")
            require(sha256(source.encode()).hexdigest() == item["sha256_lf"], f"Story runner changed: {item['path']}")
        diagrams = json.loads(verify_file(root, package["diagram_source"]).read_bytes())
        require(diagrams["candidate_bundle_git_tree"] == package["frontend_tree"]
                and len(diagrams["resources"]) == package["diagram_modules"],
                "Story diagram evidence used a different frontend bundle")
        served = json.loads(verify_file(root, package["served_assets"]).read_bytes())
        with ZipFile(verify_file(root, rebuilt["control"])) as control, ZipFile(verify_file(root, rebuilt["fixed"])) as fixed:
            require(control.read(CONTRACT) == git("show", f"{report['preceding_checkout']}:src/{CONTRACT}")
                    and fixed.read(CONTRACT) == git("show", f"{commit}:src/{CONTRACT}"),
                    "A Story wheel's frontend manifest differs from its source")
            members = {path for path in fixed.namelist() if not path.startswith(FRONTEND)}
            require(members == {path for path in control.namelist() if not path.startswith(FRONTEND)},
                    "The rebuilt Story wheels contain different non-frontend files")
            changed = {path for path in members if fixed.read(path) != control.read(path)}
            require(len(members - changed) == package["non_frontend_files_identical"]
                    and changed == set(package["different_non_frontend_files"]),
                    "The Story wheels differ outside their frontend and recorded wheel metadata")
            verify_served_frontend(fixed, served, rebuilt["fixed"], package["http_manifest_entries"])
        cases = ElementTree.parse(verify_file(root, report["vitest"]["junit"])).findall(".//testcase")
        require(len(cases) == report["vitest"]["passed"] == 19
                and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case),
                "New Story test report is incomplete")
    return {"viewports": 2, "named_controls": len(FIELDS), "stories_read_back": 2,
            "focused_tests": report["vitest"]["passed"], "served_assets": package["http_manifest_entries"]}


def verify_served_frontend(wheel, served, proof, entries):
    manifest = json.loads(wheel.read(CONTRACT))
    expected = {row["path"]: {"size": row["size"], "sha256": row["sha256"]} for row in manifest["files"]}
    index = wheel.read(FRONTEND + "index.html").replace(b"</head>", b'  <script src="/config.js"></script>\n</head>')
    expected["index.html"] = {"size": len(index), "sha256": sha256(index).hexdigest()}
    require(served["wheel"] == proof and served["served_files"] == expected and len(expected) == entries,
            "The HTTP assets differ from the installed frontend")
