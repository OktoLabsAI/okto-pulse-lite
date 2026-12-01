"""Exercise native boundary checks from installed tagged and Lite wheels."""

from hashlib import sha256
from importlib import import_module
from importlib.metadata import distributions
import json
from pathlib import Path
import sys


def write(root, relative, source):
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8", newline="\n")


def observe(report, scan_key, findings_key):
    scanned = report.evidence.get(scan_key)
    findings = report.evidence.get(findings_key, ())
    return {
        "status": report.status,
        "scanned": scanned if scanned is None or isinstance(scanned, int) else len(scanned),
        "findings": len(findings),
        "error": report.evidence.get("error"),
    }


def run(edition, site, work, tagged_core_source):
    tagged = edition == "tagged"
    core = "okto_pulse.core" if tagged else "core"
    community = "okto_pulse.community" if tagged else "pulse_lite"
    core_path = core.replace(".", "/")
    community_path = community.replace(".", "/")

    def load(module):
        package = import_module(f"{core}.application.boundary.{module}")
        assert Path(package.__file__).resolve().is_relative_to(site)
        return package

    gates = load("gates")
    graph = load("graph_runtime_surface_gate")
    scheduler = load("scheduler_control_symbol_gate")
    singleton = load("singleton_gate")
    worker = load("runtime_worker_gate")
    capstone = load("capstone_conformance")
    storage = load("storage_bypass_gate")

    def storage_result(root, *, fingerprints=False):
        report = storage.run_storage_bypass_gate(root)
        result = {"status": "passed" if report.ok else "blocking", "scanned": report.scanned_files,
                  "findings": len(report.violations), "error": None}
        if fingerprints:
            result["violation_fingerprints"] = sorted(occurrence.key() for occurrence in report.violations)
        return result

    checks = {
        "import": lambda source: observe(
            gates.ImportBoundaryGate().run(gates.ImportBoundaryGateInput(source_root=source, mode="blocking")),
            "scanned_files", "violations",
        ),
        "graph": lambda source: observe(
            graph.GraphRuntimeSurfaceGate().run(graph.GraphRuntimeSurfaceGateInput(source_root=source)),
            "scanned_files", "violations",
        ),
        "scheduler": lambda source: observe(
            scheduler.SchedulerControlSymbolGate().run(source_root=source), "scanned_files", "offenders",
        ),
        "singleton": lambda source: observe(
            singleton.AntiSingletonGate().run(singleton.AntiSingletonGateInput(source_root=source)),
            "scanned_file_count", "new_singletons",
        ),
        "worker": lambda source: observe(
            worker.RuntimeWorkerBoundaryGate().run(source_root=source, community_source_root=source),
            "scanned_files", "offenders",
        ),
        "storage": lambda source: storage_result(None, fingerprints=True) if source == site else storage_result(source / core_path),
    }
    installed = {
        name: check(tagged_core_source if tagged and name == "import" else site)
        for name, check in checks.items()
    }
    examples = {
        "import": (f"{core_path}/domain/probe.py", f"import {community}\n"),
        "graph": (f"{core_path}/domain/probe.py", "import kuzu\n"),
        "scheduler": (f"{core_path}/domain/probe.py", f"class {scheduler.FORBIDDEN_SCHEDULER_CONCRETE}:\n    pass\n"),
        "singleton": (f"{core_path}/domain/probe.py", "_probe = None\n\ndef set_value(value):\n    global _probe\n    _probe = value\n"),
        "worker": (f"{community_path}/main.py", "from fake_workers import OutboxWorker\n"),
        "storage": (f"{core_path}/api/probe.py", "def load():\n    return open('fixture.txt').read()\n"),
    }
    fixtures = {}
    for name, check in checks.items():
        relative, violation = examples[name]
        clean, invalid = work / name / "valid", work / name / "invalid"
        write(clean, relative, "value = 1\n")
        write(invalid, relative, violation)
        fixtures[name] = {"valid": check(clean), "invalid": check(invalid)}

    integration = capstone.audit_capstone_integration_gates(core_source_root=site, community_source_root=site)
    return {
        "edition": edition,
        "distributions": {
            dist.metadata["Name"]: dist.version for dist in distributions(path=[str(site)])
        },
        "installed_gates": installed,
        "fixture_gates": fixtures,
        "capstone_integration": {row.gate_id: {"ok": row.ok, "detail": row.detail} for row in integration.results},
        "installed_source_sha256": {
            path.relative_to(site).as_posix(): sha256(path.read_bytes()).hexdigest()
            for directory in (site / core_path / "application" / "boundary", site / community_path)
            for path in sorted(directory.glob("*.py"))
        },
    }


if __name__ == "__main__":
    edition, site, fixtures, output, tagged_core_source = sys.argv[1:]
    assert edition in {"tagged", "lite"}
    value = run(edition, Path(site).resolve(), Path(fixtures).resolve(), Path(tagged_core_source).resolve())
    Path(output).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
