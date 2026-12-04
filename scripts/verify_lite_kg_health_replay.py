"""Verify the archived KG Health replay on the qualified Lite release."""

from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from lite_baseline_inventory import git
from verify_lite_file_delta import verify as verify_pinned_files
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit
from verify_lite_wheel import verify_wheel_archive


SERVICE = "src/core/services/kg_health_service.py"
TEST = "upstream/core/tests/test_kg_health.py"
PROBE = f"{TEST}::test_each_blocking_health_probe_respects_endpoint_budget"
PROBES = (
    "graph_metrics-graph_snapshot", "schema_version-graph_snapshot",
    "board_telemetry-graph_snapshot", "storage_footprint-graph_snapshot",
    "layer_counts-graph_snapshot", "discovery_telemetry-discovery_snapshot",
    "current_generation-artifact_snapshot", "cognitive_items-artifact_snapshot",
    "rebuild_source_diagnostics-artifact_snapshot", "stale_canonical_parity-parity_snapshot",
    "digest_layer_parity-parity_snapshot",
)


def blob(commit: str, path: str) -> str:
    return git("rev-parse", f"{commit}:{path}").decode().strip()


def verify_kg_health_replay(root: Path, historical: dict, changed: dict) -> None:
    replay = historical["qualified_replay"]
    release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    source = release["lite_source_commit"]

    def read(proof: dict) -> dict:
        return json.loads(verify_file(root, proof).read_bytes())

    def verify_run(label: str, selection: dict, results: dict, exit_code: int) -> Path:
        proof = replay[label]
        require(read(proof["selection"]) == {
            **selection, "original_stores_used": False, "pytest": "9.1.1", "pytest_asyncio": "1.4.0",
        }, f"KG Health replay selection differs for {label}")
        require(read(proof["terminal"]) == {"exit_code": exit_code}, f"KG Health replay exit differs for {label}")
        junit = verify_file(root, proof["junit"])
        require(observe_junit(junit) == results, f"KG Health replay outcomes differ for {label}")
        verify_file(root, proof["log"])
        verify_file(root, proof["runner"])
        return junit

    before = git("rev-parse", historical["candidate_commit"] + "^").decode().strip()
    previous_cases = [f"{PROBE}[{PROBES[0]}]", f"{PROBE}[{PROBES[-1]}]"]
    previous_junit = verify_run("before", {
        "source_commit": before,
        "selectors": previous_cases,
        "service_blob": blob(before, SERVICE),
        "test_overlay": {"source_commit": source, "path": TEST, "sha256": sha256(git("show", f"{source}:{TEST}")).hexdigest()},
    }, {junit_identity(previous_cases[0]): ["failure"], junit_identity(previous_cases[1]): ["passed"]}, 1)
    failure = ElementTree.parse(previous_junit).findtext(".//failure", "")
    require("assert mismatch_counts == [1]" in failure and "assert [] == [1]" in failure,
            "The pre-fix replay did not reach the digest mismatch assertion")

    previous_sources = historical["current_source_recheck"]
    require(all(blob(source, path) == oid for path, oid in previous_sources["source_blobs"].items()),
            "The qualified wheel source differs from the reviewed KG Health correction")
    resolved = previous_sources["resolved_standard_node"]
    other = resolved.partition("::")[0] + "::test_mismatch_does_not_override_canonical_debt"
    verify_run("focused", {
        "source_commit": source,
        "selectors": [PROBE, resolved, other],
        "test_blobs": {path: blob(source, path) for path in (TEST, resolved.partition("::")[0])},
        "marker_expression": changed["marker_expression"],
    }, {junit_identity(node): ["passed"] for node in [resolved, other, *(f"{PROBE}[{probe}]" for probe in PROBES)]}, 0)

    group = changed["runs"]["core-boundaries"]
    test_blobs = {path: changed["changed_test_files"][path]["current_test_blob"] for path in group["files"]}
    require(all(blob(source, path) == oid == blob("HEAD", path) for path, oid in test_blobs.items()),
            "The core-boundaries replay contains changed test sources")
    expected = {junit_identity(resolved): ["passed"]}
    for identity, declaration in changed["pinned_test_declarations"].items():
        if declaration["run"] == "core-boundaries":
            path, _, symbol = identity.removeprefix("test_baseline:core:").partition("#")
            prefix = "::".join(symbol.split(".")[:-1])
            for variant in declaration["variants"]:
                selector = "::".join(filter(None, (prefix, variant)))
                expected[junit_identity(f"upstream/core/{path}::{selector}")] = ["passed"]
    require(len(expected) == group["outcomes"]["passed"] + group["outcomes"]["failure"] == 56,
            "The core-boundaries inventory did not identify every replayed variant")
    verify_run("core-boundaries", {
        "source_commit": source, "selectors": group["files"], "test_blobs": test_blobs,
        "marker_expression": changed["marker_expression"],
    }, expected, 0)

    installed = read(replay["installed"]["observations"])
    wheel = release["lite_wheel"]
    require(installed["source_commit"] == source and installed["wheel"] == wheel and installed["sqlite_integrity"] == "ok"
            and installed["original_stores_used"] is False, "KG Health installed replay has incorrect provenance")
    smoke = read(historical["wheel_observations_artifact"])
    require(smoke == historical["wheel_observations"] == installed["observations"]
            and installed["health_response"]["probe_diagnostics"]["digest_layer_parity"] == smoke["digest_diagnostic"],
            "KG Health installed smoke differs from the original observations")
    with ZipFile(verify_file(root, wheel)) as archive:
        package = verify_wheel_archive(archive, root)
        record = package.pop("record_path")
        require(installed["package"] == {
            **package, "wheel_sha256": wheel["sha256"],
            "installed_member_count": sum(not entry.is_dir() and entry.filename != record for entry in archive.infolist()),
        }, "KG Health installed wheel package verification disagrees with the archive")
    server = verify_file(root, replay["installed"]["log"]).read_text(encoding="utf-8", errors="replace")
    require("Started server process" in server and "Finished server process" in server
            and "GET /api/v1/kg/health?board_id=" in server and "GET /openapi.json" in server,
            "KG Health installed replay has no matching live HTTP and shutdown diagnostics")
    verify_file(root, replay["installed"]["runner"])

    audit = read(replay["pinned_file_audit"])
    require(audit == verify_pinned_files(audit["candidate_commit"]) and audit["pinned_git_files"] == 5338
            and audit["change_matrix_git_blob"] == blob("HEAD", "CHANGE_MATRIX.csv"),
            "The archived pinned-file audit differs from the reviewed Git sources")
    for key in ("keep_files_requiring_review", "m01_files_requiring_review_beyond_namespace_rewrite",
                "modified_files_missing_without_review", "analytics_files_requiring_review", "stale_file_review_ids"):
        require(not audit[key], f"The KG Health pinned-file audit has unresolved {key}")
