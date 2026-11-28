"""Bind the current installed release to the previous full preservation audit."""

from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_frontend_test_qualification import (
    passing_cases, reconcile_case_timeouts, records, verify_terminal_log,
)
from verify_lite_standard_followups import require, verify_file


REPORT = "inventory/r5-current-release-delta-audit.json"
PREVIOUS = "inventory/r5-current-wheel-preservation.json"
LATEST = "inventory/r5-excalidraw-import-keyboard.json"
DIST = "pulse_lite/frontend_dist/"
DIST_INFO = "okto_pulse_lite-0.4.3.dist-info/"
SOURCE_AUTHORITIES = {
    "frontend/src/components/architecture/ArchitectureTab.tsx": "A1-10/K13/A62",
    "frontend/src/components/architecture/ExcalidrawImportDialog.tsx": "K13/A62",
    "frontend/src/components/architecture/__tests__/ArchitectureTab.test.tsx": "K13/A62",
    "frontend/src/components/architecture/__tests__/ExcalidrawImportDialog.test.tsx": "K13/A62",
    "frontend/src/components/stories/StoryModal.tsx": "K01/A62",
    "frontend/src/components/stories/__tests__/StoriesPanel.test.tsx": "K01/A62",
}
SOURCE_SCOPE = (
    "src", "frontend", "tests", "contracts", "pyproject.toml", "uv.lock", ":!src/pulse_lite/frontend_dist",
)
SMOKE_CHECKS = (
    "init", "restart", "preserved_unmarked_store", "sqlite_backup_verified",
    "full_backup_verified", "full_backup_restored",
)
SMOKE_RUNTIME = ("authenticated_project_read", "board_graph_ready", "created_project_graph_ready")


def read(path):
    return json.loads(path.read_bytes())


def source_delta(previous, current, matrix):
    observed = set(git("diff", "--name-only", previous, current, "--", *SOURCE_SCOPE).decode().splitlines())
    require(observed == SOURCE_AUTHORITIES.keys(), "Current product delta must match the six reviewed frontend files")
    report = {}
    for path, authority in SOURCE_AUTHORITIES.items():
        row = matrix[f"files:community:{path}"]
        require(row["disposition"] == "MODIFY" and row["authority"] == authority,
                f"Unreviewed source scope in the current product delta: {path}")
        report[path] = {"previous_blob": git("rev-parse", f"{previous}:{path}").decode().strip(),
                        "current_blob": git("rev-parse", f"{current}:{path}").decode().strip(),
                        "authority": authority}
    return report


def compare_wheels(before_path, after_path):
    metadata = {"METADATA": "Metadata-Version: ", "WHEEL": "Generator: hatchling "}
    generated = {DIST_INFO + name for name in (*metadata, "RECORD")}
    with ZipFile(before_path) as before, ZipFile(after_path) as after:
        old, new = set(before.namelist()), set(after.namelist())
        old_frontend = {name for name in old if name.startswith(DIST)}
        frontend = {name for name in new if name.startswith(DIST)}
        ordinary = old - old_frontend - generated
        require(ordinary == new - frontend - generated and len(ordinary) == 1407
                and all(before.read(name) == after.read(name) for name in ordinary),
                "The current release changed a non-frontend payload member")
        differences = {}
        for name, prefix in metadata.items():
            original = before.read(DIST_INFO + name).decode().splitlines()
            updated = after.read(DIST_INFO + name).decode().splitlines()
            require(len(original) == len(updated), f"Unexpected generated wheel metadata change in {name}")
            delta = [(left, right) for left, right in zip(original, updated) if left != right]
            require(len(delta) == 1 and all(side.startswith(prefix) for side in delta[0]),
                    f"Generated wheel metadata changed beyond its tool or format version in {name}")
            differences[name] = list(delta[0])
        require(len(frontend) == len(old_frontend) == 80, "Wheel frontend pack size changed")
        return {"identical_non_frontend_payload_members": len(ordinary),
                "packaged_frontend_files": len(frontend), "generated_metadata_headers": differences}


