"""Exercise the pinned Board Settings fields against an installed Lite server."""

from argparse import ArgumentParser
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from release_mcp_smoke import McpClient
from smoke_lite_wheel import port, wait_for_api
from verify_lite_wheel import verify_installed_wheel


BOARD_SETTINGS = {
    "max_scenarios_per_card": 4,
    "skip_test_coverage_global": True,
    "skip_rules_coverage_global": True,
    "skip_trs_coverage_global": True,
    "skip_code_evidence_coverage_global": True,
    "skip_contract_coverage_global": True,
    "skip_ir_coverage_global": True,
    "skip_or_coverage_global": True,
    "skip_task_requirement_link_gate_global": True,
    "skip_decisions_coverage_global": True,
    "skip_cognitive_consolidation": True,
    "bug_learning_closeout": "blocking",
    "missing_link_gate": "blocking",
    "kg_query_timeout_ms": 12000,
    "allow_agent_self_answering": False,
    "require_full_context_for_critical_actions": False,
    "reviewer_separation_mode": "off",
    "lint_languages": ["pt-BR", "en-US"],
    "impact_evidence_mode": "require",
    "design_system_gate_mode": "blocking",
    "code_traceability": {
        "mode": "blocking",
        "evidence_attestation": "required",
        "target_resolution": "required_current_receipt",
        "accepted_attestor_policy": "granular_permission_and_board_allowlist",
        "minimum_trust": "corroborated",
        "preflight_freshness_seconds": 720,
        "overlap_policy": "block_parallel",
        "observed_state_policy": "require_committed_attestation",
        "receipt_content": "metadata_only",
    },
    "delivery_evidence_gate": "advisory",
    "require_task_validation": False,
    "min_confidence": 76,
    "min_completeness": 86,
    "max_drift": 42,
    "require_spec_validation": False,
    "min_spec_confidence": 75,
    "min_spec_clarity": 85,
    "min_spec_assertiveness": 83,
    "min_spec_decidability": 84,
    "max_spec_ambiguity": 24,
    "require_ideation_ambiguity_gate": True,
    "max_ideation_ambiguity": 2,
    "require_refinement_ambiguity_gate": True,
    "max_refinement_ambiguity": 2,
    "require_spec_resource_task_coverage": False,
    "auto_derive_spec_resources_enabled": True,
    "auto_derive_spec_resource_types": ["architecture", "mockup"],
    "require_test_task_for_bug": False,
    "bug_test_gate_min_severity": "major",
    "skip_test_evidence_global": True,
}
FLOW_SETTINGS = {"general_stale_hours": 40, "rejected_stale_hours": 24, "overrides": {"pending": 12}}
PLANNING_POLICY_COMPONENTS = {
    "skip_test_coverage_global": ("acceptance_coverage", "test_card_coverage"),
    "skip_rules_coverage_global": ("business_coverage",),
    "skip_trs_coverage_global": ("technical_coverage",),
    "skip_contract_coverage_global": ("contract_coverage",),
    "skip_ir_coverage_global": ("integration_coverage",),
    "skip_or_coverage_global": ("observability_coverage",),
    "skip_task_requirement_link_gate_global": ("task_requirement_links",),
}


