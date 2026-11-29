"""Verify keyboard use of Task Validation thresholds on the installed wheel."""

from collections import Counter
import gzip
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_standard_followups import require, verify_file


REPORT = Path("inventory/r5-task-threshold-labels-verification.json")
FILES = {
    "frontend/src/components/board/BoardSettingsForm.tsx",
    "frontend/src/components/board/__tests__/BoardSettingsForm.test.tsx",
}
FIELDS = {"Min Confidence": "min_confidence", "Min Completeness": "min_completeness", "Max Drift": "max_drift"}
FAILED = {"failure", "error", "skipped"}


def verify_threshold_source_replay(root, report):
    form = "frontend/src/components/board/BoardSettingsForm.tsx"
    test_files = sorted(path for path in FILES if path != form) + [
        "frontend/src/components/board/__tests__/DefaultBoardConfigPanel.test.tsx",
    ]
    replay = report["source_replay"]
    require(replay["control_form_blob"] == git(
                "rev-parse", f"{report['preceding_checkout']}:{form}").decode().strip()
            and replay["test_files"] == test_files
            and not git("diff", "--name-only", replay["candidate"], "HEAD", "--", form, *test_files)
            and not git("diff", "--name-only", report["source_commit"], replay["candidate"], "--", form, *test_files),
            "Task threshold source replay has stale form or test content")

    cases = {}
    for phase in ("before", "after"):
        raw = verify_file(root, report[f"{phase}_junit"]).read_bytes()
        cases[phase] = ElementTree.fromstring(gzip.decompress(raw)).findall(".//testcase")
    before, after = cases["before"], cases["after"]
    failures = {case.attrib["name"]: error.get("message", "") for case in before
                if (error := case.find("failure")) is not None}
    require(len(before) == 43 and len(failures) == 3
            and all(case.find("skipped") is None and case.find("error") is None for case in before)
            and {case.attrib["classname"] for case in before} == {test_files[0].removeprefix("frontend/")}
            and all(any(f"announces {label}" in name and f'with the role "spinbutton" and name "{label}"' in message
                        for name, message in failures.items()) for label in FIELDS)
            and len(after) == 87 and all(child.tag not in FAILED for case in after for child in case)
            and {case.attrib["name"] for case in before} <= {case.attrib["name"] for case in after}
            and {case.attrib["classname"] for case in after} == {path.removeprefix("frontend/") for path in test_files},
            "The three old name failures or the 87 focused passing cases are missing")


