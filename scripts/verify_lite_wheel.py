"""Verify the R5 package contents before starting the installed product."""

from __future__ import annotations

import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tomllib
from zipfile import ZipFile


LEGACY_DISTRIBUTIONS = {"okto-pulse", "okto-pulse-core"}
INSTALLED_ORIGINS = """
from importlib import metadata, util
import json
import sys
import sysconfig

distribution = metadata.distribution("okto-pulse-lite")
print(json.dumps({
    "prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "site_packages": sysconfig.get_path("purelib"),
    "version": distribution.version,
    "distribution_root": str(distribution.locate_file("")),
    "distributions": [item.metadata["Name"] for item in metadata.distributions()],
    "origins": {
        name: spec.origin if (spec := util.find_spec(name)) else None
        for name in ("core", "pulse_lite")
    },
}))
"""


def distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def source_payload(root: Path) -> dict[str, Path]:
    payload = {}
    for source, prefix in (
        ("src/core", "core"),
        ("src/pulse_lite", "pulse_lite"),
        ("contracts/migration", "pulse_lite/resources/mcp-contracts"),
    ):
        directory = root / source
        if not directory.is_dir():
            raise ValueError(f"Missing wheel source directory: {source}")
        for path in directory.rglob("*"):
            relative = path.relative_to(directory)
            if path.is_file() and path.suffix != ".pyc" and "__pycache__" not in relative.parts:
                payload[f"{prefix}/{relative.as_posix()}"] = path
    return payload


def verify_wheel_archive(archive: ZipFile, root: Path) -> dict:
    with (root / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    name, version = "okto-pulse-lite", project["version"]
    metadata_prefix = f"{name.replace('-', '_')}-{version}.dist-info/"
    record_path = metadata_prefix + "RECORD"
    metadata_path = metadata_prefix + "METADATA"
    entries = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
    if len(set(entries)) != len(entries):
        raise ValueError("Wheel contains duplicate entries")
    payload = source_payload(root)
    expected = set(payload)
    observed = {path for path in entries if not path.startswith(metadata_prefix)}
    if observed != expected:
        raise ValueError(
            f"Wheel payload membership differs from source. Missing: {sorted(expected - observed)}. "
            f"Unexpected: {sorted(observed - expected)}"
        )
    if any(
        part in {"", ".", ".."} or "\\" in part or ":" in part
        for path in entries for part in path.split("/")
    ):
        raise ValueError("Wheel contains an invalid archive path")

    metadata = BytesParser().parsebytes(archive.read(metadata_path))
    if (metadata["Name"], metadata["Version"]) != (name, version):
        raise ValueError(f"Unexpected wheel metadata identity: {metadata['Name']} {metadata['Version']}")
    for requirement in metadata.get_all("Requires-Dist", []):
        dependency = re.split(r"[^\w.-]", requirement, maxsplit=1)[0]
        if distribution_name(dependency) in LEGACY_DISTRIBUTIONS:
            raise ValueError(f"Wheel requires a separate Pulse distribution: {requirement}")
    record = {}
    for path, digest, size in csv.reader(io.StringIO(archive.read(record_path).decode("utf-8"))):
        if path in record:
            raise ValueError(f"Duplicate wheel RECORD entry: {path}")
        record[path] = (digest, size)
    if set(record) != set(entries) or record[record_path] != ("", ""):
        raise ValueError("Wheel RECORD membership differs from the archive")

    aggregate = hashlib.sha256()
    for path in sorted(entries):
        if path == record_path:
            continue
        data = archive.read(path)
        digest = hashlib.sha256(data)
        encoded = base64.urlsafe_b64encode(digest.digest()).decode("ascii").rstrip("=")
        if record[path] != (f"sha256={encoded}", str(len(data))):
            raise ValueError(f"Wheel RECORD digest or size differs: {path}")
        if path in payload:
            if data != payload[path].read_bytes():
                raise ValueError(f"Wheel bytes differ from source: {path}")
            aggregate.update(f"{path}\0{digest.hexdigest()}\n".encode("utf-8"))
    return {
        "name": name,
        "version": version,
        "source_member_count": len(payload),
        "payload_sha256": aggregate.hexdigest(),
        "record_path": record_path,
    }


def verify_installed_wheel(wheel: Path, root: Path, python: Path) -> dict:
    with ZipFile(wheel) as archive:
        report = verify_wheel_archive(archive, root)
        probe = subprocess.run(
            [str(python), "-I", "-c", INSTALLED_ORIGINS],
            cwd=python.parent, check=True, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        installed = json.loads(probe.stdout)
        prefix = Path(installed["prefix"]).resolve()
        site = Path(installed["site_packages"]).resolve()
        if prefix == Path(installed["base_prefix"]).resolve() or not site.is_relative_to(prefix):
            raise ValueError("Expected an isolated virtual environment for the installed wheel")
        if Path(installed["distribution_root"]).resolve() != site or installed["version"] != report["version"]:
            raise ValueError("Installed Lite distribution has an unexpected origin or version")
        distributions = {distribution_name(name) for name in installed["distributions"] if name}
        if distributions & LEGACY_DISTRIBUTIONS:
            raise ValueError("Virtual environment has a separate Pulse distribution installed")
        for package, origin in installed["origins"].items():
            if not origin or Path(origin).resolve() != site / package / "__init__.py":
                raise ValueError(f"Installed {package} package has an unexpected origin: {origin}")
        record = report.pop("record_path")
        checked = 0
        for entry in archive.infolist():
            path = entry.filename
            if entry.is_dir() or path == record:
                continue
            candidate = site / path
            if not candidate.resolve().is_relative_to(site):
                raise ValueError(f"Installed wheel member resolves outside site-packages: {path}")
            if not candidate.is_file() or candidate.read_bytes() != archive.read(path):
                raise ValueError(f"Installed bytes differ from wheel: {path}")
            checked += 1
    with wheel.open("rb") as stream:
        report["wheel_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    report["installed_member_count"] = checked
    return report