@contextmanager
def serve(python: Path, directory: Path, attempt: int):
    api_port, mcp_port = port(), port()
    while api_port == mcp_port:
        mcp_port = port()
    origin = f"http://127.0.0.1:{api_port}"
    opener = build_opener(ProxyHandler({}))
    env = os.environ.copy()
    for key in (
        "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "PYTHONPATH",
        "PORT", "MCP_PORT", "PUBLIC_API_PORT", "PUBLIC_MCP_PORT", "PUBLIC_HOST", "HOST", "MCP_HOST",
    ):
        env.pop(key, None)
    env.update(KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false", OKTO_PULSE_NO_BANNER="1", PYTHONIOENCODING="utf-8")
    log = directory / f"serve-{attempt}.log"
    args = [
        str(python), "-I", "-B", "-u", "-m", "pulse_lite.cli", "serve",
        "--home", str(directory / "lite-home"), "--accept-terms",
        "--api-port", str(api_port), "--mcp-port", str(mcp_port),
    ]
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with log.open("wb") as output:
        process = subprocess.Popen(args, cwd=directory, env=env, stdout=output, stderr=subprocess.STDOUT, **group)
        try:
            wait_for_api(process, opener, origin, log, 240)

            def call(method: str, path: str, payload=None, *, expect=200):
                data = None if payload is None else json.dumps(payload).encode("utf-8")
                request = Request(origin + "/api/v1" + path, data, {"Content-Type": "application/json"}, method=method)
                try:
                    with opener.open(request, timeout=100) as response:
                        assert response.status == expect, (method, path, response.status, expect)
                        return json.load(response)
                except HTTPError as exc:
                    body = json.load(exc)
                    assert exc.code == expect, (method, path, exc.code, expect, body)
                    return body

            yield call, f"http://127.0.0.1:{mcp_port}/mcp"
        finally:
            if process.poll() is None:
                process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                try:
                    process.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise RuntimeError(f"Installed server did not stop gracefully. See {log}")


def schema_paths(schemas: dict, name: str, prefix: str = "") -> set[str]:
    paths = set()
    for field, schema in schemas[name]["properties"].items():
        path = prefix + field
        paths.add(path)
        ref = schema.get("$ref", "").removeprefix("#/components/schemas/")
        if ref and "properties" in schemas[ref]:
            paths.update(schema_paths(schemas, ref, prefix=path + "."))
    return paths


def seed_planning_boards(api) -> dict[str, tuple[str, str, str]]:
    spec_payload = {
        "title": "Policy effect fixture",
        "delivery_context": "greenfield",
        "functional_requirements": [{"id": "fr_note", "text": "Persist a note."}],
        "technical_requirements": [{"id": "tr_note", "text": "Store the note atomically."}],
        "api_contracts": [{"id": "api_notes", "method": "POST", "path": "/notes"}],
        "integration_requirements": [{"id": "ir_note", "title": "Sync notes"}],
        "observability_requirements": [{"id": "or_note", "title": "Track note writes"}],
        "acceptance_criteria": [{"id": "ac_note", "text": "The note can be retrieved."}],
        "test_scenarios": [{"id": "ts_note", "title": "Save a note", "status": "ready"}],
    }
    boards = {}
    for label in ("edited", "control"):
        board = api("POST", "/boards", {"name": f"Coverage policy {label}"}, expect=201)
        path = f"/boards/{board['id']}"
        api("PATCH", path, {"settings": {"require_spec_validation": True}})
        spec = api("POST", path + "/specs", spec_payload, expect=201)
        card = api("POST", path + "/cards", {
            "title": "Record a note", "card_type": "normal", "spec_id": spec["id"],
        }, expect=201)
        boards[label] = (board["id"], spec["id"], card["card"]["id"])
    return boards


@contextmanager
def mcp_session(url: str, credential: str):
    client = McpClient(url, credential)
    try:
        init = client.rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "pulse-board-policy-verifier", "version": "1"},
        })
        client.client.headers["MCP-Protocol-Version"] = init["protocolVersion"]
        client.rpc("notifications/initialized", {}, notification=True)
        yield client
    finally:
        client.client.close()


def planning_decisions(cycle: dict, gates: set[str]) -> dict:
    return {
        item["key"]: (
            item["state"], item["mode"], item["native_result"], tuple(item["reason_codes"]),
        )
        for item in cycle["planning_readiness"]["components"] if item["key"] in gates
    }


def call_tool(mcp: McpClient, name: str, arguments: dict) -> dict:
    result = mcp.rpc("tools/call", {"name": name, "arguments": arguments})
    assert not result.get("isError"), (name, result.get("structuredContent", {}).get("error"))
    return result["structuredContent"]


