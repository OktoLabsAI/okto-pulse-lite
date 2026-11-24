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
            wait_for_api(process, opener, origin, log, 120)

            def call(method: str, path: str, payload=None, *, expect=200):
                data = None if payload is None else json.dumps(payload).encode("utf-8")
                request = Request(origin + "/api/v1" + path, data, {"Content-Type": "application/json"}, method=method)
                try:
                    with opener.open(request, timeout=30) as response:
                        assert response.status == expect, (method, path, response.status, expect)
                        return json.load(response)
                except HTTPError as exc:
                    body = json.load(exc)
                    assert exc.code == expect, (method, path, exc.code, expect, body)
                    return body

            yield call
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
    with serve(python, directory, 1) as api:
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
    with serve(python, directory, 2) as api:
        assert api("GET", path)["settings"] == expected
        assert api("GET", control_path)["settings"] == control_settings
        assert api("GET", flow_path) == {"board_id": primary["id"], "settings": expected["analytics"]["flow_health"]}
    return {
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
        "scope": "Live REST persistence and validation for Board Settings, using a fresh home outside the checkout.",
        "source_commit": args.source_commit,
        "installed_wheel": wheel,
    })
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(report['paths_verified_after_restart'])} Board Settings paths after restart")


if __name__ == "__main__":
    main()
