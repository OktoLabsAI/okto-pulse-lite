"""Verify the paired browser evidence for receipt revocation focus."""

import json
from pathlib import Path
import struct

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = "inventory/r5-receipt-revocation-keyboard-verification.json"
MODAL = "frontend/src/components/code-traceability/ReceiptDetailModal.tsx"
VIEWPORTS = {(1440, 900), (390, 844)}
PASSING_CHECKS = {
    "initial", "reverseWrap", "forwardWrap", "fitsViewport", "justificationReached",
    "cancelReached", "openerRestored", "parentRetained",
}
LOST_FOCUS = {"element": "BODY", "label": None, "inReceipt": False}


def verify_receipt_revocation_keyboard(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    tagged = BASELINES["community"][1]
    require(report["decision"] == "UNDECIDED_BLOCKING" and report["tagged_community"] == tagged,
            "The inherited receipt focus decision or tag changed")
    for commit in (tagged, report["lite_source_commit"], "HEAD"):
        require(git("rev-parse", f"{commit}:{MODAL}").decode().strip() == report["modal_git_blob"],
                "Receipt modal source differs from the paired focus evidence")
    protected = {f"files:community:{MODAL}"} | {
        identity for identity in matrix if identity.startswith(f"ui_components:community:{MODAL}#")
    }
    require(all(matrix[identity]["disposition"] == "KEEP" and EVIDENCE in entries[identity]["evidence"]
                for identity in protected), "Receipt modal source lost its preservation evidence")
    require(set(report["editions"]) == {"lite", "tagged"} and report["original_stores_used"] is False,
            "Expected both installed editions and disposable stores")
    for edition, row in report["editions"].items():
        observed = row["observed"]
        require({(result["width"], result["height"]) for result in observed["results"]} == VIEWPORTS
                and len(observed["results"]) == len(VIEWPORTS), f"Unexpected receipt viewport coverage in {edition}")
        for result in observed["results"]:
            require(all(result[key] is True for key in PASSING_CHECKS) and result["tabsToReceipt"] > 0
                    and result["reasonFocused"] is False and result["revokeFocusedOnCancel"] is False
                    and result["focusOnOpeningForm"] == result["focusOnCancel"] == LOST_FOCUS,
                    f"Receipt focus evidence changed in {edition}")
        require(len(observed["reads"]) == len(VIEWPORTS) and all(
            item == {"method": "GET", "status": 200, "path": row["receipt_route"]} for item in observed["reads"]
        ), f"Expected the same stored receipt at both widths in {edition}")
        require(all(item == {"method": "POST", "path": "/api/v1/workspace-revisions/query"}
                    for item in observed["writes"])
                and row["source_store"] == row["observed_store"]
                and row["observed_store"]["revocations"] == 0,
                f"Receipt replay changed persisted evidence in {edition}")
        require({(shot["width"], shot["height"]) for shot in row["screenshots"]} == VIEWPORTS
                and len(row["screenshots"]) == len(VIEWPORTS), f"Receipt captures are incomplete in {edition}")
        if verify_artifacts:
            lines = verify_file(root, row["browser_log"]).read_text(encoding="utf-8-sig").splitlines()
            require(lines[0] == "### Result" and json.loads(lines[1]) == observed,
                    f"Receipt focus report differs from the browser recording in {edition}")
            verify_file(root, row["browser_script"])
            for shot in row["screenshots"]:
                png = verify_file(root, shot).read_bytes()
                require(png.startswith(b"\x89PNG\r\n\x1a\n")
                        and struct.unpack(">II", png[16:24]) == (shot["width"], shot["height"]),
                        f"Unexpected receipt screenshot dimensions in {edition}")
    if verify_artifacts:
        for wheel in (report["lite_wheel"], *report["tagged_wheels"].values()):
            verify_file(root, wheel)
    return {"paired_viewports": len(VIEWPORTS), "inherited_focus_failures_per_viewport": 2,
            "preserved_file_and_declarations": len(protected), "decision": report["decision"]}
