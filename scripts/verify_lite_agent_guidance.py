"""Audit installed Refinement and Task instructions against the Lite contracts."""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_frontend_test_qualification import passing_cases, verify_terminal_log
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import read_json


REPORT = "inventory/r5-installed-agent-guidance.json"
SOURCE = "frontend/src/components/"
CHANGED = {
    SOURCE + "code-traceability/SubmissionGuideDialog.tsx": "M02/M13/R03/R08/A1-01",
    SOURCE + "code-traceability/__tests__/CodeTraceabilityPanels.test.tsx": "M02/M13/R03/R08/A1-01",
    SOURCE + "help/HelpPanel.tsx": "M02/M13/M14/R04/R08/A1-13/A62",
    SOURCE + "help/__tests__/HelpPanel.policyGovernance.test.tsx": "M02/M13/M14/R04/A1-13",
}
RETIRED = re.compile(r"okto_pulse_|okto-pulse://reference|execution-receipts")
GUIDES = {"refinement": "discovery", "task": "execution"}


def compare_backend(before, after):
    with ZipFile(before) as original, ZipFile(after) as candidate:
        def payload(wheel):
            return {name for name in wheel.namelist()
                    if not name.startswith("pulse_lite/frontend_dist/") and ".dist-info/" not in name}

        retained = payload(original)
        require(retained == payload(candidate) and all(original.read(name) == candidate.read(name) for name in retained),
                "The guidance change modified the backend payload")
        return len(retained)


def check_copy(run, fixture, tools, paths):
    text = run["copied"]
    kind = run["entity"]
    require(not RETIRED.search(text) and not RETIRED.search(run["visible"])
            and "Optional source provenance" in run["visible"]
            and "Formal receipts are optional" in text and run["keyboardFocusReturned"],
            f"Retired or inaccessible instructions for {kind}")
    guides = set(re.findall(r"pulse-lite://guides/[a-z-]+", text))
    expected = {f"pulse-lite://guides/{GUIDES[kind]}"}
    if kind == "task":
        expected.add("pulse-lite://guides/progress")
    require(guides == expected and guides <= set(fixture["published_guides"]), f"Wrong guide for {kind}")
    called = re.findall(r"\b(pulse_\w+)\((\{[^}]+\})\)", text)
    expected_scope = {"board_id": fixture["board"], "target_type": kind,
                      "target_id": fixture["refinement" if kind == "refinement" else "card"]}
    require([tool for tool, _ in called] == ["pulse_read", "pulse_next"]
            and all(json.loads(scope) == expected_scope for _, scope in called)
            and set(re.findall(r"\bpulse_\w+", text)) <= tools
            and ("pulse_report_progress" in text) == (kind == "task"), f"Wrong callable scope for {kind}")
    references = re.findall(r"\b(GET|POST|PUT) (/[^\s.]+)", text)
    require(references and all(method.lower() in paths.get("/api/v1/boards/{board_id}" + route, {})
                               for method, route in references), f"Unpublished REST reference for {kind}")


def verify_installed_agent_guidance(root, matrix, entries, *, verify_artifacts):
    report = read_json(root / REPORT)
    previous = read_json(root / "inventory/r5-current-release-delta-audit.json")
    require(report["previous_wheel"] == previous["current_wheel"] and report["baseline_commit"] == previous["current_product_commit"],
            "The agent guidance proof compared the wrong predecessor")
    scope = ("frontend", "src", "tests", "pyproject.toml", "uv.lock", ":!src/pulse_lite/frontend_dist")
    changed = git("diff", "--name-only", report["baseline_commit"], report["product_commit"], "--", *scope)
    require(set(changed.decode().splitlines()) == CHANGED.keys(), "The agent guidance product scope differs")
    for path, authority in CHANGED.items():
        identity = f"files:community:{path}"
        require(matrix[identity]["authority"] == authority and matrix[identity]["disposition"] == "MODIFY"
                and REPORT in entries[identity]["evidence"], f"Missing agent guidance authorization for {path}")
    require(report["identical_backend_members"] == 1405 and report["frontend_passes"] == 45
            and report["browser_runs"] == 4 and report["served_assets"] == 79,
            "Incomplete installed agent guidance evidence")
    if verify_artifacts:
        old, new = (verify_file(root, report[label]) for label in ("previous_wheel", "wheel"))
        require(compare_backend(old, new) == report["identical_backend_members"], "Unexpected backend member count")
        captures = report["captures"]
        files, cases = passing_cases(verify_file(root, captures["junit"]))
        verify_terminal_log(verify_file(root, captures["frontend_log"]), len(files), cases.total())
        require(files == {path for path in CHANGED if "/__tests__/" in path}
                and cases.total() == report["frontend_passes"], "Wrong focused agent guidance tests")
        fixture = read_json(verify_file(root, captures["fixture"]))
        require(fixture["original_stores_used"] is False and fixture["wheel"]["wheel_sha256"] == report["wheel"]["sha256"],
                "The browser used the wrong installation or fixture")
        openapi = read_json(verify_file(root, captures["openapi"]))
        require(sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest()
                == previous["rest"]["canonical_openapi_sha256"], "REST changed with the guidance")
        tools = {file.name.split(".", 1)[0] for file in (root / "contracts/migration").glob("pulse_*.input.schema.json")}
        runs = read_json(verify_file(root, captures["browser"]))["runs"]
        require(len(runs) == report["browser_runs"] and {(run["entity"], run["width"]) for run in runs}
                == {(kind, width) for kind in GUIDES for width in (1440, 390)}, "Incomplete installed browser runs")
        for run in runs:
            check_copy(run, fixture, tools, openapi["paths"])
        served = read_json(verify_file(root, captures["served_assets"]))
        packaged = read_json(root / "inventory/r5-packaged-diagram-resources.json")
        require(len(served["served_files"]) == report["served_assets"] and served == packaged["served"]["lite"],
                "The installed agent guidance frontend did not match the current bundle evidence")
        for label in ("build_log", "browser_log", "server_runner", "browser_runner", "browser_launcher"):
            verify_file(root, captures[label])
    return {key: report[key] for key in ("identical_backend_members", "frontend_passes", "browser_runs", "served_assets")}
