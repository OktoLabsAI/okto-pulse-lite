"""Verify the installed Excalidraw import keyboard and data round trip."""

import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = Path("inventory/r5-excalidraw-import-keyboard.json")
ARCHITECTURE = Path("frontend/src/components/architecture")
SOURCE_AUTHORITY = {
    (ARCHITECTURE / "ArchitectureTab.tsx").as_posix(): "A1-10/K13/A62",
    (ARCHITECTURE / "ExcalidrawImportDialog.tsx").as_posix(): "K13/A62",
    (ARCHITECTURE / "__tests__/ArchitectureTab.test.tsx").as_posix(): "K13/A62",
    (ARCHITECTURE / "__tests__/ExcalidrawImportDialog.test.tsx").as_posix(): "K13/A62",
}
VIEWPORTS = (1440, 390)


def verify_excalidraw_import_keyboard(root, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    commit = report["source_commit"]
    changed = set(git("diff", "--name-only", report["previous_commit"], commit, "--", "frontend/src")
                  .decode().splitlines())
    require(changed == set(report["source_blobs"]) == SOURCE_AUTHORITY.keys(),
            "The import fix must be confined to the authorized sources")
    for path, blob in report["source_blobs"].items():
        row = matrix[f"files:community:{path}"]
        require(row["disposition"] == "MODIFY" and row["authority"] == SOURCE_AUTHORITY[path]
                and git("rev-parse", f"{commit}:{path}").decode().strip() == blob,
                f"Excalidraw import source evidence or authority differs for {path}")

    require(set(report["browser"]) == {"control", "fixed"} and not report["original_stores_used"],
            "Excalidraw import requires paired isolated installations")
    for edition, capture in report["browser"].items():
        fixed = edition == "fixed"
        require([row["width"] for row in capture["runs"]] == list(VIEWPORTS),
                f"Missing keyboard or viewport observations in {edition}")
        for row in capture["runs"]:
            require(row["named"] == row["modal"] == row["focusEntered"] == fixed,
                    f"Unexpected Excalidraw import accessibility in {edition}")
            if fixed:
                require(all(row[name] for name in ("wrapsBack", "wrapsForward", "restored", "restoredAfterImport"))
                        and row["postImportFocus"] == "refresh"
                        and row["layout"]["modalFits"] and row["layout"]["submitFits"]
                        and row["layout"]["editorWidth"] >= 240
                        and row["read_back"] == {"format": "excalidraw_json", "type": "container", "shape": "keyboard-shape"},
                        "Corrected form lost its keyboard interaction or native import result")
        if verify_artifacts:
            raw = json.loads(verify_file(root, report["observations"][edition]).read_bytes())
            require(raw == capture, f"Raw Excalidraw capture differs in {edition}")

    package = report["package"]
    require(report["browser"]["fixed"]["restart_readbacks"] == len(VIEWPORTS)
            and set(report["screenshots"]) == {str(width) for width in VIEWPORTS}
            and package["frontend_tree"] == git("rev-parse", f"{commit}:src/pulse_lite/frontend_dist").decode().strip()
            and package["http_manifest_entries"] == 79 and package["diagram_modules"] == 27,
            "Persistent readback or bundled resources are missing from the installed import evidence")
    if verify_artifacts:
        for proof in (package["diagram_source"], *report["runners"], *report["screenshots"].values()):
            verify_file(root, proof)
        wheel = verify_file(root, report["wheel"])
        prior_wheel = verify_file(root, report["prior_wheel"])
        prefix = "pulse_lite/frontend_dist/"
        dist_info = "okto_pulse_lite-0.4.3.dist-info/"
        metadata = package["build_metadata_changes"]
        require(set(metadata) == {"METADATA", "WHEEL"}
                and all(value.startswith("Metadata-Version: ") for value in metadata["METADATA"])
                and all(value.startswith("Generator: hatchling ") for value in metadata["WHEEL"]),
                "The wheel metadata changed beyond the build generator and metadata format version")
        generated = {dist_info + name for name in (*metadata, "RECORD")}
        with ZipFile(prior_wheel) as before, ZipFile(wheel) as after:
            prior_members, members = set(before.namelist()), set(after.namelist())
            packaged = {name for name in members if name.startswith(prefix)}
            ordinary = members - packaged - generated
            require(len(packaged) == package["packaged_files"] == 80
                    and ordinary == {name for name in prior_members - generated if not name.startswith(prefix)}
                    and len(ordinary) == package["non_frontend_files_identical"]
                    and all(before.read(name) == after.read(name) for name in ordinary),
                    "The rebuilt import package changed a non-frontend payload member")
            for name, (old, new) in metadata.items():
                original = before.read(dist_info + name)
                require(original.count(old.encode()) == 1
                        and original.replace(old.encode(), new.encode()) == after.read(dist_info + name),
                        f"Unverified wheel build metadata difference in {name}")
        served = json.loads(verify_file(root, package["served_assets"]).read_bytes())
        require(served["wheel"] == report["wheel"] and len(served["served_files"]) == package["http_manifest_entries"],
                "The installed browser proof must use the rebuilt wheel")
        cases = ElementTree.parse(verify_file(root, report["vitest"]["junit"])).findall(".//testcase")
        require(len(cases) == report["vitest"]["passed"] == 38
                and all(child.tag not in {"failure", "error", "skipped"} for case in cases for child in case),
                "Focused import and dialog focus tests did not all pass")
    return {"viewports": len(VIEWPORTS), "restart_readbacks": report["browser"]["fixed"]["restart_readbacks"],
            "focused_tests": report["vitest"]["passed"], "served_assets": package["http_manifest_entries"]}
