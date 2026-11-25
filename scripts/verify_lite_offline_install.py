"""Verify a fresh unified Lite install using only a prepared runtime wheelhouse."""

from __future__ import annotations

import argparse
from configparser import ConfigParser
from email.parser import BytesParser
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
WHEEL = "okto_pulse_lite-0.4.3-py3-none-any.whl"
CORE_MEMBERS = (
    "core/application/boundary/__init__.py",
    "core/application/boundary/dependency_conformance.py",
    "core/application/boundary/dependency_ledger.py",
    "core/composition.py",
    "core/ports/relational_runtime.py",
    "core/ports/schema_lifecycle.py",
    "core/mcp/server.py",
)
COMMUNITY_MEMBERS = (
    "pulse_lite/cli.py",
    "pulse_lite/main.py",
    "pulse_lite/seed.py",
    "pulse_lite/adapters/composition.py",
)
INSTALLED_PROBE = """
import importlib.metadata as metadata
import importlib.util as util
import json
from pathlib import Path
import sys

class WithoutLiteRuntime:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "pulse_lite" or fullname.startswith("pulse_lite."):
            raise ModuleNotFoundError(f"Unavailable during the Core import probe: {fullname}", name=fullname)

guard = WithoutLiteRuntime()
sys.meta_path.insert(0, guard)
from core.application.boundary.dependency_conformance import audit_dependency_conformance
from core import composition
from core.ports import relational_runtime, schema_lifecycle
from core.mcp.server import build_mcp_asgi_app
sys.meta_path.remove(guard)
assert "pulse_lite" not in sys.modules
import pulse_lite

prefix = Path(sys.prefix).resolve()
assert sys.flags.isolated and prefix != Path(sys.base_prefix).resolve()
for module in (composition, relational_runtime, schema_lifecycle, pulse_lite):
    assert Path(module.__file__).resolve().is_relative_to(prefix), module.__file__

dist = metadata.distribution("okto-pulse-lite")
assert dist.version == "0.4.3"
assert util.find_spec("asyncpg") is None
for removed in ("okto-pulse-core", "okto-pulse", "asyncpg"):
    try:
        metadata.distribution(removed)
    except metadata.PackageNotFoundError:
        continue
    raise AssertionError(f"Unexpected installed distribution: {removed}")

source, valid_wheel, tampered = map(Path, sys.argv[1:])
good = audit_dependency_conformance(repo_root=source, wheel_metadata_path=valid_wheel)
assert good.ok, [row.as_dict() for row in good.violations]
assert "wheel" in good.surfaces_audited and "asyncpg" in good.removed_dependencies
assert not any(row.surface == "wheel" and row.token == "asyncpg" for row in good.findings)
bad = audit_dependency_conformance(repo_root=source, wheel_metadata_path=tampered)
breaches = [row.as_dict() for row in bad.violations if row.surface == "wheel"
            and row.token == "asyncpg" and row.diagnostic_code == "removed_dependency_present"]
assert not bad.ok and breaches and all(row["severity"] == "blocking" for row in breaches)
assert not any(row.diagnostic_code == "stale_removed_in_wheel" for row in bad.warnings)
print(json.dumps({
    "version": dist.version, "isolated_python": sys.executable,
    "core_imports_without_lite_runtime": True,
    "runtime_versions": {name: metadata.version(name) for name in
                         ("sentence-transformers", "transformers", "torch", "huggingface-hub")},
    "wheel_audited": good.ok, "tampered_wheel_violations": breaches,
}))
"""


def reference(path: Path) -> dict:
    with path.open("rb") as stream:
        return {"path": path.as_posix(), "sha256": file_digest(stream, "sha256").hexdigest()}


