"""Verify keyboard use of Task Validation thresholds on the installed wheel."""

import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


REPORT = Path("inventory/r5-task-threshold-labels-verification.json")
FILES = {
    "frontend/src/components/board/BoardSettingsForm.tsx",
    "frontend/src/components/board/__tests__/BoardSettingsForm.test.tsx",
}
FIELDS = {"Min Confidence": "min_confidence", "Min Completeness": "min_completeness", "Max Drift": "max_drift"}
FAILED = {"failure", "error", "skipped"}


def verify_task_threshold_labels(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    commit, previous = report["source_commit"], report["preceding_checkout"]
    require(set(report["source_blobs"]) == FILES
            and set(git("diff", "--name-only", previous, commit, "--", "frontend/src").decode().splitlines()) == FILES,
            "Task threshold labels changed outside the shared form and focused tests")
    for path, blob in report["source_blobs"].items():
        identity = f"files:community:{path}"
        row = matrix[identity]
        require(row["disposition"] == "MODIFY" and {"K01", "A62"} <= set(row["authority"].split("/"))
                and git("rev-parse", f"{commit}:{path}").decode().strip() == blob
                and REPORT.as_posix() in entries[identity]["evidence"],
                f"Missing Task threshold source scope for {path}")
    require(report["frontend_tree"] == git("rev-parse", f"{commit}:src/pulse_lite/frontend_dist").decode().strip()
            and report["identical_nonfrontend_members"] == 1409 and report["original_stores_used"] is False,
            "Task threshold wheel provenance or disposable store did not match")
    if verify_artifacts:
        for proof in (report["wheel"], *report["runner_artifacts"], *report["screenshots"]):
            verify_file(root, proof)
        ready = json.loads(verify_file(root, report["installed"]).read_bytes())
        require(ready["wheel"]["wheel_sha256"] == report["wheel"]["sha256"]
                and ready["identical_backend_members"] == report["identical_nonfrontend_members"],
                "Task threshold wheel readback differs")
        browser = json.loads(verify_file(root, report["browser"]).read_bytes())
        require(not browser.get("isError"), "Installed Task threshold keyboard interactions failed")
        observed = json.loads(browser["result"])
        stored = json.loads(verify_file(root, report["readback"]).read_bytes())
        for surface, label, saved in (
            ("board", "Min Confidence", stored["board"]),
            ("template", "Max Drift", stored["active_template"]["settings"]),
        ):
            before, after = observed[surface + "Before"], observed[surface + "Settings"]
            require(before.keys() == FIELDS.keys() and observed[surface + "Save"] == 200
                    and after == before | {label: before[label] + 1}
                    and saved == {"require_task_validation": True, **{key: after[name] for name, key in FIELDS.items()}},
                    f"Task threshold keyboard action or readback differs for {surface}")
        require(stored["active_template"]["id"] != ready["initial_template"] and stored["original_stores_used"] is False,
                "Task threshold template was not versioned in the disposable store")
        before = ElementTree.parse(verify_file(root, report["before_junit"])).findall(".//testcase")
        after = ElementTree.parse(verify_file(root, report["after_junit"])).findall(".//testcase")
        failures = [case.attrib["name"] for case in before if case.find("failure") is not None]
        require(len(failures) == 3 and all(any(f"announces {name}" in case for case in failures) for name in FIELDS)
                and len(after) == 87 and all(child.tag not in FAILED for case in after for child in case)
                and set(failures) <= {case.attrib["name"] for case in after},
                "Task threshold labels were not reproduced and verified in the focused tests")
    return {"named_thresholds": len(FIELDS), "installed_forms": 2, "focused_tests": 87,
            "identical_nonfrontend_members": report["identical_nonfrontend_members"]}
