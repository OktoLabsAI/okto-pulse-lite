"""Verify packaged boundary changes authorized by monorepo distribution."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from lite_baseline_inventory import BASELINES, tree_files
from verify_lite_file_delta import read_blobs, verify as audit_pinned_files
from verify_lite_standard_followups import require


REPORT = "inventory/r5-distribution-boundary-deltas.json"
EVIDENCE = "inventory/evidence/distribution-boundaries"
REFERENCE = "inventory/r5-f16-readme-wheel-verification.json"
WRAPPER = "scripts/build-community-release.sh"
INSTALLED = "inventory/evidence/current-rest-gaps"
REVIEWS = {
    WRAPPER: "Forward the resolved output directory to the single Lite build entrypoint and preserve its exit status.",
    "src/pulse_lite/adapters/core_import_boundary.py": "Resolve the Community package under either repository layout before auditing private Core imports.",
    "src/pulse_lite/saas_closure.py": "Resolve the owning monorepo and accept the unified wheel in the existing CLI and report API.",
    "adapter_provenance.py": "Audit the same Community adapter references after resolving the relocated package.",
    "capstone_conformance.py": "Resolve tagged and Lite package roots before applying the existing integration gates.",
    "conformance_matrix.py": "Select the owning package in the lock and record blocking diagnostics for unclassified Core modules.",
    "core_settings_defaults_gate.py": "Locate the Core configuration relative to the resolved package and preserve the settings checks.",
    "dependency_conformance.py": "Audit the owned dependencies across the merged manifest, lock and wheel and identify mismatched metadata.",
    "gates.py": "Scan the relocated Core, report incomplete scans and qualify the unified wheel's package paths and resource manifest.",
    "graph_runtime_surface_gate.py": "Resolve the relocated Core while retaining stable finding paths and rejecting an empty scan.",
    "layer_resolver.py": "Classify equivalent Core files and dotted imports under the tagged or Lite namespaces.",
    "runtime_worker_gate.py": "Check the tagged entrypoint and both Lite app entrypoints with the same worker boundary.",
    "saas_closure_report.py": "Resolve both source owners and report their dependency ownership for the unified wheel.",
    "scheduler_control_symbol_gate.py": "Resolve the relocated Core while retaining the scheduler symbol and stable finding paths.",
    "singleton_gate.py": "Resolve either Core namespace and reject incomplete scans while retaining the singleton ledger.",
    "storage_bypass_gate.py": "Resolve the relocated Core scan roots and preserve occurrence fingerprints.",
}
FIXTURES = {"graph", "import", "scheduler", "singleton", "storage", "worker"}
WRAPPER_EXPECTED = {
    "default": {"forwarded_arguments": ["--out-dir", "dist"], "exit": 0},
    "relative_path_with_spaces": {"forwarded_arguments": ["--out-dir", "release output"], "exit": 0},
    "absolute_path_and_failure": {"forwarded_arguments": ["--out-dir", "release absolute"], "exit": 17},
}


def read_json(root, path):
    return json.loads((root / path).read_bytes())


def evidence_text(root, proof, expected):
    require(proof["path"] == expected, "Unexpected distribution boundary evidence path")
    text = (root / expected).read_text(encoding="utf-8")
    require(sha256(text.encode()).hexdigest() == proof["sha256_lf"], f"Distribution evidence changed: {expected}")
    return text


def source_rows(candidate):
    deltas = []
    audit_pinned_files(candidate, file_deltas=deltas)
    selected = [
        row for row in deltas if row["authority"] == "M01/R07" and row["matching_file_review"] == "false"
        and not row["candidate_path"].startswith(("tests/", "upstream/core/tests/"))
    ]
    blobs = read_blobs({row[key] for row in selected for key in ("baseline_blob", "candidate_blob")})
    rows = {}
    for row in selected:
        original = row["id"].split(":", 2)[2]
        candidate_path = row["candidate_path"]
        replay = candidate_path if candidate_path in REVIEWS else Path(candidate_path).name
        require(replay in REVIEWS and row["baseline_mode"] == row["candidate_mode"],
                f"The distribution source delta needs a review: {candidate_path}")
        record = {
            "matrix_id": row["id"],
            "baseline_path": original,
            "baseline_blob": row["baseline_blob"],
            "candidate_blob": row["candidate_blob"],
            "review": REVIEWS[replay],
        }
        if candidate_path != WRAPPER:
            for edition, key in (("tagged", "baseline_blob"), ("lite", "candidate_blob")):
                content = blobs[row[key]]
                require(b"\r" not in content, f"Unexpected Git source line endings: {candidate_path}")
                record[f"{edition}_git_lf_sha256"] = sha256(content).hexdigest()
                record[f"{edition}_crlf_sha256"] = sha256(content.replace(b"\n", b"\r\n")).hexdigest()
        rows[candidate_path] = record
    require({path if path in REVIEWS else Path(path).name for path in rows} == REVIEWS.keys(),
            "Incomplete file review for the distribution source changes")
    return rows


def probe_release_wrapper(source, bash):
    with TemporaryDirectory(prefix="release wrapper ") as scratch:
        work = Path(scratch)
        scripts = work / "release root" / "scripts"
        scripts.mkdir(parents=True)
        cwd = work / "caller root"
        cwd.mkdir()
        wrapper = scripts / "build-community-release.sh"
        wrapper.write_bytes(source)
        (scripts.parent / "build.sh").write_text(
            'printf "%s\\n" "$@"\nexit "${STUB_EXIT:-0}"\n', encoding="utf-8", newline="\n",
        )
        subprocess.run([bash, "-n", wrapper.as_posix()], check=True)
        absolute = work / "release absolute"
        results = {}
        for case, args, output, exit_code in (
            ("default", [], cwd / "dist", 0),
            ("relative_path_with_spaces", ["release output"], cwd / "release output", 0),
            ("absolute_path_and_failure", [absolute.as_posix()], absolute, 17),
        ):
            completed = subprocess.run(
                [bash, wrapper.as_posix(), *args], cwd=cwd, env={**os.environ, "STUB_EXIT": str(exit_code)},
                capture_output=True, check=False, text=True,
            )
            require(completed.returncode == exit_code and completed.stdout.splitlines() == ["--out-dir", output.as_posix()],
                    f"Release wrapper changed the destination or build exit status: {case}")
            results[case] = {"forwarded_arguments": ["--out-dir", output.name], "exit": completed.returncode}
        return results


def distribution_wheels(root):
    tagged = read_json(root, f"{INSTALLED}/baseline-installed.json")
    lite = read_json(root, f"{INSTALLED}/lite-installed.json")
    require(tagged["original_stores_used"] is False and lite["name"] == "okto-pulse-lite" and lite["version"] == "0.4.3",
            "The installed boundary evidence uses a different release")
    return {
        "tagged": {package["wheel"]: package["sha256"] for package in tagged["packages"]},
        "lite": {"okto_pulse_lite-0.4.3-py3-none-any.whl": lite["wheel_sha256"]},
    }


def verify_installed_boundaries(root, runtime):
    outcomes = {}
    inventories = {"tagged": {"okto-pulse": "0.4.3", "okto-pulse-core": "0.4.3"},
                   "lite": {"okto-pulse-lite": "0.4.3"}}
    require(runtime.keys() == inventories.keys(), "The installed boundary replay requires both packages")
    for edition, proof in runtime.items():
        outcomes[edition] = json.loads(evidence_text(root, proof, f"{EVIDENCE}/{edition}.json"))
        row = outcomes[edition]
        require(row["edition"] == edition and row["distributions"] == inventories[edition],
                f"The {edition} boundary checks used the wrong installation")
        require(row["fixture_gates"].keys() == row["installed_gates"].keys() == FIXTURES,
                f"The {edition} boundary replay omitted a gate")
        for gate, probes in row["fixture_gates"].items():
            valid, invalid = probes["valid"], probes["invalid"]
            require(valid["status"] == "passed" and valid["findings"] == 0
                    and invalid["status"] == "blocking" and invalid["findings"] > 0
                    and valid["scanned"] == invalid["scanned"] == (None if (edition, gate) == ("tagged", "singleton") else 1),
                    f"The {edition} installed gate did not distinguish fixture validity: {gate}")
        require(all(row["installed_gates"][gate]["status"] == "passed" and row["installed_gates"][gate]["scanned"] > 0
                    for gate in ("graph", "import", "scheduler", "worker")), f"The installed {edition} scan failed")
    tagged = outcomes["tagged"]
    lite = outcomes["lite"]
    require(tagged["installed_gates"]["singleton"]["status"] == lite["installed_gates"]["singleton"]["status"] == "passed"
            and tagged["installed_gates"]["singleton"]["scanned"] is None and lite["installed_gates"]["singleton"]["scanned"] > 0,
            "The installed Core singleton scans disagree")
    tagged_storage, lite_storage = (row["installed_gates"]["storage"] for row in (tagged, lite))
    require(tagged_storage["status"] == lite_storage["status"] == "blocking"
            and tagged_storage["violation_fingerprints"] == lite_storage["violation_fingerprints"]
            and len(set(lite_storage["violation_fingerprints"])) == tagged_storage["findings"] == lite_storage["findings"],
            "The packaged storage-bypass findings differ")
    require(lite["capstone_integration"] == tagged["capstone_integration"]
            and len(lite["capstone_integration"]) == 9 and all(row["ok"] for row in lite["capstone_integration"].values()),
            "Installed Core capstone integration gates differ")
    return outcomes


def verify_distribution_boundaries(root, matrix):
    report = read_json(root, REPORT)
    product = read_json(root, REFERENCE)
    candidate = report["product_source"]
    require(candidate == product["product_source_commit"] and product["original_stores_used"] is False
            and report["baseline_commits"] == {
        edition: pin[1] for edition, pin in BASELINES.items()
    } and report["wheels"] == distribution_wheels(root), "Distribution boundary review uses another release")
    sources = source_rows(candidate)
    require(sources == report["source_files"], "The distribution boundary source deltas changed")
    head = tree_files("HEAD")
    for path, row in sources.items():
        require(head[path][1] == row["candidate_blob"] and matrix[row["matrix_id"]]["authority"] == "M01/R07"
                and matrix[row["matrix_id"]]["disposition"] == "MODIFY", f"Unreviewed distribution source: {path}")
    evidence_text(root, report["runner"], f"{EVIDENCE}/installed-boundaries.py")
    outcomes = verify_installed_boundaries(root, report["native_runs"])
    require(report["release_wrapper"] == WRAPPER_EXPECTED, "Release wrapper observations differ")

    packaged_pairs = set(sources) - {WRAPPER}
    require(report["packaged_files"].keys() == packaged_pairs, "The distribution wheel comparison omitted a module")
    crlf = 0
    for path, proof in report["packaged_files"].items():
        row = sources[path]
        for edition, member in (("tagged", row["baseline_path"].removeprefix("src/")), ("lite", path.removeprefix("src/"))):
            digest = proof[edition]
            matches = {row[f"{edition}_git_lf_sha256"], row[f"{edition}_crlf_sha256"]}
            require(digest in matches, f"Packaged distribution source differs: {edition} {path}")
            runtime_digest = outcomes[edition]["installed_source_sha256"][member]
            require(digest == runtime_digest, f"Runtime used another packaged source: {edition} {path}")
            crlf += digest != row[f"{edition}_git_lf_sha256"]
    return {
        "reviewed_files": len(sources),
        "paired_packaged_modules": len(packaged_pairs),
        "packaged_line_ending_differences": crlf,
        "paired_positive_and_negative_gates": len(FIXTURES),
        "matching_capstone_integration_gates": len(outcomes["lite"]["capstone_integration"]),
        "matching_inherited_storage_findings": outcomes["lite"]["installed_gates"]["storage"]["findings"],
        "release_wrapper_cases": len(WRAPPER_EXPECTED),
    }
