"""Verify keyboard use of Task Validation thresholds on the installed wheel."""

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack
from urllib.parse import urlsplit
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


def read_frontend_suites(root, proof):
    archive = gzip.decompress(verify_file(root, proof["junit"]).read_bytes())
    xml = ElementTree.fromstring(archive)
    elements = list(xml.iter("testsuite"))
    suites = {suite.attrib["name"]: list(suite.findall("testcase")) for suite in elements}
    require(len(suites) == len(elements), "The frontend report repeats a test file")
    terminal = verify_file(root, proof["terminal"]).read_text(encoding="utf-8-sig").strip()
    return suites, terminal


def verify_full_frontend_replay(root, replay, commits, expected_counts, file_count):
    require(set(replay["runs"]) == set(commits), "Historical frontend replay requires both revisions")
    require(replay["working_directories"] == {"full": ".", "cwd_recheck": "frontend"},
            "Historical frontend replay lacks the corrected working directory")
    verify_file(root, replay["loader"])
    selection = {}

    def identity(case):
        return case.attrib["classname"], case.attrib["name"]

    for role, commit in commits.items():
        run = replay["runs"][role]
        reference = replay["reference_checkout"]
        paths = git("diff", "--name-only", commit, reference, "--", "frontend").decode().splitlines()
        require(run["commit"] == commit and run["overrides"] == {
            path: git("rev-parse", f"{commit}:{path}").decode().strip() for path in paths
        } and all(path.endswith(".tsx") for path in paths),
                f"Historical {role} replay has stale source overrides")
        full, terminal = read_frontend_suites(root, run["full"])
        recheck, recheck_terminal = read_frontend_suites(root, run["cwd_recheck"])
        failed = {name for name, cases in full.items() if any(
            child.tag in FAILED for case in cases for child in case
        )}
        require(terminal == "1" and recheck_terminal == "0" and failed == recheck.keys(),
                f"Historical {role} recheck must target exactly the failed files")
        for name, cases in recheck.items():
            # Vitest emits a synthetic testcase named after a file if collection fails.
            previous = Counter(identity(case) for case in full[name]
                               if case.attrib["name"] != name or case.find("failure") is None)
            require(not (previous - Counter(map(identity, cases))),
                    f"Historical {role} recheck lost original tests in {name}")
        suites = full | recheck
        cases = [case for suite in suites.values() for case in suite]
        require(len(suites) == file_count and len(cases) == expected_counts[role]
                and all(child.tag not in FAILED for case in cases for child in case),
                f"Historical {role} frontend replay has a missing or failed test")
        selection[role] = Counter(map(identity, cases))
    before, after = selection["lineage"], selection["threshold"]
    new = after - before
    require(not (before - after) and sum(new.values()) == len(FIELDS)
            and all(any(f"announces {label}" in test for _, test in new) for label in FIELDS),
            "The threshold revision must retain every Lineage test and add the three named input cases")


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
        verify_full_frontend_replay(
            root, release["frontend_replay"],
            {"lineage": previous["product_commit"], "threshold": report["source_commit"]},
            {"lineage": prior_frontend["passed"], "threshold": frontend["passed"]},
            frontend["files"],
        )
        replay = release["installation_smoke_replay"]
        require(verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "Threshold release smoke exited unexpectedly")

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
        run = json.loads(verify_file(root, replay["result"]).read_bytes())
        provenance = run["provenance"]
        require(provenance["wheel_sha256"] == report["wheel"]["sha256"]
                and provenance["source_commit"] == report["source_commit"]
                and provenance["installed_package_members"] > 0
                and provenance["original_stores_used"] is False and provenance["node_available_on_smoke_path"] is False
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
        manifest = json.loads(gzip.decompress(verify_file(root, replay["manifest"]).read_bytes()))
        require(manifest["format"] == "pulse-lite-home-backup/1"
                and len(manifest["sha256"]) == run["backup_source_files"] == smoke["backup_source_files"]
                and manifest["sha256"]["uploads/local-smoke-fixture.bin"] == replay["restored_upload"]["sha256"],
                "The restored upload does not match the full-backup manifest")
        verify_file(root, replay["restored_upload"])
        runner = "scripts/replay_lite_task_threshold_smoke.py"
        source = (root / runner).read_text(encoding="utf-8")
        require(replay["runner"] == {"path": runner, "sha256_lf": sha256(source.encode()).hexdigest()},
                "The installed threshold smoke runner differs from its replay")
        require(len(replay["server_logs"]) == 3, "Missing an installed startup log")
        for log in replay["server_logs"]:
            listeners = verify_file(root, log).read_text(encoding="utf-8")
            require(listeners.count("Uvicorn running on http://127.0.0.1:") == 2
                    and listeners.count("Application shutdown complete.") == 2,
                    "Each threshold smoke phase needs both local listener lifecycle records")
    return {"full_frontend_passed": frontend["passed"], "full_frontend_files": frontend["files"],
            "frontend_timeouts_rechecked": frontend["resolved_timeouts"],
            "backup_source_files": smoke["backup_source_files"], "tools": smoke["tools"], "resources": smoke["resources"]}


def verify_threshold_browser_replay(root, report):
    verify_file(root, report["wheel"])
    ready = json.loads(verify_file(root, report["installed"]).read_bytes())
    stored = json.loads(verify_file(root, report["readback"]).read_bytes())
    require(ready["wheel"]["wheel_sha256"] == report["wheel"]["sha256"]
            and ready["identical_backend_members"] == report["identical_nonfrontend_members"]
            and ready["installed_package_members"] > 0 and ready["served_assets"] == 79
            and ready["source_commit"] == report["source_commit"]
            and urlsplit(ready["url"]).hostname == "127.0.0.1"
            and ready["original_stores_used"] is False and stored["original_stores_used"] is False,
            "Installed Task threshold replay used unexpected source or storage")
    runners = report["runners"]
    expected_paths = {"fixture": "scripts/replay_lite_task_thresholds.py",
                      "browser": "scripts/replay_lite_task_thresholds.js"}
    require(set(runners) == set(expected_paths), "Task threshold replay needs both runners")
    for role, path in expected_paths.items():
        source = (root / path).read_text(encoding="utf-8")
        require(runners[role] == {"path": path, "sha256_lf": sha256(source.encode()).hexdigest()},
                f"Task threshold {role} runner differs from its replay")
    browser = verify_file(root, report["browser"]).read_text(encoding="utf-8-sig")
    heading, result, code = browser.split("\n", 2)
    runner = (root / expected_paths["browser"]).read_text(encoding="utf-8").rstrip()
    require(heading == "### Result" and code.startswith(f"### Ran Playwright code\n```js\nawait ({runner}\n)(page);\n```\n"),
            "Task threshold log does not contain the installed browser script and its result")
    observed = json.loads(result)

    def from_labels(values):
        return {"require_task_validation": True, **{key: values[name] for name, key in FIELDS.items()}}

    for surface, label, saved in (
        ("board", "Min Confidence", stored["board"]),
        ("template", "Max Drift", stored["active_template"]["settings"]),
    ):
        before, after = observed[surface + "Before"], observed[surface + "Settings"]
        require(before.keys() == FIELDS.keys() and observed[surface + "Save"] == 200
                and ready["before"][surface] == from_labels(before)
                and after == before | {label: before[label] + 1} and saved == from_labels(after)
                and observed["mobile" + surface.title()] == after,
                f"Task threshold keyboard action, mobile display or readback differs for {surface}")
    prior, active = stored["prior_template"], stored["active_template"]
    require(observed["writes"] == ["board", "template"] and stored["unrelated_board_settings_preserved"]
            and prior["id"] == ready["initial_template"] != active["id"]
            and active["version"] == prior["version"] + 1
            and prior["settings"] == ready["before"]["template"],
            "Task threshold replay changed unrelated Board or prior template data")
    for name, (width, height) in {
        "task-validation-board": (1440, 900), "task-validation-global": (1440, 900),
        "task-validation-board-mobile": (390, 844), "task-validation-global-mobile": (390, 844),
    }.items():
        proof = report["screenshots"][name]
        header = verify_file(root, proof).read_bytes()[:24]
        require(header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" and unpack(">II", header[16:]) == (width, height),
                f"Unexpected Task threshold capture dimensions: {name}")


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
        verify_threshold_browser_replay(root, report)
    return {"named_thresholds": len(FIELDS), "installed_forms": 2, "focused_tests": 87,
            "identical_nonfrontend_members": report["identical_nonfrontend_members"],
            "release": verify_release_qualification(root, report, verify_artifacts=verify_artifacts)}
