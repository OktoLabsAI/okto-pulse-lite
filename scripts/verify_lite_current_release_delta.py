"""Bind the installed release candidates to their preservation audits."""

from collections import Counter
from gzip import open as open_gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from compare_lite_rest_contracts import canonical, compare
from lite_baseline_inventory import BASELINES, git
from lite_baseline_rest_handlers import frontend_consumers_by_operation
from verify_lite_agent_guidance import CHANGED as GUIDANCE_AUTHORITIES, CLIPBOARD_REPORT, compare_backend
from verify_lite_frontend_test_qualification import (
    passing_cases, passing_report, reconcile_case_timeouts, records,
    verify_frontend_collection_replay, verify_terminal_log,
)
from verify_lite_standard_followups import require, verify_file
from verify_lite_lineage_keyboard import (
    FILES as LINEAGE_FILES, NODE_REPORT, REPORT as LINEAGE_REPORT, verify_lineage_full_frontend,
)
from verify_lite_standard_qualification import observe_junit
from verify_lite_target_receipt_rest import MODULES as RECEIPT_MODULES, TEST as RECEIPT_TEST


REPORT = "inventory/r5-current-release-delta-audit.json"
PREVIOUS = "inventory/r5-current-wheel-preservation.json"
LATEST = "inventory/r5-excalidraw-import-keyboard.json"
QUALIFICATION = "inventory/r5-installed-release-qualification.json"
LINEAGE_RELEASE = "inventory/r5-lineage-wheel-release-qualification.json"
RESTORED_GRAPH = "inventory/r5-restored-graph-activation-replay.json"
LINEAGE_RUNTIME = "inventory/r5-lineage-board-runtime-replay.json"
FRONTEND_REST_CONSUMERS = "inventory/r5-frontend-rest-consumer-bindings.json"
INSTALLED_PRESERVATION = "inventory/r5-current-installed-preservation-audit.json"
SQLITE_MIGRATION_CHAIN = "inventory/r5-installed-storage-migration-chain.json"
PROGRESS_PAGINATION = "inventory/r5-scope-progress-pagination-keyboard.json"
PROGRESS_PANEL = "frontend/src/components/code-traceability/ScopeProgressPanel.tsx"
PROGRESS_TEST = "frontend/src/components/code-traceability/__tests__/ScopeProgressPanel.test.tsx"
LINEAGE_RUNTIME_ROUTES = (
    "api_routes:community:POST:/api/v1/boards/{board_id}/runtime/activate",
    "api_routes:community:GET:/api/v1/kg/boards/{board_id}/graph",
)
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


def verify_release_checkout(root, release):
    changed = set(git("diff", "--name-only", release, "HEAD", "--", *SOURCE_SCOPE).decode().splitlines())
    if not changed:
        return
    review = read(root / "inventory/r5-native-delivery-test-file-deltas.json")
    observations = {entry["source_path"]: entry for entry in review["test_failure_observations"]}
    require(changed == observations.keys(), "Unreviewed source changes after the installed audit")
    for path, entry in observations.items():
        receipt = review["files"][path]
        require(path.startswith("tests/") and entry["resolved_by"] in receipt["replays"]
                and git("rev-parse", f"{release}:{path}").decode().strip() == entry["source_blob"]
                and git("rev-parse", f"HEAD:{path}").decode().strip() == receipt["candidate_blob"],
                f"The verified test-only follow-up differs from the installed audit: {path}")
        replay, = (run for run in review["replays"] if run["junit"]["path"] == entry["resolved_by"])
        verify_file(root, replay["junit"])