def verify_release_qualification(root, report, *, verify_artifacts):
    release = report["release_qualification"]
    previous = json.loads((root / "inventory/r5-lineage-node-keyboard-verification.json").read_bytes())
    prior_frontend = previous["full_frontend"]
    frontend = release["frontend"]
    smoke = release["installation_smoke"]
    require(release["prior_wheel"] == previous["wheel"] and frontend["files"] == prior_frontend["files"]
            and frontend["passed"] == prior_frontend["passed"] + len(FIELDS),
            "Threshold release frontend selection differs beyond the three added tests")
    require(smoke["tools"] == 19 and smoke["resources"] == 8 and smoke["backup_source_files"] > 0,
            "Threshold release smoke lacks the expected catalog and backup")
    if verify_artifacts:
        before_xml = ElementTree.parse(verify_file(root, prior_frontend["junit"]))
        current_xml = ElementTree.parse(verify_file(root, frontend["junit"]))
        def identity(case):
            return case.attrib["classname"], case.attrib["name"]

        before = Counter(map(identity, before_xml.iter("testcase")))
        tests = list(current_xml.iter("testcase"))
        current = Counter(map(identity, tests))
        new = current - before
        require(not (before - current) and sum(new.values()) == 3
                and all(any(f"announces {name}" in test for _, test in new) for name in FIELDS)
                and len(tests) == frontend["passed"] and len(list(current_xml.iter("testsuite"))) == frontend["files"],
                "The full frontend run lost coverage")
        unresolved = {identity(case): case for case in tests if any(child.tag in FAILED for child in case)}
        require(len(unresolved) == frontend["resolved_timeouts"]
                and frontend["initial_passed"] == frontend["passed"] - len(unresolved)
                and all(case.find("failure") is not None and case.find("skipped") is None and case.find("error") is None
                        and "Test timed out in 5000ms" in case.find("failure").get("message", "")
                        for case in unresolved.values()), "The full frontend run had unexplained failures or skips")
        if unresolved:
            isolated = frontend["timeout_recheck"]
            replay = ElementTree.parse(verify_file(root, isolated["junit"]))
            executed = [case for case in replay.iter("testcase") if case.find("skipped") is None]
            require(Counter(map(identity, executed)) == Counter(unresolved.keys())
                    and all(child.tag not in FAILED for case in executed for child in case),
                    "The isolated frontend replay did not pass the exact timed-out cases")
            verify_file(root, isolated["log"])
            require(verify_file(root, isolated["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    "The isolated frontend replay did not finish successfully")
        verify_file(root, frontend["log"])
        for job, status in ((frontend, str(int(bool(unresolved)))), (smoke, "0")):
            require(verify_file(root, job["terminal"]).read_text(encoding="utf-8-sig").strip() == status,
                    "A Threshold release qualification process exited unexpectedly")

        initial = smoke["initial_timeout"]
        timeout = verify_file(root, initial["log"]).read_text(encoding="utf-8-sig")
        require("opener.open(create_board, timeout=30)" in timeout and "TimeoutError: timed out" in timeout
                and verify_file(root, initial["terminal"]).read_text(encoding="utf-8-sig").strip() == "1",
                "The archived initial installation timeout differs from the rerun rationale")
        prior_wheel = verify_file(root, release["prior_wheel"])
        wheel = verify_file(root, report["wheel"])
        with ZipFile(prior_wheel) as prior_zip, ZipFile(wheel) as current_zip:
            def nonfrontend(archive):
                return {name for name in archive.namelist() if not name.startswith("pulse_lite/frontend_dist/")
                        and not name.endswith(".dist-info/RECORD")}

            members = nonfrontend(current_zip)
            require(len(members) == report["identical_nonfrontend_members"] and members == nonfrontend(prior_zip)
                    and all(current_zip.read(name) == prior_zip.read(name) for name in members),
                    "Wheel members outside the generated frontend changed")
        run = json.loads(verify_file(root, smoke["result"]).read_bytes())
        require(run["provenance"]["wheel_sha256"] == report["wheel"]["sha256"]
                and all(run[key] is True for key in (
                    "init", "restart", "cold_board_deletion_verified", "preserved_unmarked_store",
                    "sqlite_backup_verified", "full_backup_verified", "full_backup_restored",
                )), "The installed wheel did not pass lifecycle and recovery")
        runtime = run["runtime"]
        require(len(set(runtime["boards"])) == 2 and runtime["tools"] == smoke["tools"]
                and runtime["resources"] == smoke["resources"]
                and all(runtime[key] is True for key in (
                    "authenticated_project_read", "board_graph_ready",
                    "created_project_graph_ready", "local_operator_topic_persisted",
                )), "The installed wheel did not retain both graphs, the saved Topic and authenticated reads")
        manifest = json.loads(verify_file(root, smoke["manifest"]).read_bytes())
        require(manifest["format"] == "pulse-lite-home-backup/1"
                and len(manifest["sha256"]) == run["backup_source_files"] == smoke["backup_source_files"]
                and manifest["sha256"]["uploads/local-smoke-fixture.bin"] == smoke["restored_upload"]["sha256"],
                "The restored upload does not match the full-backup manifest")
        verify_file(root, smoke["restored_upload"])
        verify_file(root, smoke["runner"])
        require(len(smoke["server_logs"]) == 3, "Missing an installed startup log")
        for log in smoke["server_logs"]:
            verify_file(root, log)
    return {"full_frontend_passed": frontend["passed"], "full_frontend_files": frontend["files"],
            "frontend_timeouts_rechecked": frontend["resolved_timeouts"],
            "backup_source_files": smoke["backup_source_files"], "tools": smoke["tools"], "resources": smoke["resources"]}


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
    verify_threshold_source_replay(root, report)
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
    return {"named_thresholds": len(FIELDS), "installed_forms": 2, "focused_tests": 87,
            "identical_nonfrontend_members": report["identical_nonfrontend_members"],
            "release": verify_release_qualification(root, report, verify_artifacts=verify_artifacts)}