def check_planning_policies(
    api, mcp: McpClient, boards: dict[str, tuple[str, str, str]],
    disabled: set[str], *, task_linked=False,
) -> dict:
    observed = {}
    disabled_result = ("ready", "off", "off", ("disabled_by_board_policy",))
    for label, (board_id, spec_id, _) in boards.items():
        overrides = disabled if label == "edited" else set()
        settings = api("GET", f"/boards/{board_id}")["settings"]
        assert all(settings[field] is (field in overrides) for field in PLANNING_POLICY_COMPONENTS)
        expected = {
            gate: disabled_result if field in overrides else ("blocked", "blocking", "failed", (f"{gate}_required",))
            for field, gates in PLANNING_POLICY_COMPONENTS.items() for gate in gates
        }
        if label == "edited" and task_linked:
            expected["task_requirement_links"] = ("ready", "blocking", "passed", ())
        gates = set(expected)
        cycle = api("GET", f"/specs/{spec_id}/validation-cycle?include_planning=true")
        found = planning_decisions(cycle, gates)
        assert found == expected, (label, sorted(overrides), found, expected)
        next_cycle = call_tool(mcp, "pulse_next", {
            "board_id": board_id, "target_type": "spec", "target_id": spec_id,
            "validation_cycle": {"include_planning": True},
        })["validation_cycle"]
        assert planning_decisions(next_cycle, gates) == found, (label, sorted(overrides))
        for transport in (cycle, next_cycle):
            items = {item["key"]: item for item in transport["planning_readiness"]["components"]}
            for gate, kind in (
                ("technical_coverage", "technical_requirement"), ("contract_coverage", "api_contract"),
                ("integration_coverage", "integration_requirement"), ("observability_coverage", "observability_requirement"),
                ("task_requirement_links", "functional_requirement"),
            ):
                if items[gate]["state"] == "blocked":
                    message = items[gate]["message"]
                    assert "pulse_relation_save" in message and "relation_type=link_task" in message
                    assert kind in message and "okto_pulse_link_task" not in message
        observed[label] = found
    return observed