def verify_served_assets(wheel, served, count):
    manifest = json.loads(wheel.read(DIST + "pulse-frontend-contract.json"))
    packaged = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    require(served.keys() == packaged.keys() and len(served) == count, "The served frontend catalog differs")
    for name, proof in served.items():
        data = wheel.read(DIST + name)
        require(proof["manifest_sha256"] == packaged[name] == sha256(data).hexdigest(),
                f"Frontend manifest bytes differ for {name}")
        if name == "index.html":
            data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                b"</head>", b'  <script src="/config.js"></script>\n</head>',
            )
        require(proof["served_sha256"] == sha256(data).hexdigest(), f"Served frontend bytes differ for {name}")


def verify_current_release_delta(root, matrix, *, verify_artifacts):
    report = read(root / REPORT)
    previous = read(root / PREVIOUS)
    latest = read(root / LATEST)
    old = previous["wheel_source_commit"]
    current = latest["source_commit"]
    package_proof = {"path": previous["wheel"]["path"], "sha256": previous["wheel"]["wheel_sha256"]}
    require(report["previous_wheel"] == package_proof and report["current_wheel"] == latest["wheel"]
            and report["previous_product_commit"] == old and report["current_product_commit"] == current,
            "Current release continuity proof used the wrong audited wheel")
    require(report["source_delta"] == source_delta(old, current, matrix)
            and not git("diff", "--name-only", current, report["input_commit"], "--",
                        "src", "frontend", "tests", "contracts", "pyproject.toml", "uv.lock").strip(),
            "Installed wheel source does not match the reviewed product checkout")

    rest = report["rest"]
    mcp = report["mcp"]
    frontend = report["frontend"]
    require(rest["canonical_openapi_sha256"] == previous["rest"]["served_openapi_canonical_sha256"]
            and rest["openapi_operations"] == previous["rest"]["resolved_wire_comparison"]["candidate"]
            and rest["framework_http"] == previous["rest"]["framework_http"]
            and mcp == {"tool_count": 19, "guide_count": 8, "both_guide_paths_match": True,
                       "unassigned_board_refused": True},
            "The current wheel's REST or authenticated MCP behavior differs from the full release audit")
    require(frontend["files"] == previous["frontend"]["unit_tests"]["current_files"]
            and frontend["previous_passed_cases"] == previous["frontend"]["unit_tests"]["current_passes"]
            and frontend["passed_cases"] == frontend["previous_passed_cases"] + 2
            and not frontend["previous_cases_missing"]
            and {case["file"] for case in frontend["new_cases"]} == {
                "frontend/src/components/architecture/__tests__/ArchitectureTab.test.tsx",
                "frontend/src/components/architecture/__tests__/ExcalidrawImportDialog.test.tsx",
            }, "The current full frontend run must preserve all previously audited cases")
    timeout = frontend["timeouts"]
    require(timeout["direct_passes"] == frontend["passed_cases"] - 1
            and timeout["timeouts"] == [{
                "file": "frontend/src/components/architecture/__tests__/ArchitectureTab.test.tsx",
                "title": "ArchitectureTab > moves focus to Refresh when a confirmed import closes",
                "occurrences": 1,
            }], "Unexpected outcome in the concurrent frontend run")
    require(report["backend_payload"]["identical_non_frontend_payload_members"] == 1407
            and report["backend_payload"]["packaged_frontend_files"] == 80
            and report["served_assets"] == 79
            and report["diagram_modules"] == latest["package"]["diagram_modules"] == 27
            and set(report["storage_smoke"]) == set(SMOKE_CHECKS)
            and all(report["storage_smoke"].values()),
            "Incomplete current package or smoke evidence")
    if verify_artifacts:
        before, after = (verify_file(root, report[key]) for key in ("previous_wheel", "current_wheel"))
        require(report["backend_payload"] == compare_wheels(before, after), "Current wheel byte comparison differs")
        isolated = frontend["isolated_replay"]
        isolated_junit = verify_file(root, isolated["junit"])
        current_files, current_cases, reconciled = reconcile_case_timeouts(
            verify_file(root, frontend["junit"]), isolated_junit,
        )
        verify_terminal_log(verify_file(root, isolated["log"]), 1, reconciled["isolated_passes"])
        log = verify_file(root, frontend["log"]).read_text(encoding="utf-8-sig")
        require(reconciled == timeout and all(
            re.findall(rf"^[ \t]*{label}[ \t]+(.+)$", log, flags=re.MULTILINE)
            == [f"1 failed | {total - 1} passed ({total})"]
            for label, total in (("Test Files", len(current_files)), ("Tests", current_cases.total()))
        ), "The concurrent frontend timeout did not reconcile with the isolated replay")
        old_files, old_cases = passing_cases(verify_file(root, previous["frontend"]["unit_tests"]["current_evidence"]))
        require(current_files == old_files and len(current_files) == frontend["files"]
                and current_cases.total() == frontend["passed_cases"]
                and records(old_cases - current_cases) == frontend["previous_cases_missing"]
                and records(current_cases - old_cases) == frontend["new_cases"],
                "The full current frontend run has a missing or unreviewed case")

        live = read(verify_file(root, report["artifacts"]["live"]))
        older_live = read(verify_file(root, previous["mcp"]["authenticated_transport"]))
        require(live["wheel_sha256"] == latest["wheel"]["sha256"] and live["wheel_source_commit"] == current
                and live["original_stores_used"] is False
                and len(live["public_tools"]) == mcp["tool_count"]
                and len(live["published_and_fallback_resources"]) == mcp["guide_count"]
                and all(guide["identical_tool_fallback"] for guide in live["published_and_fallback_resources"].values())
                and all(live[key] == older_live[key] for key in (
                    "openapi_canonical_sha256", "framework_http", "public_tools", "published_and_fallback_resources",
                    "unassigned_board_fallback_refused",
                )), "The live current REST/MCP captures did not reproduce the full audit")
        openapi = read(verify_file(root, report["artifacts"]["served_openapi"]))
        operations = sum(len({"get", "post", "put", "patch", "delete", "head", "options", "trace"} & row.keys())
                         for row in openapi["paths"].values())
        require(sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest() == rest["canonical_openapi_sha256"]
                and operations == rest["openapi_operations"],
                "The current OpenAPI or served frontend artifact is incomplete")
        with ZipFile(after) as wheel:
            package_members = sum(name.startswith(("core/", "pulse_lite/")) and not name.endswith("/")
                                  for name in wheel.namelist())
            installed_members = sum(not name.endswith("/") and name != DIST_INFO + "RECORD"
                                    for name in wheel.namelist())
            verify_served_assets(wheel, live["served_frontend_assets"], report["served_assets"])

        smoke = read(verify_file(root, report["artifacts"]["smoke"]))
        require(smoke["provenance"]["wheel_sha256"] == latest["wheel"]["sha256"]
                and smoke["provenance"]["source_member_count"] == live["verified_package_members"] == package_members
                and smoke["provenance"]["installed_member_count"] == installed_members
                and smoke["backup_source_files"] == report["backup_source_files"] == 1789
                and {key: smoke[key] for key in SMOKE_CHECKS} == report["storage_smoke"]
                and all(smoke["runtime"][key] for key in SMOKE_RUNTIME)
                and smoke["runtime"]["tools"] == 19 and smoke["runtime"]["resources"] == 8,
                "The current wheel did not prove restart and restoration in the isolated smoke")
        pinned = read(verify_file(root, report["artifacts"]["pinned_source"]))
        require(pinned["candidate_commit"] == report["input_commit"] and pinned["pinned_git_files"] == 5338
                and not pinned["keep_files_requiring_review"]
                and not pinned["m01_files_requiring_review_beyond_namespace_rewrite"]
                and not pinned["stale_file_review_ids"],
                "The strict current pinned-source audit is incomplete")
        declaration = read(verify_file(root, report["artifacts"]["ui_declarations"]))
        require(declaration == json.loads(git(
            "show", f'{report["input_commit"]}:inventory/r5-ui-declaration-source-evidence.json',
        )),
                "The current tagged UI declaration audit differs")
        for proof in report["runners"]:
            verify_file(root, proof)
        exit_statuses = {"live": "0", "smoke": "0", "frontend": "1", "frontend-isolated": "0"}
        require(report["terminals"].keys() == exit_statuses.keys(), "Missing release audit exit status")
        for phase, expected in exit_statuses.items():
            path = verify_file(root, report["terminals"][phase])
            require(path.read_text(encoding="utf-8-sig").strip() == expected,
                    f"Unexpected current release command status: {path.name}")
    return {"frontend_passes": frontend["passed_cases"], "frontend_files": frontend["files"],
            "identical_backend_members": report["backend_payload"]["identical_non_frontend_payload_members"],
            "authorized_changed_frontend_files": len(report["source_delta"]),
            "openapi_operations": rest["openapi_operations"], "guides_checked": mcp["guide_count"]}