def verify_progress_pagination(root, previous, matrix, *, verify_artifacts):
    report = read(root / PROGRESS_PAGINATION)
    latest = report["source_commit"]
    base = previous["source_commit"]
    authorities = {PROGRESS_PANEL: "M05/M07/M09/A1-05/A16/A62", PROGRESS_TEST: "M09/A16/A62"}
    changes = git("diff", "--name-only", base, latest, "--", *SOURCE_SCOPE).decode().splitlines()
    verify_release_checkout(root, latest)
    require(set(changes) == authorities.keys()
            and report["frontend_tree"] == git("rev-parse", f"{latest}:src/pulse_lite/frontend_dist").decode().strip()
            and report["frontend_tree"] == git("rev-parse", "HEAD:src/pulse_lite/frontend_dist").decode().strip()
            and report["previous_wheel"] == previous["wheel"]
            and report["original_stores_used"] is False, "Unreviewed product changes after the installed audit")
    require(report["source_blobs"] == {
        path: git("rev-parse", f"{latest}:{path}").decode().strip() for path in authorities
    }, "Pagination evidence has stale frontend sources")
    for path, authority in authorities.items():
        row = matrix[f"files:lite:{path}"]
        require(row["disposition"] == "MODIFY" and row["authority"] == authority, f"Unreviewed pagination source: {path}")
    if verify_artifacts:
        old_wheel = verify_file(root, previous["wheel"])
        current_wheel = verify_file(root, report["wheel"])
        with ZipFile(old_wheel) as old, ZipFile(current_wheel) as new:
            old_names = {name for name in old.namelist() if not name.startswith(DIST)} - {DIST_INFO + "RECORD"}
            new_names = {name for name in new.namelist() if not name.startswith(DIST)} - {DIST_INFO + "RECORD"}
            require(old_names == new_names and len(old_names) == report["identical_non_frontend_members"]
                    and all(old.read(name) == new.read(name) for name in old_names),
                    "The pagination wheel modified a non-frontend member")
            if replay := report.get("replay"):
                served = read(verify_file(root, replay["served_assets"]))
                require(served["wheel"] == report["wheel"] and served["original_stores_used"] is False
                        and all(entry["status"] == 200 for entry in served["served_files"].values()),
                        "The pagination wheel was not served from a disposable store")
                verify_served_assets(new, served["served_files"], 79)
        files, cases = passing_cases(verify_file(root, report["junit"]))
        require(len(files) == report["test_files"] and cases.total() == report["passed"]
                and cases[PROGRESS_TEST, "keeps focus in the panel when navigating between progress pages"] == 1,
                "Missing passing progress pagination regression")
        keyboard = json.loads(read(verify_file(root, report["browser"]))["result"])
        ready = read(verify_file(root, report["installed"]))
        require(keyboard == {"forward": "focused heading, then Refresh progress",
                             "backward": "focused heading, then Refresh progress", "page_sizes": [25, 1, 25]}
                and ready["wheel"] == report["wheel"] and ready["page_sizes"] == [25, 1],
                "The installed pagination keyboard replay did not pass")
        verify_file(root, report["browser_runner"])
        if replay:
            verify_terminal_log(verify_file(root, replay["frontend_log"]), len(files), cases.total())
            for phase in ("frontend", "browser", "served_assets"):
                require(verify_file(root, replay[f"{phase}_exit"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"The pagination {phase} replay did not pass")
            verify_file(root, replay["server_runner"])
    return report


def verify_current_installed_preservation(root, matrix, acceptance, *, verify_artifacts):
    report = read(root / INSTALLED_PRESERVATION)
    current = read(root / "inventory/r5-task-threshold-labels-verification.json")
    lineage = read(root / LINEAGE_RELEASE)
    migration = read(root / SQLITE_MIGRATION_CHAIN)
    release = current["release_qualification"]
    smoke = release["installation_smoke"]
    require(INSTALLED_PRESERVATION in acceptance["evidence"].split("; "),
            "A92 does not reference the installed preservation audit")
    commit, wheel = current["source_commit"], current["wheel"]
    require(report["wheel_source_commit"] == migration["wheel_source_commit"] == commit
            and report["wheel"] == migration["wheel"] == wheel
            and report["baseline_commits"] == {edition: tag[1] for edition, tag in BASELINES.items()}
            and all(record["original_stores_used"] is False for record in (report, current, migration["replay"])),
            "Preservation artifacts do not qualify the same product sources or disposable stores")
    verify_progress_pagination(root, current, matrix, verify_artifacts=verify_artifacts)

    installed = lineage["metrics"]
    storage = migration["replay"]["contracts"]
    metrics = {
        "served_frontend_assets": installed["served_assets"],
        "frontend_test_passes": release["frontend"]["passed"],
        "retained_rest_operations": installed["rest_baseline_openapi"],
        "changed_rest_operations": installed["rest_wire_changes"],
        "added_rest_operations": installed["rest_authorized_additions"],
        "rest_registrations": installed["rest_registered"],
        "pinned_mcp_tool_mappings": installed["mcp_catalog_entries"],
        "public_mcp_tools": smoke["tools"],
        "public_mcp_resources": smoke["resources"],
        "sqlite_tagged_objects": storage["408"]["objects"],
        "sqlite_lite_objects": storage["411"]["objects"],
        "restored_backup_files": smoke["backup_source_files"],
    }
    require(report["metrics"] == metrics, "Installed preservation counts disagree with their qualified records")
    if verify_artifacts:
        paths = {key: verify_file(root, proof) for key, proof in report["artifacts"].items()}
        installed_wheel = verify_file(root, wheel)
        live = read(paths["live"])
        raw_tools = read(paths["live_mcp"])
        with ZipFile(installed_wheel) as archive:
            verify_served_assets(archive, live["served_frontend_assets"], metrics["served_frontend_assets"])
            resource_manifest = json.loads(archive.read("pulse_lite/resources/lite/manifest.json"))["resources"]
        provenance = {"wheel_source_commit": commit, "wheel_sha256": wheel["sha256"]}
        require(all(live[key] == value for key, value in provenance.items()) and live["original_stores_used"] is False,
                "Runtime evidence came from a different wheel or store")
        previous_live = read(verify_file(root, lineage["artifacts"]["live"]))
        require(all(live[key] == previous_live[key] for key in (
            "framework_http", "public_tools", "published_and_fallback_resources", "unassigned_board_fallback_refused",
        )), "Framework routing or published resource behavior changed")

        registered = read(paths["rest_registry"])
        native = read(paths["mcp_registry"])
        for key, measured in (("rest_registry", registered), ("mcp_registry", native)):
            previous = read(verify_file(root, lineage["artifacts"][key]))
            require(measured == {**previous, **provenance}, f"Installed catalog differs from its prior qualification: {key}")
        names = sorted(tool["name"] for tool in raw_tools["tools"])
        require(names == native["public_tools"] == live["public_tools"] and len(names) == metrics["public_mcp_tools"],
                "The HTTP MCP catalog differs from the registered public tools")
        for tool in raw_tools["tools"]:
            for key, direction in (("inputSchema", "input"), ("outputSchema", "output")):
                contract = root / "contracts/migration" / f"{tool['name']}.{direction}.schema.json"
                require(tool[key] == read(contract), f"The advertised {direction} schema differs for {tool['name']}")
        resources = {item["uri"]: item["_meta"]["pulseLite"] for item in raw_tools["resources"]}
        reported_guides = live["published_and_fallback_resources"]
        require(len(resources) == len(raw_tools["resources"]) == len(resource_manifest) == metrics["public_mcp_resources"]
                and resources.keys() == reported_guides.keys() == {item["uri"] for item in resource_manifest},
                "The served MCP resource catalog differs from the wheel")
        for entry in resource_manifest:
            uri = entry["uri"]
            require(reported_guides[uri] == {"version": entry["version"], "sha256": entry["sha256"],
                                           "bytes": entry["content_bytes"], "identical_tool_fallback": True}
                    and all(resources[uri][key] == entry[key] for key in ("sha256", "version")),
                    f"MCP direct and tool-fallback resources differ for {uri}")

        baseline_path = root / "inventory/baseline-openapi.json"
        baseline, candidate = read(baseline_path), read(paths["openapi"])
        wire = read(paths["rest_complete"])
        computed = compare(baseline, candidate, matrix, complete=True)
        require(wire == {**computed,
                         "openapi_sha256": {"baseline": sha256(baseline_path.read_bytes()).hexdigest(),
                                            "candidate": sha256(paths["openapi"].read_bytes()).hexdigest()},
                         "openapi_canonical_sha256": {"baseline": sha256(canonical(baseline)).hexdigest(),
                                                      "candidate": sha256(canonical(candidate)).hexdigest()}},
                "The archived REST diff does not match the live response and matrix")
        previous_wire = read(verify_file(root, lineage["artifacts"]["rest_complete"]))
        require(all(wire[key] == previous_wire[key] for key in computed)
                and computed["counts"]["retained"] == metrics["retained_rest_operations"]
                and live["openapi_canonical_sha256"] == registered["installed_openapi_canonical_sha256"]
                == sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest()
                and not any(computed[key] for key in ("removed_operations", "unclassified_deltas", "changed_security_schemes")),
                "REST registrations, served OpenAPI or approved wire changes differ from the audited contract")
    return metrics


def verify_current_release_frontend(root, frontend, previous, input_commit):
    if replay := frontend.get("replay"):
        inputs = ("frontend", "frontend/package-lock.json", "tests/fixtures/guideline_revision_editor_contract.json")
        require(replay["source_commit"] == input_commit and replay["git_inputs"] == {
            path: git("rev-parse", f"{input_commit}:{path}").decode().strip() for path in inputs
        }, "The current frontend replay has different source files or dependencies")
        junit = verify_file(root, replay["junit"])
        with open_gzip(junit, "rb") as stream:
            files, cases = passing_report(ElementTree.parse(stream).getroot(), junit)
        verify_terminal_log(verify_file(root, replay["log"]), len(files), cases.total())
        require(verify_file(root, replay["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "The complete frontend replay did not pass")
    else:
        isolated = frontend["isolated_replay"]
        files, cases, reconciled = reconcile_case_timeouts(
            verify_file(root, frontend["junit"]), verify_file(root, isolated["junit"]),
        )
        verify_terminal_log(verify_file(root, isolated["log"]), 1, reconciled["isolated_passes"])
        log = verify_file(root, frontend["log"]).read_text(encoding="utf-8-sig")
        require(reconciled == frontend["timeouts"] and all(
            re.findall(r"^[ \t]*" + label + r"[ \t]+(.+)$", log, flags=re.MULTILINE)
            == [f"1 failed | {total - 1} passed ({total})"]
            for label, total in (("Test Files", len(files)), ("Tests", cases.total()))
        ), "The concurrent frontend timeout did not reconcile with the isolated replay")
    previous_tests = previous["frontend"]["unit_tests"]
    if collection := previous_tests.get("collection_recheck"):
        old_files, old_cases = verify_frontend_collection_replay(root, collection["lite"], previous["wheel_source_commit"])
    else:
        old_files, old_cases = passing_cases(verify_file(root, previous_tests["current_evidence"]))
    require(files == old_files and len(files) == frontend["files"] and cases.total() == frontend["passed_cases"]
            and records(old_cases - cases) == frontend["previous_cases_missing"]
            and records(cases - old_cases) == frontend["new_cases"],
            "The full current frontend run has a missing or unreviewed case")
    return files, cases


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
        verify_current_release_frontend(root, frontend, previous, report["input_commit"])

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
            if commit := proof.get("git_commit"):
                require(commit == report["input_commit"]
                        and sha256(git("show", f"{commit}:{proof['path']}")).hexdigest() == proof["sha256"],
                        f"The historical release runner changed: {proof['path']}")
            else:
                verify_file(root, proof)
        exit_statuses = {"live": "0", "smoke": "0", "frontend": "1", "frontend-isolated": "0"}
        require(report["terminals"].keys() == exit_statuses.keys(), "Missing release audit exit status")
        for phase, expected in exit_statuses.items():
            if frontend.get("replay") and phase in ("frontend", "frontend-isolated"):
                continue
            path = verify_file(root, report["terminals"][phase])
            require(path.read_text(encoding="utf-8-sig").strip() == expected,
                    f"Unexpected current release command status: {path.name}")
    return {"frontend_passes": frontend["passed_cases"], "frontend_files": frontend["files"],
            "identical_backend_members": report["backend_payload"]["identical_non_frontend_payload_members"],
            "authorized_changed_frontend_files": len(report["source_delta"]),
            "openapi_operations": rest["openapi_operations"], "guides_checked": mcp["guide_count"]}


def qualified_source_delta(previous, current, matrix):
    sources = {path: f"files:community:{path}" for path in (*GUIDANCE_AUTHORITIES, RECEIPT_TEST)}
    sources.update({f"src/{module}": "files:community:src/okto_pulse/community/" + module.split("/", 1)[1]
                    for module in RECEIPT_MODULES})
    changed = git("diff", "--name-only", previous, current, "--", *SOURCE_SCOPE).decode().splitlines()
    require(set(changed) == sources.keys(), "The installed release has an unreviewed source change")
    result = {}
    for path in sorted(sources):
        identity = sources[path]
        row = matrix[identity]
        require(row["disposition"] == "MODIFY" and row["authority"] not in ("", "DEFAULT KEEP"),
                f"Missing R5 authority for {path}")
        result[path] = {"matrix_id": identity, "authority": row["authority"],
                        "baseline_blob": git("rev-parse", f"{previous}:{path}").decode().strip(),
                        "qualified_blob": git("rev-parse", f"{current}:{path}").decode().strip()}
    return result


def verify_qualified_restoration(root, report, replay):
    paths = {name: verify_file(root, proof) for name, proof in replay.items()}
    smoke = read(paths["smoke"])
    runtime = smoke["runtime"]
    require(paths["smoke_exit"].read_text(encoding="utf-8-sig").strip() == "0"
            and smoke["provenance"]["wheel_sha256"] == report["wheel"]["sha256"]
            and all(smoke[key] for key in SMOKE_CHECKS)
            and all(runtime[key] for key in SMOKE_RUNTIME)
            and runtime["tools"] == report["metrics"]["mcp_public_tools"]
            and runtime["resources"] == report["metrics"]["mcp_public_guides"],
            "The fresh qualification package did not pass initialization, restart and restore")
    manifest = read(paths["backup_manifest"])
    require(len(manifest["sha256"]) == smoke["backup_source_files"] == 1789
            and manifest["sha256"]["uploads/local-smoke-fixture.bin"] == replay["restored_upload"]["sha256"],
            "The restored upload or full backup manifest differs")
    require(len(set(runtime["boards"])) == 2, "The restored runtime did not have two distinct Boards")
    for phase in ("first", "restart", "restore"):
        log = paths[f"{phase}_server_log"].read_text(encoding="utf-8-sig", errors="replace")
        opened = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" 200', log)
        graphs = re.findall(r'GET /api/v1/kg/boards/([^/]+)/graph HTTP/1\.1" 200', log)
        require(sorted(opened) == sorted(graphs) == runtime["boards"] and "Finished server process" in log,
                f"The {phase} run must open and read both Board graphs before cleanly stopping")


def verify_installed_release_qualification(root, matrix, *, verify_artifacts):
    report = read(root / QUALIFICATION)
    prior = read(root / REPORT)
    clipboard = read(root / CLIPBOARD_REPORT)
    full = read(root / PREVIOUS)
    current, previous = clipboard["product_commit"], prior["current_product_commit"]
    require(report["wheel"] == clipboard["wheel"] and report["source_commit"] == current
            and report["previous_wheel"] == prior["current_wheel"] and report["previous_source"] == previous
            and report["original_stores_used"] is False
            and not git("diff", "--name-only", current, report["input_commit"], "--",
                        "src", "frontend", "tests", "contracts", "pyproject.toml", "uv.lock").strip(),
            "Release qualification must use the audited product and disposable stores")
    require(report["source_delta"] == qualified_source_delta(previous, current, matrix),
            "The release source changes differ from the R5 matrix")
    metrics = report["metrics"]
    require(metrics == {
        "baseline_files": 5338, "checked_ui_declarations": 1005, "served_assets": 79, "diagram_modules": 27,
        "frontend_files": 309, "frontend_passes": 3185, "native_auth_tests": 48,
        "rest_registered": 464, "rest_baseline_openapi": 424, "rest_current_openapi": 463,
        "rest_wire_changes": 34, "rest_authorized_additions": 39, "rest_removed": 0,
        "mcp_catalog_entries": 290, "mcp_public_tools": 19, "mcp_public_guides": 8,
        "sqlite_baseline_objects": 1043, "sqlite_current_objects": 1058, "sqlite_removed_or_changed_objects": 0,
    }, "The installed release witness omitted or miscounted a required check")
    require(report["restored_graph"] == {
        "first_start_activation_http": 503, "next_start_activation_http": [200, 200],
        "backup_manifest_preserved": True, "upload_preserved": True,
    }, "The release report must retain the initial graph activation failure and its successful repeat")
    if verify_artifacts:
        proofs = report["artifacts"]
        restoration = report.get("restoration_replay")
        historical_restore = {
            "smoke_log", "smoke_exit", "backup_manifest", "restored_probe", "restored_probe_exit", "restored_runner",
            "first_server_log", "restart_server_log", "restore_server_log",
        }
        captures = {key: verify_file(root, proof) for key, proof in proofs.items()
                    if not (restoration and key in historical_restore)}
        stages = ("frontend", "live", "storage", "targets", "source", "registry", "rest")
        for stage in stages + (() if restoration else ("restored_probe",)):
            require(captures[f"{stage}_exit"].read_text(encoding="utf-8-sig").strip() == "0",
                    f"Current release check failed: {stage}")
        old, new = (verify_file(root, report[key]) for key in ("previous_wheel", "wheel"))
        with ZipFile(old) as predecessor, ZipFile(new) as wheel:
            backend = {name for name in wheel.namelist() if not name.startswith((DIST, DIST_INFO))}
            old_backend = {name for name in predecessor.namelist() if not name.startswith((DIST, DIST_INFO))}
            require(backend == old_backend
                    and {name for name in backend if wheel.read(name) != predecessor.read(name)} == RECEIPT_MODULES,
                    "The current package changed native code outside the scoped REST receipts")
            live = read(captures["live"])
            verify_served_assets(wheel, live["served_frontend_assets"], metrics["served_assets"])

        older_live = read(verify_file(root, full["mcp"]["authenticated_transport"]))
        openapi = read(captures["openapi"])
        require(live["wheel_sha256"] == report["wheel"]["sha256"] and live["wheel_source_commit"] == current
                and live["original_stores_used"] is False
                and live["openapi_canonical_sha256"] == sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest()
                and all(live[key] == older_live[key] for key in (
                    "framework_http", "openapi_canonical_sha256", "public_tools", "published_and_fallback_resources",
                    "unassigned_board_fallback_refused",
                )), "Installed REST and authenticated MCP observations differ from the pinned comparison")
        registry, native = (read(captures[name]) for name in ("rest_registry", "mcp_registry"))
        previous_registry = read(verify_file(root, full["mcp"]["installed_crosswalk"]))
        require(registry["installed_route_registrations"] == metrics["rest_registered"]
                and registry["wheel_sha256"] == native["wheel_sha256"] == report["wheel"]["sha256"]
                and registry["wheel_source_commit"] == native["wheel_source_commit"] == current
                and native["baseline_tool_count"] == native["native_tool_count"] == metrics["mcp_catalog_entries"]
                and native["public_tools"] == live["public_tools"]
                and all(native[key] == previous_registry[key] for key in (
                    "native_schema_changes", "destination_counts", "formal_removals",
                    "installed_rest_routes_for_verified_destinations",
                )), "Current installed catalog or REST registration changed beyond its matrix")
        resolved = read(captures["rest_complete"])
        previous_wire = read(verify_file(root, full["rest"]["complete_wire_diff"]))
        require(all(resolved[key] == value for key, value in previous_wire.items()
                    if key != "openapi_sha256")
                and not any(resolved[key] for key in ("removed_operations", "unclassified_deltas", "missing_baseline_rows")),
                "The full resolved OpenAPI diff changed")

        frontend_files, frontend_cases = passing_cases(captures["frontend_junit"])
        old_files, old_cases = verify_current_release_frontend(root, prior["frontend"], full, prior["input_commit"])
        require(frontend_files == old_files and len(frontend_files) == metrics["frontend_files"]
                and frontend_cases.total() == metrics["frontend_passes"] and not old_cases - frontend_cases
                and records(frontend_cases - old_cases) == [{
                    "file": next(path for path in GUIDANCE_AUTHORITIES if path.endswith("CodeTraceabilityPanels.test.tsx")),
                    "title": "Code Traceability passive Community surfaces > provides the exact workflow for manual copying when clipboard access is denied",
                    "occurrences": 1,
                }], "The complete frontend run lost or added an unreviewed test case")
        verify_terminal_log(captures["frontend_log"], len(frontend_files), frontend_cases.total())
        targets = read(captures["targets_observed"])
        receipt = read(root / "inventory/r5-target-receipt-rest-admission.json")
        old_targets = read(verify_file(root, receipt.get("qualified_replay", receipt)["captures"]["test_routes"]))
        verdicts = observe_junit(captures["targets_junit"])
        require(Counter(outcome for results in verdicts.values() for outcome in results)
                == {"passed": metrics["native_auth_tests"]} and targets["exit"] == 0
                and targets["cases"] == old_targets["cases"] and targets["suite"] == old_targets["suite"],
                "The current wheel changed the qualified receipt REST dispatch")

        storage = read(captures["storage"])
        old_storage = read(verify_file(root, full["storage"]["sqlite_copy_comparison"]))
        require(storage["wheel_sha256"] == report["wheel"]["sha256"]
                and storage["wheel_source_commit"] == current
                and all(storage[key] == old_storage[key] for key in (
                    "steps", "baseline_startup_refusal", "baseline_objects_preserved", "installed_objects",
                    "removed_or_changed_baseline_objects",
                ))
                and storage["databases"]["baseline"] == old_storage["databases"]["baseline"]
                and storage["databases"]["installed"]["schema_sha256"] == storage["databases"]["restored"]["schema_sha256"],
                "SQLite copy upgrades differ from the previous audit")
        if restoration:
            verify_qualified_restoration(root, report, restoration)
        else:
            restored = read(captures["restored_probe"])
            failure = captures["smoke_log"].read_text(encoding="utf-8-sig")
            require(captures["smoke_exit"].read_text(encoding="utf-8-sig").strip() == "1"
                    and "assert serve(3, recovered_home) == first" in failure
                    and "HTTP Error 503: Service Unavailable" in failure,
                    "Unexpected failure in the initial restored runtime check")
            activation = restored["activation"]
            require(sorted(activation) == restored["board_ids"] and len(activation) == 2
                    and all(rows == [{"status": 200, "body": {"board_id": board, "state": "ready"}, "retry_after": None}]
                            for board, rows in activation.items())
                    and restored["backup_sha256"] == proofs["backup_manifest"]["sha256"]
                    and restored["backup_manifest_preserved"] and restored["upload_preserved"],
                    "The restored board graphs or backup did not pass the follow-up probe")
            for name, statuses in (("first", [200, 200]), ("restart", [200, 200]), ("restore", [503])):
                log = captures[f"{name}_server_log"].read_text(encoding="utf-8-sig", errors="replace")
                observed = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" (\d+)', log)
                require([int(code) for _, code in observed] == statuses
                        and {board for board, _ in observed} <= activation.keys(),
                        f"Unexpected Board ID or activation results in the {name} runtime")
        source, ui, diagrams = (read(captures[name]) for name in ("source", "ui_declarations", "diagram_modules"))
        require(source["candidate_commit"] == report["input_commit"] and source["pinned_git_files"] == metrics["baseline_files"]
                and not any(source[key] for key in ("stale_file_review_ids", "keep_files_requiring_review",
                                                    "m01_files_requiring_review_beyond_namespace_rewrite"))
                and ui == json.loads(git("show", f'{report["input_commit"]}:inventory/r5-ui-declaration-source-evidence.json'))
                and ui["checked_declarations"] == metrics["checked_ui_declarations"]
                and diagrams["candidate_bundle_git_tree"] == git("rev-parse", f"{current}:src/pulse_lite/frontend_dist").decode().strip()
                and len(diagrams["resources"]) == metrics["diagram_modules"], "Current pinned source or UI audit changed")
    return metrics


def frontend_ui_dependencies(data, repository):
    operations_by_site = {}
    for member in data["methods"]:
        if member["effective_routes"]:
            for site in (*member["calls"], *member["references"]):
                operations_by_site.setdefault(site, set()).update(member["effective_routes"])
    for binding in data["outside_dashboard"]["resolved"]:
        for site in binding["chain"]:
            operations_by_site.setdefault(site, set()).update(binding["operations"])

    claims = data["ui_route_dependencies"]
    owned_sites = set()
    by_declaration = {}
    for identity, binding in claims.items():
        owner = re.fullmatch(rf"ui_components:{repository}:(frontend/src/[^:]+)#(.+):([1-9]\d*)", identity)
        require(owner is not None, f"Unexpected UI inventory identifier: {identity}")
        path, name, declaration_line = owner.groups()
        sites = binding["sites"]
        require(sites and sites == sorted(set(sites)) and not owned_sites.intersection(sites),
                f"Missing or repeated REST sites for {identity}")
        operations = set()
        for site in sites:
            location = re.fullmatch(r"(frontend/src/[^:]+):([1-9]\d*):[1-9]\d*", site)
            require(location is not None and location[1] == path
                    and int(location[2]) >= int(declaration_line) and site in operations_by_site,
                    f"Unknown REST site claimed by {identity}: {site}")
            operations.update(operations_by_site[site])
        require(binding["operations"] == sorted(operations), f"REST route bindings differ for {identity}")
        key = f"{path}#{name}"
        require(key not in by_declaration, f"Ambiguous UI declaration across releases: {key}")
        by_declaration[key] = operations
        owned_sites.update(sites)
    require(owned_sites == operations_by_site.keys(), f"REST consumer sites are missing UI owners in {repository}")
    return by_declaration, len(owned_sites)


def verify_rendered_operation(source, matrix, declaration, method, route, path):
    operation = f"{method}:{route}"
    pattern = "/".join("[^/]+" if segment.startswith("{") else re.escape(segment) for segment in route.split("/"))
    classification = matrix.get(f"api_routes:community:{operation}", {}).get("disposition")
    require(operation in source.get("frontend/src/components/" + declaration, ())
            and classification in {"KEEP", "MODIFY"}
            and re.fullmatch(pattern, path) is not None,
            f"The rendered request has no classified REST binding for {declaration} and {operation}")


def verify_rendered_spec_rest_bindings(root, tagged_ui, lite_ui, release_commit, matrix):
    editor_report = read(root / "inventory/r5-spec-verification-editors.json")
    replay = editor_report["installed_save_and_restart"]
    require(editor_report["baseline"]["community"] == BASELINES["community"][1]
            and replay["lite_source_commit"] == release_commit
            and replay["editions"].keys() == {"baseline", "lite"},
            "Spec editor requests do not cover the compared installed editions")
    saved_actions = (
        ("specs/SpecModal.tsx#SpecModal:SpecModal", "POST", "/api/v1/specs/{spec_id}/structured-entities/{entity_type}"),
        ("specs/ScenarioVerificationMethodEditor.tsx#MethodEditor:", "PATCH",
         "/api/v1/boards/{board_id}/specs/{spec_id}/scenarios/{scenario_id}/verification-method"),
    )
    counts = {}
    for edition, source in (("baseline", tagged_ui), ("lite", lite_ui)):
        run = replay["editions"][edition]
        records = read(verify_file(root, run["browser_records"]))
        require(records.keys() == {"desktop", "mobile"}, f"Missing paired Spec editor viewports for {edition}")
        counts[edition] = 0
        for device, record in records.items():
            for (declaration, method, route), request in zip(saved_actions, record["writes"], strict=True):
                require((request["method"], request["status"]) == (method, 200),
                        f"The {edition} {device} Spec editor did not save successfully")
                verify_rendered_operation(source, matrix, declaration, method, route, request["path"])
                counts[edition] += 1
    return counts


def read_rendered_editor(root, report, edition, route_filters):
    replay = report["editions"][edition]
    proofs = replay["captures"]
    log = verify_file(root, proofs["browser.log"]).read_text(encoding="utf-8-sig")
    script = verify_file(root, proofs["browser.js"]).read_text(encoding="utf-8-sig").rstrip()
    heading, result, execution = log.split("\n", 2)
    prefix = "### Ran Playwright code\n```js\nawait ("
    executed, terminator, _ = execution.removeprefix(prefix).partition(")(page);\n```")
    observations = json.loads(result)
    fixture = read(verify_file(root, proofs["ready.json"]))
    require(heading == "### Result" and observations == replay["observations"]
            and execution.startswith(prefix) and terminator and executed.rstrip() == script
            and all(route_filter in script for route_filter in route_filters)
            and fixture["edition"] == edition and fixture["original_stores_used"] is False
            and verify_file(root, proofs["browser.exit"]).read_text().strip() == "0",
            f"The {edition} rendered editor trace does not prove the expected request filters")
    return observations, fixture


def verify_rendered_architecture_and_card_bindings(root, tagged_ui, lite_ui, release_commit, matrix):
    architecture = read(root / "inventory/r5-architecture-boundaries-browser-verification.json")
    card = read(root / "inventory/r5-card-impact-selection-browser-verification.json")
    require(all(report["source_commit"] == release_commit
                and report["baseline_commit"] == BASELINES["community"][1] for report in (architecture, card)),
            "Rendered Architecture or Card used a different installed edition")
    architecture_filters = ("'/api/v1/architecture/' + s.design_id",
                            "method === 'PATCH' && acceptedPaths.has(url.pathname)")
    card_filters = ("'/api/v1' + item.card_path + '/move'",
                    "knownMoves.has(item.path)&&item.method==='POST'")
    counts = {}
    for edition, source in (("tagged", tagged_ui), ("lite", lite_ui)):
        saves, design = read_rendered_editor(root, architecture, edition, architecture_filters)
        moves, cards = read_rendered_editor(root, card, edition, card_filters)
        devices = {"desktop", "mobile"}
        require(saves["patches"] == len(saves["results"]) == len(devices)
                and {case["device"] for case in saves["results"]} == devices and not saves["unexpectedWrites"]
                and moves["moveRequests"] == 2 * len(moves["observed"]) == 2 * len(devices)
                and {case["device"] for case in moves["observed"]} == devices and not moves["otherWrites"],
                f"The {edition} Architecture or Card writes do not cover both viewports")
        for case in saves["results"]:
            subject = design["subjects"][case["device"]]
            require(case["status"] == 200, f"The {edition} Architecture save did not succeed")
            verify_rendered_operation(source, matrix, "architecture/ArchitectureTab.tsx#ArchitectureTab:ArchitectureTab",
                                      "PATCH", "/api/v1/architecture/{design_id}",
                                      f"/api/v1/architecture/{subject['design_id']}")
        for case in moves["observed"]:
            subject = cards["cases"][case["device"]]
            require((case["refused"], case["saved"]) == (409, 200)
                    and subject["card_path"] == f"/cards/{subject['id']}",
                    f"The {edition} Card retry does not address the original refused request")
            verify_rendered_operation(source, matrix, "kanban/CardModal.tsx#CardModal:CardModal", "POST",
                                      "/api/v1/cards/{card_id}/move", f"/api/v1{subject['card_path']}/move")
        counts[edition] = {"architecture_saves": saves["patches"], "card_move_requests": moves["moveRequests"]}
    return counts


def verify_rendered_receipt_read_bindings(root, tagged_ui, lite_ui, release_commit, matrix):
    report = read(root / "inventory/r5-receipt-revocation-keyboard-verification.json")
    require(report["tagged_community"] == BASELINES["community"][1]
            and git("rev-parse", f"{release_commit}:frontend/src/components/code-traceability/ReceiptDetailModal.tsx"
                    ).decode().strip() == report["modal_git_blob"],
            "The recorded Receipt modal differs from the compared installed edition")
    counts = {}
    for edition, source in (("tagged", tagged_ui), ("lite", lite_ui)):
        replay = report["qualified_replay"]["editions"][edition]
        heading, result, *_ = verify_file(root, replay["browser_log"]).read_text(encoding="utf-8-sig").splitlines()
        fixture = read(verify_file(root, replay["fixture"]))
        requests = json.loads(result)["reads"]
        require(heading == "### Result" and fixture["original_stores_used"] is False
                and len(requests) == 2 and verify_file(root, replay["terminal"]).read_text().strip() == "0",
                f"The {edition} Receipt modal read replay is incomplete")
        for request in requests:
            require(request == {"method": "GET", "path": fixture["receipt_route"], "status": 200},
                    f"The {edition} Receipt modal did not read its original stored receipt")
            verify_rendered_operation(source, matrix, "code-traceability/ReceiptDetailModal.tsx#ReceiptDetailModal:ReceiptDetailModal",
                                      "GET", "/api/v1/boards/{board_id}/code-investigation-receipts/{receipt_id}",
                                      request["path"])
        counts[edition] = len(requests)
    return counts


def verify_frontend_csv_bindings(routes, ui, tagged):
    dependencies = tagged["ui_route_dependencies"]
    consumers = frontend_consumers_by_operation(dependencies)
    require(dependencies.keys() <= ui.keys(), "The REST index points to unknown UI declarations")
    for identity, row in ui.items():
        operations = dependencies.get(identity, {}).get("operations", [])
        require(json.loads(row["confirmed_rest_operations"]) == operations,
                f"UI inventory has incorrect REST bindings for {identity}")
    registered = set()
    for row in routes.values():
        operation = f'{row["method"]}:{row["openapi_path"]}'
        if row["include_in_schema"] == "true":
            registered.add(operation)
        require(json.loads(row["confirmed_frontend_declarations"]) == consumers.get(operation, []),
                f"REST inventory has incorrect frontend consumers for {operation}")
    require(registered == set(tagged["registered_operations"]) and consumers.keys() <= registered,
            "Frontend consumer inventory differs from tagged OpenAPI registrations")
    return {"operations_with_confirmed_frontend_consumers": len(consumers),
            "ui_declarations_with_confirmed_operations": len(dependencies),
            "published_operations_without_confirmed_consumer": len(registered - consumers.keys())}


def verify_frontend_rest_consumers(root, matrix, entries, routes, ui, *, verify_artifacts):
    catalog = read(root / FRONTEND_REST_CONSUMERS)
    release_path = "inventory/r5-current-generated-frontend-review.json"
    release = read(root / release_path)
    capture = release["openapi_capture"]
    wire = read(root / "inventory/r5-current-rest-wire-contracts.json")
    editions = catalog["editions"]
    verify_release_checkout(root, release["source_commit"])
    require(set(editions) == {"tagged", "lite"} and catalog["release_evidence"] == release_path
            and catalog["wheel_sha256"] == release["wheel"]["sha256"]
            and catalog["installed_openapi_sha256"] == capture["document"]["sha256"]
            and catalog["baseline_openapi_git_blob"] == wire["baseline_snapshot_git_blob"]
            and editions["tagged"]["source_commit"] == wire["baseline_commit"]
            and editions["lite"]["source_commit"] == release["source_commit"],
            "Frontend REST consumers use an unexpected source or wire contract")
    baseline_path = root / "inventory/baseline-openapi.json"
    baseline_bytes = baseline_path.read_bytes()
    baseline_blob = sha1(f"blob {len(baseline_bytes)}\0".encode() + baseline_bytes).hexdigest()
    require(catalog["baseline_openapi_git_blob"] == baseline_blob,
            "The frontend consumer baseline OpenAPI changed")
    supported = {"get", "post", "patch", "put", "delete", "head", "options", "trace"}
    schemas = {"tagged": json.loads(baseline_bytes), "lite": read(verify_file(root, capture["document"]))}
    installed = read(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    package = installed["editions"]["lite"]["artifacts"]["installed.json"]
    observed_package = read(verify_file(root, capture["installed"]))
    require(installed["source_commit"] == release["source_commit"]
            and observed_package == read(verify_file(root, package))
            and [item["sha256"] for item in observed_package["packages"]] == [release["wheel"]["sha256"]]
            and read(verify_file(root, capture["receipt"])) == {
                "original_stores_used": False, "method": "GET", "path": "/openapi.json", "status": 200,
                "openapi_sha256": capture["document"]["sha256"],
            }
            and verify_file(root, capture["terminal"]).read_text().strip() == "0",
            "OpenAPI was not served by the qualified installed Lite wheel")
    verify_file(root, capture["runner"])
    if verify_artifacts:
        verify_file(root, release["wheel"])
    for edition, data in editions.items():
        methods = data["methods"]
        by_name = {item["name"]: item for item in methods}
        operations = data["registered_operations"]
        require(len(methods) == len(by_name) == data["dashboard_methods"]
                and operations == sorted(set(operations)) and len(operations) == data["openapi_operations"],
                f"Duplicate frontend method or operation in {edition}")
        registered = set(operations)
        observed = {f"{method.upper()}:{path}" for path, values in schemas[edition]["paths"].items()
                    for method in values if method in supported}
        require(registered == observed, f"The Dashboard API uses a different {edition} OpenAPI registry")
        consumed = {}
        for member in methods:
            pending = [member["name"]]
            reached = set()
            effective = set()
            while pending:
                name = pending.pop()
                if name in reached:
                    continue
                reached.add(name)
                target = by_name[name]
                pending.extend(target["delegates_to"])
                for call in target["transport"]:
                    effective.update(call["routes"])
            require(member["effective_routes"] == sorted(effective) and effective <= registered,
                    f"Unregistered or incomplete Dashboard API bindings for {edition} {member['name']}")
            if member["calls"] or member["references"]:
                for operation in effective:
                    consumed.setdefault(operation, set()).add(member["name"])
        require({operation: set(names) for operation, names in data["routes_with_typed_consumers"].items()} == consumed
                and sum(bool(member["calls"]) for member in methods) == data["methods_with_typed_calls"]
                and sum(bool(member["references"]) for member in methods) == data["methods_with_typed_references"]
                and sum(bool(member["effective_routes"] and (member["calls"] or member["references"])) for member in methods)
                == data["methods_with_matched_routes"],
                f"The Dashboard API caller index is incomplete in {edition}")
        unresolved = [member for member in methods if member["unresolved_transport"]]
        require(unresolved == [by_name["getPreset"]] and data["unresolved_transport_calls"] == 1
                and not (unresolved[0]["calls"] or unresolved[0]["references"] or unresolved[0]["effective_routes"])
                and all("getPreset" not in member["delegates_to"] for member in methods)
                and len(unresolved[0]["unresolved_transport"]) == 1
                and {key: value for key, value in unresolved[0]["unresolved_transport"][0].items() if key != "line"}
                == {"reason": "unmatched_openapi", "method": "GET", "paths": ["/presets/{}"]},
                f"An unmatched transport gained or lost a Dashboard API consumer in {edition}")
        auxiliary = data["outside_dashboard"]
        resolved = auxiliary["resolved"]
        chains = {tuple(binding["chain"]) for binding in resolved}
        traced = {operation for binding in resolved for operation in binding["operations"]}
        require(not auxiliary["unresolved"] and not auxiliary["outside_api"]
                and len(resolved) == len(chains) == 66 and len({chain[0] for chain in chains}) == auxiliary["direct_transport_sites"] == 35
                and auxiliary["routes"] == sorted(traced) and len(traced) == 65 and traced <= registered,
                f"Unmatched or incomplete auxiliary REST transport evidence in {edition}")
        require(all(binding["transport"] in {"api", "browser"} and binding["operations"] and
                    all(re.fullmatch(r"frontend/src/[^:]+:[1-9]\d*:[1-9]\d*", site) for site in binding["chain"])
                    for binding in resolved), f"Missing production auxiliary call locations in {edition}")
        files = sorted({site.rsplit(":", 2)[0] for chain in chains for site in chain})
        blobs = {}
        for row in git("ls-tree", "-z", data["source_commit"], "--", *files).decode().split("\0"):
            if row:
                metadata, path = row.split("\t", 1)
                blobs[path] = metadata.split()[2]
        require(len(files) == 15 and blobs == auxiliary["module_blobs"],
                f"Auxiliary transport calls do not belong to the recorded frontend files in {edition}")

    tagged = set(editions["tagged"]["routes_with_typed_consumers"])
    lite = set(editions["lite"]["routes_with_typed_consumers"])
    added, retired_consumers = lite - tagged, tagged - lite
    agents = "frontend/src/components/layout/AgentsModal.tsx"
    removed_editor_methods = {"PATCH:/api/v1/agents/{agent_id}": "updateAgent",
                              "PATCH:/api/v1/agents/{agent_id}/boards/{board_id}": "updateAgentBoardOverrides"}
    require(retired_consumers == set(removed_editor_methods)
            and retired_consumers <= set(editions["lite"]["registered_operations"])
            and "R04" in matrix[f"files:community:{agents}"]["authority"].split("/")
            and all(matrix[f"api_routes:community:{route}"]["disposition"] == "KEEP" for route in retired_consumers),
            "An unapproved Dashboard API consumer or retained Agent route disappeared")
    for operation, name in removed_editor_methods.items():
        consumer, = [member for member in editions["tagged"]["methods"] if member["name"] == name]
        require(editions["tagged"]["routes_with_typed_consumers"][operation] == [name]
                and len(consumer["calls"]) == (2 if name == "updateAgent" else 4) and not consumer["references"]
                and all(site.startswith(agents + ":") for site in consumer["calls"]),
                f"The retired Agent editor calls are not confined to {agents}")
    tagged_aux, lite_aux = (editions[edition]["outside_dashboard"] for edition in ("tagged", "lite"))
    auxiliary_routes = set(tagged_aux["routes"])
    require({key: value for key, value in tagged_aux.items() if key != "module_blobs"}
            == {key: value for key, value in lite_aux.items() if key != "module_blobs"},
            "Additional frontend REST transports changed between tagged and Lite sources")
    changed = {path for path, blob in tagged_aux["module_blobs"].items() if lite_aux["module_blobs"].get(path) != blob}
    policy_client = "frontend/src/services/policy-governance-api.ts"
    require(changed == {policy_client} and matrix[f"files:community:{policy_client}"]["disposition"] == "MODIFY"
            and matrix[f"files:community:{policy_client}"]["authority"] == "A1-13",
            "An auxiliary transport module changed outside the Guidelines import authority")

    tagged_ui, tagged_sites = frontend_ui_dependencies(editions["tagged"], "community")
    lite_ui, lite_sites = frontend_ui_dependencies(editions["lite"], "lite")
    csv_bindings = verify_frontend_csv_bindings(routes, ui, editions["tagged"])
    rendered_saves = verify_rendered_spec_rest_bindings(root, tagged_ui, lite_ui, release["source_commit"], matrix)
    architecture_and_card = verify_rendered_architecture_and_card_bindings(
        root, tagged_ui, lite_ui, release["source_commit"], matrix,
    )
    receipt_reads = verify_rendered_receipt_read_bindings(root, tagged_ui, lite_ui, release["source_commit"], matrix)
    ui_delta = {}
    for key in tagged_ui.keys() | lite_ui.keys():
        previous, current = tagged_ui.get(key, set()), lite_ui.get(key, set())
        if previous != current:
            ui_delta[key] = (previous - current, current - previous)
    card_modal = "frontend/src/components/kanban/CardModal.tsx#CardModal:CardModal"
    agent_modal = f"{agents}#AgentsModal:AgentsModal"
    progress_panel = "frontend/src/components/code-traceability/ScopeProgressPanel.tsx"
    require(ui_delta == {
        card_modal: (set(), {"POST:/api/v1/boards/{board_id}/amendment-revisions/{amendment_id}/coverage-confirmation"}),
        agent_modal: (set(removed_editor_methods) | {"GET:/api/v1/presets"}, set()),
        f"{progress_panel}#ScopeProgressPanel:ScopeProgressPanel": (set(), {
            "GET:/api/v1/boards/{board_id}/scope-progress",
            "GET:/api/v1/boards/{board_id}/specs/{spec_id}/scope-progress",
        }),
    }, "Unexpected typed REST operation change for a frontend declaration")
    ui_links = set(editions["tagged"]["ui_route_dependencies"])
    progress_file = f"files:lite:{progress_panel}"
    require(ui_links <= matrix.keys() and matrix[progress_file]["disposition"] == "MODIFY"
            and "A1-05" in matrix[progress_file]["authority"].split("/")
            and all(matrix[identity]["disposition"] == "MODIFY"
                    for identity in ui_links if identity.rsplit(":", 1)[0] in {
                        f"ui_components:community:{card_modal}", f"ui_components:community:{agent_modal}",
                    }), "The changed UI declarations are missing their approved scope")
    expected_links = {f"api_routes:community:{operation}" for operation in tagged | auxiliary_routes} | {
        f"api_routes:lite:{operation}" for operation in added} | ui_links | {progress_file}
    require({identity for identity, entry in entries.items() if FRONTEND_REST_CONSUMERS in entry["evidence"]} == expected_links
            and expected_links <= matrix.keys()
            and all(matrix[f"api_routes:lite:{operation}"]["disposition"] == "MODIFY" for operation in added),
            "Dashboard API consumers do not match classified routes and evidence links")
    return {"tagged_routes": len(tagged), "lite_routes": len(lite), "retained_consumers": len(tagged & lite),
            "authorized_retired_editor_routes": len(retired_consumers), "added_routes_with_consumers": len(added),
            "unmatched_methods_without_consumers_per_edition": 1,
            "auxiliary_transport_sites_per_edition": tagged_aux["direct_transport_sites"],
            "auxiliary_routes_per_edition": len(auxiliary_routes),
            "frontend_routes_tagged": len(tagged | auxiliary_routes), "frontend_routes_lite": len(lite | auxiliary_routes),
            "ui_declarations_tagged": len(tagged_ui), "ui_declarations_lite": len(lite_ui),
            "ui_rest_sites_tagged": tagged_sites, "ui_rest_sites_lite": lite_sites,
            "ui_declarations_with_changed_rest_operations": len(ui_delta),
            "baseline_csv_bindings": csv_bindings,
            "rendered_spec_save_requests": rendered_saves,
            "rendered_architecture_and_card_requests": architecture_and_card,
            "rendered_receipt_reads": receipt_reads}


def verify_lineage_board_runtime(root, matrix, entries, *, verify_artifacts):
    replay = read(root / LINEAGE_RUNTIME)
    release = read(root / NODE_REPORT)
    tagged = read(root / "inventory/r5-spec-missing-link-policy-restart.json")
    require(replay["wheel"] == release["wheel"] and replay["source_commit"] == release["product_commit"]
            and replay["tagged_wheels"] == tagged["tagged_wheels"] and replay["tagged_commits"] == tagged["tagged_commits"]
            and replay["original_stores_used"] is False and set(replay["editions"]) == {"tagged", "lite"},
            "Unexpected Lineage activation release or store")
    require(replay["routes"] == list(LINEAGE_RUNTIME_ROUTES)
            and all(matrix[identity]["disposition"] == "KEEP" and LINEAGE_RUNTIME in entries[identity]["evidence"]
                    for identity in LINEAGE_RUNTIME_ROUTES), "Missing unchanged activation and graph route evidence")
    ready = {"status": 200, "code": None, "retry_after": None}
    busy = {"status": 503, "code": "board_runtime_busy", "retry_after": "1"}
    success = {"activation": [ready], "graph": 200, "topics": 200}
    fixtures = {}
    if verify_artifacts and "fixtures" in replay:
        fixtures = {edition: read(verify_file(root, proof)) for edition, proof in replay["fixtures"].items()}
        require(fixtures.keys() == replay["editions"].keys(), "Missing populated Lineage fixture")
        require(replay["terminals"].keys() == set(fixtures) | {"elapsed", "smoke"}
                and all(verify_file(root, proof).read_text(encoding="utf-8-sig").strip() == "0"
                        for proof in replay["terminals"].values()),
                "The populated Lineage replay did not finish successfully")
    for edition, capture in replay["editions"].items():
        outcomes = {"copied": {**success, "activation": [busy] * 4}, "fresh": success,
                    "copied_after_peer": success, "fresh_restarted": success,
                    "copied_restarted": success if edition == "tagged" else {**success, "activation": [busy, busy, ready]}}
        require(capture["outcomes"] == outcomes, f"Unexpected copied or fresh Board decisions in {edition}")
        if verify_artifacts:
            fixture = fixtures.get(edition)
            if fixture:
                if edition == "tagged":
                    outcomes["copied_after_peer"] = {**success, "activation": [busy, ready]}
                require(capture["replayed_outcomes"] == outcomes,
                        f"Unexpected populated-fixture activation sequence in {edition}")
            result = read(verify_file(root, capture["result"]))
            raw = read(verify_file(root, capture["http"]))
            packages = list(replay["tagged_wheels"].values()) if edition == "tagged" else [replay["wheel"]]
            require([item["proof"] for item in result["packages"]] == packages
                    and all(item["package_members"] > 0 for item in result["packages"])
                    and result["original_stores_used"] is False and result["copied_graph_marker"]["generation"] == "generation-1"
                    and result["copied_relational_before"] == result["copied_relational_after"] == result["source_relational_after"]
                    and all(result[key] == expected for key, expected in outcomes.items()),
                    f"Unexpected Lineage fixture, graph marker or results in {edition}")
            require(raw["copied.board"]["status"] == 200 and raw["fresh.board"]["status"] == 201
                    and raw["copied.board"]["body"]["id"] != raw["fresh.board"]["body"]["id"],
                    f"Copied and fresh Board were not distinct in {edition}")
            if fixture:
                require(fixture["original_stores_used"] is False and fixture["sqlite_input_unchanged"]
                        and fixture["packages"] == result["packages"]
                        and fixture["board"] == raw["copied.board"]["body"]["id"]
                        and fixture["marker"] == result["copied_graph_marker"]
                        and fixture["rows_sha256"] == result["copied_relational_before"]
                        and fixture["tables"] == {"ideations": 2, "specs": 5, "cards": 6,
                                                  "spec_dependencies": 5, "card_dependencies": 4},
                        f"Unexpected populated Lineage source in {edition}")
            for phase, expected in outcomes.items():
                board = raw["fresh.board" if phase.startswith("fresh") else "copied.board"]["body"]["id"]
                for attempt, status in enumerate(expected["activation"], 1):
                    response = raw[f"{phase}.activate.{attempt}"]
                    require(response["status"] == status["status"] and response["retry_after"] == status["retry_after"],
                            f"Activation wire status differs in {edition} {phase}")
                    require(response["body"] == {"board_id": board, "state": "ready"} if status == ready else
                            response["body"]["detail"]["code"] == busy["code"] and response["body"]["detail"]["retryable"] is True,
                            f"Activation wire decision differs in {edition} {phase}")
                graph, topics = raw[f"{phase}.graph"], raw[f"{phase}.topics"]
                expected_nodes = 0 if phase.startswith("fresh") else 1
                require(graph["status"] == topics["status"] == 200 and len(graph["body"]["nodes"]) == expected_nodes
                        and graph["body"]["metadata"]["edge_read_status"] == "ok"
                        and graph["body"]["metadata"]["edge_tables_failed"] == 0,
                        f"Graph or Topics read changed in {edition} {phase}")
                if fixture and expected_nodes:
                    node, = graph["body"]["nodes"]
                    require(node["id"] == fixture["node_id"] and node["title"] == fixture["node_title"],
                            f"The seeded node changed in {edition} {phase}")
    elapsed = replay["elapsed_control"]
    require(elapsed["initial"] == [busy] * 4 and elapsed["graph"] == elapsed["topics"] == 200
            and len(elapsed["probes"]) == 1 and elapsed["probes"][0]["scheduled_seconds"] == 15
            and elapsed["probes"][0]["elapsed_seconds"] >= 15 and elapsed["probes"][0]["status"] == 200,
            "The elapsed activation control did not recover within the observed probe")
    if verify_artifacts:
        for proof in (*replay["runners"], replay["wheel"], *replay["tagged_wheels"].values()):
            verify_file(root, proof)
        observed = read(verify_file(root, elapsed["result"]))
        wire = read(verify_file(root, elapsed["http"]))
        require(observed["original_stores_used"] is False and [item["proof"] for item in observed["packages"]] == [replay["wheel"]]
                and observed["before_sha256"] == observed["after_sha256"] == observed["source_after_sha256"]
                and all(observed[key] == elapsed[key] for key in ("initial", "probes", "graph", "topics")),
                "The elapsed activation control changed the release, timings or copied records")
        response = wire["copied.wait_15"]
        board = wire["copied.board"]["body"]["id"]
        expected_calls = {"copied.board", "copied.wait_15", "copied.graph", "copied.topics"}
        expected_calls.update(f"copied.activate.{attempt}" for attempt in range(1, 5))
        require(set(wire) == expected_calls and response["status"] == 200
                and response["body"] == {"board_id": board, "state": "ready"}
                and wire["copied.graph"]["status"] == wire["copied.topics"]["status"] == 200,
                "The retry relied on a second Board or failed to recover graph reads")
        if fixture := fixtures.get("lite"):
            node, = wire["copied.graph"]["body"]["nodes"]
            require(board == fixture["board"] and observed["before_sha256"] == fixture["rows_sha256"]
                    and node["id"] == fixture["node_id"] and node["title"] == fixture["node_title"],
                    "The elapsed probe changed the populated graph fixture")
        smoke = replay["installation_smoke"]
        installed = read(verify_file(root, smoke["result"]))
        require(installed["provenance"]["wheel_sha256"] == replay["wheel"]["sha256"]
                and all(installed[phase] is True for phase in ("init", "restart", "sqlite_backup_verified",
                                                               "full_backup_verified", "full_backup_restored")),
                "The current Lineage wheel did not pass init, restart and complete restore")
        runtime = installed["runtime"]
        require(len(set(runtime["boards"])) == 2 and runtime["tools"] == 19 and runtime["resources"] == 8
                and all(runtime[field] is True for field in ("board_graph_ready", "created_project_graph_ready",
                                                              "local_operator_topic_persisted", "authenticated_project_read")),
                "The restored runtime did not recover both Boards, Topics and the authenticated MCP read")
        manifest = read(verify_file(root, smoke["manifest"]))
        upload = verify_file(root, smoke["restored_upload"])
        require(manifest["sha256"][f"uploads/{upload.name}"] == smoke["restored_upload"]["sha256"]
                and len(manifest["sha256"]) == installed["backup_source_files"],
                "The restored upload does not match the complete backup manifest")
        require(set(smoke["server_logs"]) == {"1", "2", "3"}, "Missing startup, restart or restored server log")
        for phase, proof in smoke["server_logs"].items():
            server = verify_file(root, proof).read_text(encoding="utf-8-sig", errors="replace")
            activations = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" (\d+)', server)
            reads = re.findall(r'GET /api/v1/kg/boards/([^/]+)/graph HTTP/1\.1" 200', server)
            require({board for board, status in activations if status == "200"} == set(runtime["boards"])
                    and set(reads) == set(runtime["boards"]), f"Missing successful installed graph reads at phase {phase}")
        verify_file(root, smoke["runner"])
    return {"editions": 2, "typed_busy_per_first_copied_board": 4, "fresh_first_attempt_ready": 2,
            "successful_graph_reads_per_edition": 5, "elapsed_control_ready_seconds": elapsed["probes"][0]["elapsed_seconds"],
            "fresh_restart_and_restore_verified": True}


def verify_graph_retry_contract(results, expected_count):
    require(len(results) == expected_count
            and results["last-allowed-retry"] == {"attempts": 4, "delays": [1, 2, 4], "final_http_error": None}
            and results["exhausted"] == {"attempts": 4, "delays": [1, 2, 4], "final_http_error": 503}
            and all(results[name]["attempts"] == 1 for name in (
                "generic-unavailable", "busy-without-hint", "busy-without-retryable", "malformed", "non-503",
            )), "The smoke client retries more than typed and bounded contention")


def verify_restored_graph_replay(root, report, release, orders):
    replay = report["replay"]
    restoration = release["restoration_replay"]
    require(replay["snapshot_manifest"] == restoration["backup_manifest"]
            and replay["retry_contract"]["sha256"] == report["artifacts"]["retry_contract"]["sha256"],
            "The cold graph replay used an unrelated backup or retry contract")
    verify_qualified_restoration(root, release, restoration)
    snapshot = read(verify_file(root, replay["snapshot_manifest"]))
    smoke = read(verify_file(root, restoration["smoke"]))
    runtime = smoke["runtime"]
    members = smoke["provenance"]["source_member_count"]
    for edition in ("wheel", "previous_wheel"):
        verify_file(root, release[edition])
    peer = runtime["created_project_id"]
    starter, = set(runtime["boards"]) - {peer}
    identities = {"starter": starter, "peer": peer}
    cases = orders | {
        "current-held": orders["current-starter"], "previous-held": orders["previous-starter"],
        "current-held-bounded": orders["current-bounded"],
    }
    held_requests = {"current-held": 1, "previous-held": 1, "current-held-bounded": 2}
    require(replay["cases"].keys() == cases.keys(), "The cold graph replay omitted an order or writer-lock case")
    require(replay["runners"].keys() == {"manual", "bounded", "held_writer", "held_bounded", "retry_contract"},
            "The cold graph replay is missing runner sources")
    for proof in replay["runners"].values():
        verify_file(root, proof)
    for name, (edition, order) in cases.items():
        case = replay["cases"][name]
        capture = read(verify_file(root, case["capture"]))
        log = verify_file(root, case["log"]).read_text(encoding="utf-8-sig", errors="replace")
        terminal = verify_file(root, case["terminal"]).read_text(encoding="utf-8-sig").strip()
        boards = [identities[role] for role in order]
        require(terminal == "0" and capture["case"] == name and capture["wheel"] == release[edition]
                and capture["activated_in_order"] == boards and capture["boards"].keys() == set(boards)
                and capture["restored_database_before_boot_sha256"] == snapshot["sha256"][snapshot["database"]]
                and capture["backup_manifest_sha256"] == replay["snapshot_manifest"]["sha256"]
                and capture["backup_manifest_preserved"] and capture["original_stores_used"] is False
                and capture["restored_topics"] == ["Local operator smoke"]
                and capture["verified_installed_members"] == members,
                f"Cold graph case {name} used unexpected package bytes or backup data")
        for board in boards:
            witness = capture["boards"][board]
            busy_count = held_requests.get(name, 0) if board == starter else 0
            expected = [503] * busy_count + [200]
            observed = re.findall(rf'POST /api/v1/boards/{board}/runtime/activate HTTP/1\.1" (\d+)', log)
            require([int(code) for code in observed] == expected
                    and log.count(f"board_runtime.activation_busy board={board} phase=acquire_writer") == busy_count
                    and witness["graph"]["status"] == 200 and witness["graph"]["body"] == {"nodes": [], "edges": []},
                    f"Unexpected activation sequence or graph in {name}")
            if name.endswith("-bounded"):
                require(witness["automatic_attempt_statuses"] == expected, "The bounded client result differs from the wire")
                continue
            attempts = witness["attempts"]
            require([row["status"] for row in attempts] == expected
                    and attempts[-1]["body"] == {"board_id": board, "state": "ready"},
                    f"The typed activation reply changed in {name}")
            if busy_count:
                busy = attempts[0]
                require(busy["retry_after"] == "1" and busy["body"]["detail"]["code"] == "board_runtime_busy"
                        and busy["body"]["detail"]["retryable"] is True,
                        f"The held writer did not exercise real retryable contention in {name}")
    verify_graph_retry_contract(read(verify_file(root, replay["retry_contract"])), report["retry_contract_cases"])


def verify_restored_graph_activation(root, *, verify_artifacts):
    report = read(root / RESTORED_GRAPH)
    release = read(root / QUALIFICATION)
    orders = {
        "current-starter": ("wheel", ["starter", "peer"]),
        "current-peer": ("wheel", ["peer", "starter"]),
        "previous-starter": ("previous_wheel", ["starter", "peer"]),
        "current-bounded": ("wheel", ["starter", "peer"]),
    }
    require(release["restored_graph"]["first_start_activation_http"] == 503
            and report["historical_first_restore"] == {"http": 503, "response_body_recorded": False}
            and report["original_stores_used"] is False, "Restored graph audit lost its historical scope")
    require(report["snapshot_manifest"] == release["artifacts"]["backup_manifest"]
            and report["cases"].keys() == orders.keys()
            and report["retry_contract_cases"] == 9 and report["full_smoke_completed"],
            "The restored graph audit is missing its control or complete smoke")
    for name, (edition, order) in orders.items():
        case = report["cases"][name]
        require(case["wheel"] == release[edition] and case["order"] == order, f"Unexpected restore case: {name}")
    if verify_artifacts and "replay" in report:
        verify_restored_graph_replay(root, report, release, orders)
        return {"fresh_restore_cases": len(orders), "controlled_writer_cases": len(report["replay"]["cases"]) - len(orders),
                "retry_contract_cases": report["retry_contract_cases"], "full_smoke_completed": True}
    if verify_artifacts:
        artifacts = {key: verify_file(root, proof) for key, proof in report["artifacts"].items()}
        verify_file(root, report["snapshot_manifest"])
        previous = read(verify_file(root, release["artifacts"]["restored_probe"]))
        first_log = verify_file(root, release["artifacts"]["restore_server_log"]).read_text(errors="replace", encoding="utf-8")
        starter, = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" 503', first_log)
        peer, = set(previous["board_ids"]) - {starter}
        identities = {"starter": starter, "peer": peer}
        snapshot = read(Path(report["snapshot_manifest"]["path"]))
        for name, case in report["cases"].items():
            capture = read(verify_file(root, case["capture"]))
            actual_order = [identities[key] for key in case["order"]]
            require(capture["case"] == name and capture["wheel"] == case["wheel"]
                    and capture["activated_in_order"] == actual_order and set(capture["boards"]) == set(actual_order)
                    and capture["restored_database_before_boot_sha256"] == snapshot["sha256"][snapshot["database"]]
                    and capture["backup_manifest_sha256"] == report["snapshot_manifest"]["sha256"]
                    and capture["backup_manifest_preserved"] and capture["original_stores_used"] is False
                    and capture["restored_topics"] == ["Local operator smoke"] and capture["verified_installed_members"] > 0,
                    f"Restore case {name} used unexpected data or package")
            for role, board in zip(case["order"], actual_order, strict=True):
                witness = capture["boards"][board]
                require(witness["graph"]["status"] == 200 and witness["graph"]["body"] == {"nodes": [], "edges": []},
                        f"The restored graph could not be queried in {name}")
                if name == "current-bounded":
                    statuses = witness["automatic_attempt_statuses"]
                    require(1 <= len(statuses) <= 4 and statuses[-1] == 200 and set(statuses[:-1]) <= {503},
                            "The bounded client did not open the restored graph")
                else:
                    attempts = witness["attempts"]
                    statuses = [item["status"] for item in attempts]
                    for item in attempts:
                        if item["status"] == 503:
                            require(item["retry_after"] == "1" and item["body"]["detail"]["code"] == "board_runtime_busy"
                                    and item["body"]["detail"]["retryable"] is True,
                                    f"The reconstructed 503 in {name} was not safe to retry")
                        else:
                            require(item["status"] == 200 and item["body"] == {"board_id": board, "state": "ready"},
                                    f"Unexpected Board activation response in {name}")
                require(case["statuses"][role] == statuses,
                        f"The activation sequence changed in {name}")
            if name in ("current-starter", "previous-starter", "current-bounded"):
                require(case["statuses"]["starter"][0] == 503
                        and any(f"board={starter} phase=acquire_writer" in log for log in capture["diagnostics"]),
                        f"The cold writer contention did not reproduce in {name}")
        verify_graph_retry_contract(read(artifacts["retry_contract"]), report["retry_contract_cases"])
        smoke = read(artifacts["smoke"])
        require(artifacts["smoke_exit"].read_text(encoding="utf-8-sig").strip() == "0"
                and smoke["provenance"]["wheel_sha256"] == release["wheel"]["sha256"]
                and all(smoke[key] for key in SMOKE_CHECKS) and all(smoke["runtime"][key] for key in SMOKE_RUNTIME)
                and smoke["runtime"]["tools"] == 19 and smoke["runtime"]["resources"] == 8,
                "The full installed-wheel smoke did not restore the current release")
        smoke_log = artifacts["smoke_restore_log"].read_text(encoding="utf-8-sig", errors="replace")
        opened = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" 200', smoke_log)
        require(sorted(opened) == smoke["runtime"]["boards"], "The restored smoke did not open both Board graphs")
    return {"fresh_restore_cases": len(orders), "retry_contract_cases": report["retry_contract_cases"],
            "full_smoke_completed": report["full_smoke_completed"]}


def verify_lineage_release(root, matrix, *, verify_artifacts):
    report = read(root / LINEAGE_RELEASE)
    lineage = read(root / LINEAGE_REPORT)
    previous = read(root / QUALIFICATION)
    current = lineage["product_commit"]
    require(report["source_commit"] == current and report["wheel"] == lineage["wheel"]
            and report["previous_wheel"] == previous["wheel"] and report["original_stores_used"] is False
            and not git("diff", "--name-only", current, report["input_commit"], "--", *SOURCE_SCOPE).strip(),
            "The Lineage release qualification used an unexpected source, wheel or store")
    changed = git("diff", "--name-only", previous["source_commit"], current, "--", *SOURCE_SCOPE).decode().splitlines()
    require(set(changed) == LINEAGE_FILES and report["frontend_evidence"] == LINEAGE_REPORT,
            "The Lineage release has an unexpected source delta or frontend suite")
    source_authorities = {path: matrix[f"files:community:{path}"] for path in changed}
    require(all(row["disposition"] == "MODIFY" and row["authority"] == "K01/A62" for row in source_authorities.values()),
            "A Lineage frontend change lacks preservation authority")
    metrics = report["metrics"]
    require(metrics == {**previous["metrics"], "frontend_passes": lineage["full_frontend"]["passed"]}
            and lineage["full_frontend"]["files"] == metrics["frontend_files"],
            "The Lineage release changed the audited scope")
    if verify_artifacts:
        if "replay" in lineage["full_frontend"]:
            verify_lineage_full_frontend(root, lineage, previous)
        paths = {name: verify_file(root, proof) for name, proof in report["artifacts"].items()}
        for stage in ("live", "registry", "rest", "targets", "smoke", "storage"):
            require(paths[f"{stage}_exit"].read_text(encoding="utf-8-sig").strip() == "0", f"Release check failed: {stage}")
        wheel = verify_file(root, report["wheel"])
        old_wheel = verify_file(root, report["previous_wheel"])
        require(compare_backend(old_wheel, wheel) == lineage["identical_backend_members"],
                "Native package bytes changed between the two release audits")
        live = read(paths["live"])
        old_live = read(verify_file(root, previous["artifacts"]["live"]))
        with ZipFile(wheel) as archive:
            verify_served_assets(archive, live["served_frontend_assets"], metrics["served_assets"])
        openapi = read(paths["openapi"])
        require(live["wheel_sha256"] == report["wheel"]["sha256"] and live["wheel_source_commit"] == current
                and live["original_stores_used"] is False
                and live["openapi_canonical_sha256"] == sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest()
                and all(live[key] == old_live[key] for key in (
                    "framework_http", "public_tools", "published_and_fallback_resources",
                    "unassigned_board_fallback_refused", "openapi_canonical_sha256",
                )), "Installed REST or authenticated resource behavior differs from the previous wheel")

        provenance = {"wheel_sha256": report["wheel"]["sha256"], "wheel_source_commit": current}
        for name in ("rest_registry", "mcp_registry"):
            record = read(paths[name])
            old = read(verify_file(root, previous["artifacts"][name]))
            require(record == {**old, **provenance}, f"Installed registry differs: {name}")
        wire = read(paths["rest_complete"])
        old_wire = read(verify_file(root, previous["artifacts"]["rest_complete"]))
        require(all(wire[key] == value for key, value in old_wire.items() if key != "openapi_sha256"),
                "The live OpenAPI wire comparison changed")
        targets = read(paths["targets_observed"])
        old_targets = read(verify_file(root, previous["artifacts"]["targets_observed"]))
        verdicts = observe_junit(paths["targets_junit"])
        require(Counter(outcome for outcomes in verdicts.values() for outcome in outcomes) == {"passed": metrics["native_auth_tests"]}
                and targets["exit"] == 0 and targets["cases"] == old_targets["cases"] and targets["suite"] == old_targets["suite"],
                "Installed receipt transport differs from the prior release replay")

        smoke = read(paths["smoke"])
        runtime = smoke["runtime"]
        require(smoke["provenance"]["wheel_sha256"] == report["wheel"]["sha256"]
                and all(smoke[key] for key in (*SMOKE_CHECKS, "cold_board_deletion_verified"))
                and all(runtime[key] for key in (*SMOKE_RUNTIME, "local_operator_topic_persisted"))
                and runtime["tools"] == metrics["mcp_public_tools"] and runtime["resources"] == metrics["mcp_public_guides"],
                "The installed smoke did not pass restart and full restore")
        phases = {}
        for phase in ("first", "restart", "restored"):
            log = paths[f"{phase}_server_log"].read_text(encoding="utf-8-sig", errors="replace")
            raw = re.findall(r'POST /api/v1/boards/([^/]+)/runtime/activate HTTP/1\.1" (\d+)', log)
            statuses = {board: [int(code) for identity, code in raw if identity == board] for board in runtime["boards"]}
            require(len(statuses) == 2 and {board for board, _ in raw} == statuses.keys()
                    and all(1 <= len(codes) <= 4 and codes[-1] == 200 and set(codes[:-1]) <= {503}
                            for codes in statuses.values()), f"Both Board graphs must open in {phase}")
            phases[phase] = statuses
        require(phases == report["board_activations"], "The reported Board activation results changed")
        manifest = read(paths["backup_manifest"])["sha256"]
        require(len(manifest) == smoke["backup_source_files"]
                and manifest["uploads/local-smoke-fixture.bin"] == report["artifacts"]["restored_upload"]["sha256"],
                "The restored upload differs from the full backup")

        storage = read(paths["storage"])
        old_storage = read(verify_file(root, previous["artifacts"]["storage"]))
        require(all(storage[key] == value for key, value in provenance.items())
                and storage["baseline_objects_preserved"] == metrics["sqlite_baseline_objects"]
                and storage["installed_objects"] == metrics["sqlite_current_objects"]
                and storage["removed_or_changed_baseline_objects"] == 0
                and len(storage["steps"]) == len(old_storage["steps"]) == 3, "SQLite copy upgrades changed the schema census")
        for actual, old in zip(storage["steps"], old_storage["steps"], strict=True):
            require(actual["source_database_unchanged"]
                    and all(actual[key] == value for key, value in old.items() if key != "preserved_tables_sha256"),
                    "A SQLite copy upgrade changed its approved schema delta")
        for name, measured in storage["databases"].items():
            fixture = read(paths[f"{name}_fixture"])
            require(fixture["input_unchanged"] and fixture["version"] == measured["version"]
                    and fixture["copied_database_sha256"] == measured["database_sha256"]
                    and measured["schema_sha256"] == old_storage["databases"][name]["schema_sha256"],
                    f"SQLite fixture or schema differs in {name}")
        refused = storage["baseline_startup_refusal"]
        require(refused == {**old_storage["baseline_startup_refusal"],
                            "database_sha256_before_and_after": storage["databases"]["baseline"]["database_sha256"]},
                "Opening an unconverted tagged copy did not fail without changing it")
    return {**metrics, "full_restore_passed": True}