def exercise(python: Path, directory: Path, baseline: dict) -> dict:
    directory.mkdir(parents=True, exist_ok=False)
    expected = {**BOARD_SETTINGS, "analytics": {"version": 1, "flow_health": {"version": 2, **FLOW_SETTINGS}}}
    checked_paths = (
        set(expected)
        | {"code_traceability." + field for field in BOARD_SETTINGS["code_traceability"]}
        | {"analytics.version", "analytics.flow_health", "analytics.flow_health.version"}
        | {"analytics.flow_health." + field for field in FLOW_SETTINGS}
    )
    assert checked_paths == schema_paths(baseline, "BoardSettings")
    with serve(python, directory, 1) as (api, mcp_url):
        control, = api("GET", "/boards")
        primary = api("POST", "/boards", {"name": "Configured policy"}, expect=201)
        path = f"/boards/{primary['id']}"
        control_path = f"/boards/{control['id']}"
        flow_path = path + "/analytics/flow-health/settings"
        control_settings = api("GET", control_path)["settings"]
        initial_settings = api("GET", path)["settings"]
        assert initial_settings["analytics"]["flow_health"]["version"] == 1
        assert api("PATCH", path, {"settings": BOARD_SETTINGS})["settings"] == {
            **BOARD_SETTINGS, "analytics": initial_settings["analytics"],
        }
        assert api("PATCH", flow_path, {"expected_version": 1, **FLOW_SETTINGS}) == {
            "board_id": primary["id"], "settings": expected["analytics"]["flow_health"],
        }
        stale = api("PATCH", flow_path, {"expected_version": 1, **FLOW_SETTINGS}, expect=409)
        assert stale["detail"]["code"] == "flow_health_settings_version_conflict", stale
        assert api("PATCH", path, {"settings": {"impact_evidence_mode": "off"}})["settings"] == {
            **expected, "impact_evidence_mode": "off",
        }
        assert api("PATCH", path, {"settings": {"impact_evidence_mode": "require"}})["settings"] == expected
        api("PATCH", path, {"settings": {"impact_evidence_mode": "disabled"}}, expect=422)
        api("PATCH", path, {"settings": {"code_traceability": {"preflight_freshness_seconds": 59}}}, expect=422)
        fixture = seed_planning_boards(api)
        agent = api("POST", "/agents", {"name": "Board policy verifier"}, expect=201)
        agent_id = agent["agent"]["id"]
        credential = agent["reveal_once_secret"]
        for board_id, _, _ in fixture.values():
            api("POST", f"/agents/{agent_id}/boards/{board_id}", expect=201)
        disabled = set()
        with mcp_session(mcp_url, credential) as mcp:
            decisions = {"initial": check_planning_policies(api, mcp, fixture, disabled), "updates": {}}
            for field in PLANNING_POLICY_COMPONENTS:
                api("PATCH", f"/boards/{fixture['edited'][0]}", {"settings": {field: True}})
                disabled.add(field)
                decisions["updates"][field] = check_planning_policies(api, mcp, fixture, disabled)
    with serve(python, directory, 2) as (api, mcp_url):
        assert api("GET", path)["settings"] == expected
        assert api("GET", control_path)["settings"] == control_settings
        assert api("GET", flow_path) == {"board_id": primary["id"], "settings": expected["analytics"]["flow_health"]}
        with mcp_session(mcp_url, credential) as mcp:
            decisions["after_restart"] = check_planning_policies(api, mcp, fixture, disabled)
            assert decisions["after_restart"] == next(reversed(decisions["updates"].values()))
            cleared = "skip_task_requirement_link_gate_global"
            api("PATCH", f"/boards/{fixture['edited'][0]}", {"settings": {cleared: False}})
            decisions["after_clearing_task_link_override"] = check_planning_policies(api, mcp, fixture, disabled - {cleared})
            board_id, spec_id, card_id = fixture["edited"]
            spec = api("GET", f"/specs/{spec_id}")
            task = call_tool(mcp, "pulse_next", {"board_id": board_id, "target_type": "task", "target_id": card_id})
            call_tool(mcp, "pulse_relation_save", {
                "board_id": board_id, "source": {"type": "task", "id": card_id},
                "target": {"type": "functional_requirement", "id": "fr_note"}, "spec_id": spec_id,
                "relation_type": "link_task", "operation": "add", "request_id": "verify-task-allocation-link",
                "expected_revision": spec["version"], "expected_edition": spec["edition"],
                "expected_card_revision": task["revision"],
            })
            decisions["after_adding_task_link"] = check_planning_policies(
                api, mcp, fixture, disabled - {cleared}, task_linked=True,
            )
    return {
        "planning_policy_components": PLANNING_POLICY_COMPONENTS,
        "planning_decision_fields": ["state", "mode", "native_result", "reason_codes"],
        "planning_policy_decisions": decisions,
        "pulse_next_matches_rest": True,
        "task_link_remediation_accepted": True,
        "paths_verified_after_restart": sorted(checked_paths),
        "board_settings_patch_and_readback": True,
        "partial_edit_preserved_other_fields": True,
        "control_board_unchanged": True,
        "rejected_flow_health_revision": stale["detail"]["code"],
        "rejected_invalid_values": ["impact_evidence_mode", "code_traceability.preflight_freshness_seconds"],
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    for name in ("baseline-openapi", "wheel", "workdir", "report"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    schemas = json.loads(args.baseline_openapi.read_bytes())["components"]["schemas"]
    python = Path(sys.executable)
    wheel = verify_installed_wheel(args.wheel, Path(__file__).resolve().parents[1], python)
    report = exercise(python, args.workdir.resolve(), schemas)
    report.update({
        "scope": "Live REST persistence and matching REST and MCP Spec planning decisions, using a fresh home outside the checkout.",
        "source_commit": args.source_commit,
        "installed_wheel": wheel,
    })
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(report['paths_verified_after_restart'])} Board Settings paths after restart")


if __name__ == "__main__":
    main()
