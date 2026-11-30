"""Verify the installed Card impact prompt and native delivery selection replay."""

import json

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json


REPORT = "inventory/r5-card-impact-selection-browser-verification.json"
VIEWPORTS = {"desktop": [1440, 960], "mobile": [390, 844]}


def verify_card_impact_selection(root, matrix, entries, *, verify_artifacts):
    report = read_json(root / REPORT)
    current = read_json(root / "inventory/r5-current-generated-frontend-review.json")
    require(report["baseline_commit"] == BASELINES["community"][1]
            and report["source_commit"] == current["source_commit"], "Unexpected Card report source revisions")
    for path, blob in report["source_blobs"].items():
        for commit in (report["baseline_commit"], report["source_commit"], "HEAD"):
            require(git("rev-parse", f"{commit}:{path}").decode().strip() == blob,
                    f"Card report component or test source differs for {path}")
    expected_ids = {f"files:community:{path}" for path in report["source_blobs"]}
    expected_ids.update((report["impact_ui_identity"], report["selection_ui_identity"]))
    require(expected_ids == set(report["coverage_ids"]), "Unexpected Card report coverage links")
    for identity in expected_ids:
        require(matrix[identity]["disposition"] == "KEEP" and REPORT in entries[identity]["evidence"],
                f"Missing Card report preservation evidence for {identity}")

    editions = report["editions"]
    require(set(editions) == {"tagged", "lite"}
            and editions["tagged"]["observations"] == editions["lite"]["observations"],
            "The installed Card report outcomes differ")
    for device in VIEWPORTS:
        tagged_image, lite_image = (editions[edition]["screenshots"][device] for edition in ("tagged", "lite"))
        require(tagged_image["sha256"] == lite_image["sha256"], f"The paired {device} impact editor images differ")
    browser = editions["lite"]["observations"]
    require(browser["linkedPrimaryAction"] == "Delivery report" and browser["legacyControlsAbsent"]
            and browser["moveRequests"] == 4 and not browser["otherWrites"] and not browser["errors"]
            and len(browser["observed"]) == 2 and {case["device"] for case in browser["observed"]} == VIEWPORTS.keys(),
            "Unexpected Card report routes, writes or viewports")
    for case in browser["observed"]:
        require(case["viewport"] == VIEWPORTS[case["device"]] and case["refused"] == 409
                and case["gate"] == "impact_evidence_required" and case["draftRetained"]
                and case["saved"] == 200 and case["state"] == "validation" and case["impactVisible"]
                and case["impactRows"] == 1, "The impact prompt did not retain and save the corrected draft")

    if verify_artifacts:
        tagged_wheels = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")["tagged_wheels"]
        wheel_hashes = {"tagged": {wheel["sha256"] for wheel in tagged_wheels.values()},
                        "lite": {current["wheel"]["sha256"]}}
        for edition, replay in editions.items():
            files = {name: verify_file(root, proof) for name, proof in replay["captures"].items()}
            ready = read_json(files["ready.json"])
            first, result, *_ = files["browser.log"].read_text(encoding="utf-8").splitlines()
            require(first == "### Result" and json.loads(result) == browser
                    and ready["edition"] == edition and ready["packages"] == replay["packages"]
                    and {wheel["sha256"] for wheel in ready["packages"]} == wheel_hashes[edition]
                    and ready["legacy_link_fixture"] and ready["unlinked_creation_status"] == 400
                    and ready["original_stores_used"] is False
                    and all(files[stage + ".exit"].read_text().strip() == "0" for stage in ("browser", "server")),
                    f"Unexpected {edition} Card report browser or fixture")
            restart = read_json(files["restart.json"])
            require(restart["original_stores_used"] is False and restart["impact_evidence_mode"] == "require"
                    and set(restart["cases"]) == {"desktop", "mobile", "linked"},
                    f"Unexpected {edition} report readback after restart")
            for case in restart["cases"].values():
                require(case["status"] == "validation" and case["conclusions"] == 1
                        and case["impact_file"]["path"] == ready["synthetic_impact_path"]
                        and case["before_restart_sha256"] == case["after_restart_sha256"],
                        f"The {edition} report changed across restart")
            selection = restart["selection"]
            require(selection["rows_before"] == 2 and selection["stale_status"] == 409
                    and selection["stale_detail"] == "delivery_revision_conflict" and selection["stale_preserved_card"]
                    and selection["save_status"] == 200 and selection["both_records_preserved"]
                    and len(selection["sealed_ids"]) == 1 and selection["excluded_id"] not in selection["sealed_ids"],
                    f"The {edition} retained delivery selection was not sealed correctly")
            for proof in replay["screenshots"].values():
                verify_file(root, proof)
        focused = {name: verify_file(root, proof) for name, proof in report["focused"].items()}
        cases = observe_junit(focused["focused.xml"])
        require(report["focused_passed"] == len(cases) == 13 and all(outcome == ["passed"] for outcome in cases.values())
                and focused["focused.exit"].read_text().strip() == "0", "The Card editor tests did not pass")
        verify_file(root, report["fixture_runner"])

    return {"editions": len(editions), "impact_views_per_edition": len(VIEWPORTS),
            "focused_passed": report["focused_passed"]}
