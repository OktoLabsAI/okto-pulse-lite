"""Verify paired installed evidence for the retained architecture boundary editor."""

import json
from struct import unpack

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json


REPORT = "inventory/r5-architecture-boundaries-browser-verification.json"
VIEWPORTS = {"desktop": [1440, 960], "mobile": [390, 844]}


def verify_architecture_boundaries(root, matrix, entries, *, verify_artifacts):
    report = read_json(root / REPORT)
    require(report["baseline_commit"] == BASELINES["community"][1]
            and report["source_commit"] == read_json(
                root / "inventory/r5-current-generated-frontend-review.json",
            )["source_commit"], "Architecture boundaries used an unexpected revision")
    for path, blob in report["source_blobs"].items():
        for revision in (report["baseline_commit"], report["source_commit"], "HEAD"):
            require(git("rev-parse", f"{revision}:{path}").decode().strip() == blob,
                    f"Architecture boundary source changed for {path}")
    identities = [f"files:community:{path}" for path in report["source_blobs"]]
    for identity in [*identities, report["ui_identity"]]:
        require(matrix[identity]["disposition"] == "KEEP" and REPORT in entries[identity]["evidence"],
                f"No preservation evidence link for {identity}")

    tagged, lite = (report["editions"][edition] for edition in ("tagged", "lite"))
    require(tagged["observations"] == lite["observations"], "Architecture boundary outcomes differ by edition")
    actual = lite["observations"]
    require(actual["patches"] == 2 and not actual["unexpectedWrites"] and not actual["errors"]
            and len(actual["results"]) == 2 and {case["device"] for case in actual["results"]} == VIEWPORTS.keys(),
            "Unexpected native writes, errors or viewports during boundary editing")
    if verify_artifacts:
        packages = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")["tagged_wheels"]
        expected_wheels = {
            "tagged": {artifact["sha256"] for artifact in packages.values()},
            "lite": {read_json(root / "inventory/r5-current-generated-frontend-review.json")["wheel"]["sha256"]},
        }
        for edition, capture in report["editions"].items():
            files = {name: verify_file(root, proof) for name, proof in capture["captures"].items()}
            fixture = read_json(files["ready.json"])
            restart = read_json(files["restart.json"])
            ledger = read_json(files["ledger.json"])
            heading, browser, *_ = files["browser.log"].read_text(encoding="utf-8").splitlines()
            require(heading == "### Result" and json.loads(browser) == actual
                    and fixture["edition"] == edition and fixture["packages"] == capture["packages"]
                    and {package["sha256"] for package in fixture["packages"]} == expected_wheels[edition]
                    and fixture["original_stores_used"] is False and restart["original_stores_used"] is False
                    and all(files[stage + ".exit"].read_text().strip() == "0" for stage in ("browser", "server"))
                    and ledger["database_mode"] == "read-only disposable copy" and ledger["integrity"] == "ok",
                    f"The {edition} architecture boundary replay used different browser or storage evidence")
            for case in actual["results"]:
                device = case["device"]
                subject, persisted = fixture["subjects"][device], restart["cases"][device]
                version = subject["initial_version"]
                require(case["viewport"] == VIEWPORTS[device] and case["status"] == 200
                        and all(case[key] for key in ("blank", "horizontallyVisible", "keyboardAcknowledgement",
                                                     "unacknowledgedSaveNoWrite"))
                        and case["before"] == fixture["initial_boundaries"]
                        and case["savedBoundaries"] == persisted["boundaries"] == fixture["expected_boundaries"]
                        and case["savedVersion"] == persisted["version"] == version + 1
                        and subject["unacknowledged_create_status"] == 409
                        and persisted["unacknowledged_patch_status_after_restart"] == 409
                        and persisted["same_after_restart"] and persisted["refusal_preserved_version"],
                        f"The {edition} {device} boundary save or warning refusal differs")
                observed = ledger["cases"][device]
                require(observed["acknowledgements"] == [
                    [version, "user", "Checked fixture coverage warnings."],
                    [version + 1, "user", "Reviewed in Architecture tab before save."],
                ] and observed["current_findings"] == [[version + 1, "entity_without_diagram", "active"]],
                    f"The {edition} {device} warning acknowledgement affected the active finding")
                image = capture["screenshots"][device]
                with verify_file(root, image).open("rb") as stream:
                    png = stream.read(24)
                require(png.startswith(b"\x89PNG\r\n\x1a\n")
                        and list(unpack(">II", png[16:24])) == image["crop_dimensions"],
                        f"Unexpected crop dimensions for {edition} {device}")
        focused = {name: verify_file(root, proof) for name, proof in report["focused"].items()}
        cases = observe_junit(focused["boundaries.xml"])
        require(report["focused_passed"] == len(cases) == 2 and all(value == ["passed"] for value in cases.values())
                and focused["boundaries.exit"].read_text().strip() == "0", "Incomplete architecture boundary tests")
        verify_file(root, report["fixture_runner"])
        verify_file(root, report["ledger_runner"])
    return {"editions": len(report["editions"]), "viewports_per_edition": len(VIEWPORTS),
            "focused_passed": report["focused_passed"]}