def verify(wheel: Path, wheelhouse: Path, output: Path, source: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "DATABASE_URL", "DATA_DIR",
                 "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "API_KEY"):
        env.pop(name, None)
    env["UV_PYTHON_DOWNLOADS"] = "never"
    commands = {}

    def run(label, *argv):
        log = output / f"{label}.log"
        with log.open("wb") as stream:
            status = subprocess.run(
                argv, cwd=output, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=600,
            ).returncode
        commands[label] = {"argv": argv, "exit_code": status, "log": reference(log)}
        if status:
            raise SystemExit(f"{label} exited {status}. See {log}")
        return log

    with ZipFile(wheel) as archive:
        names = set(archive.namelist())
        metadata_path, = (name for name in names if name.endswith(".dist-info/METADATA"))
        data = archive.read(metadata_path)
        entrypoints = ConfigParser()
        entrypoints.read_string(archive.read(metadata_path.replace("METADATA", "entry_points.txt")).decode())
    metadata = BytesParser().parsebytes(data)
    direct = {
        re.match(r"[a-zA-Z0-9_.-]+", req)[0].lower().replace("_", "-")
        for req in metadata.get_all("Requires-Dist", ())
    }
    assert metadata["Name"] == "okto-pulse-lite" and metadata["Version"] == "0.4.3"
    assert direct and not {"okto-pulse", "okto-pulse-core", "asyncpg"} & direct
    assert entrypoints["console_scripts"]["pulse-lite"] == "pulse_lite.cli:main"
    assert set(CORE_MEMBERS + COMMUNITY_MEMBERS) <= names
    counts = {
        prefix: sum(n.startswith(prefix) and n.endswith(".py") for n in names)
        for prefix in ("core/application/boundary/", "pulse_lite/adapters/")
    }
    assert all(count >= 10 for count in counts.values())
    tampered = output / "tampered-metadata"
    tampered.mkdir()
    lines = data.decode().splitlines()
    lines.insert(lines.index(""), "Requires-Dist: asyncpg>=0.29")
    (tampered / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")
    lock = output / "runtime.txt"
    run("locked-export", "uv", "--offline", "--no-cache", "export", "--project", str(source),
        "--locked", "--no-dev", "--no-emit-project", "--format", "requirements-txt", "--output-file", str(lock))

    venv = output / "venv"
    run("venv", "uv", "--offline", "--no-cache", "venv", "--python", sys.executable, str(venv))
    bin_dir, extension = ("Scripts", ".exe") if os.name == "nt" else ("bin", "")
    python = venv / bin_dir / ("python" + extension)
    console = venv / bin_dir / ("pulse-lite" + extension)
    offline = ("uv", "--offline", "--no-cache", "pip")
    run("runtime-offline", *offline, "sync", "--no-index", "--find-links", str(wheelhouse),
        "--require-hashes", "--python", str(python), str(lock))
    run("lite-offline", *offline, "install", "--no-index", "--no-deps", "--python", str(python), str(wheel))
    run("pip-check", *offline, "check", "--python", str(python))
    probe = run("installed-probe", str(python), "-I", "-c", INSTALLED_PROBE, str(source), str(wheel), str(tampered))
    help_log = run("console-help", str(console), "--help")
    help_text = help_log.read_text(encoding="utf-8", errors="replace")
    for command in ("init", "serve", "status", "storage"):
        assert re.search(rf"\b{command}\b", help_text), command
    assert not re.search(r"\breset\b", help_text)
    smoke = run("installed-smoke", sys.executable, "-B", str(ROOT / "scripts/smoke_lite_wheel.py"),
                "--source-root", str(source), "--python", str(python), "--wheel", str(wheel),
                "--workdir", str(output / "smoke"), "--startup-timeout", "240")
    return {
        "wheel": reference(wheel), "runtime_lock": reference(lock),
        "wheelhouse": [reference(path) for path in sorted(wheelhouse.glob("*.whl"))],
        "source_root": source.as_posix(), "required_members": sorted(CORE_MEMBERS + COMMUNITY_MEMBERS),
        "module_counts": counts, "requirements": sorted(direct),
        "installed": json.loads(probe.read_bytes()), "smoke": json.loads(smoke.read_bytes()),
        "commands": commands,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    wheelhouse = args.wheelhouse.resolve(strict=True)
    if wheel.name != WHEEL or not wheelhouse.is_dir() or not any(wheelhouse.glob("*.whl")):
        parser.error("Provide the Lite release wheel and a prepared runtime wheelhouse")
    output = args.output_dir.resolve()
    result = verify(wheel, wheelhouse, output, args.source_root.resolve(strict=True))
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Offline install and runtime smoke passed. See {output / 'result.json'}")


if __name__ == "__main__":
    main()
