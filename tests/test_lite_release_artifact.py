"""Qualify the single-wheel payload and installed provenance without starting services."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest

from scripts.verify_lite_wheel import verify_installed_wheel, verify_wheel_archive


DIST_INFO = "okto_pulse_lite-0.4.3.dist-info"
CLI = "pulse_lite/cli.py"
RESOURCE = "pulse_lite/resources/mcp-contracts/pulse_next.input.schema.json"


@pytest.fixture
def wheel_source(tmp_path: Path) -> dict[str, bytes]:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'okto-pulse-lite'\nversion = '0.4.3'\n", encoding="utf-8",
    )
    files = {
        "core/__init__.py": b"",
        "pulse_lite/__init__.py": b"",
        CLI: b"# cli\n",
        "pulse_lite/frontend_dist/index.html": b"<title>Okto Pulse</title>",
        RESOURCE: b"{}",
    }
    for path, data in files.items():
        source = "contracts/migration/pulse_next.input.schema.json" if path == RESOURCE else f"src/{path}"
        checkout_file = tmp_path / source
        checkout_file.parent.mkdir(parents=True, exist_ok=True)
        checkout_file.write_bytes(data)
    files[f"{DIST_INFO}/METADATA"] = b"Name: okto-pulse-lite\nVersion: 0.4.3\n"
    return files


def write_wheel(
    root: Path, files: dict[str, bytes], *, wrong_record_digest: str | None = None,
) -> Path:
    wheel = root / "okto_pulse_lite-0.4.3-py3-none-any.whl"
    index = io.StringIO()
    rows = csv.writer(index)
    record = f"{DIST_INFO}/RECORD"
    with ZipFile(wheel, "w") as archive:
        for path, data in files.items():
            archive.writestr(path, data)
            digest_data = b"other content" if path == wrong_record_digest else data
            digest = base64.urlsafe_b64encode(hashlib.sha256(digest_data).digest()).rstrip(b"=")
            rows.writerow((path, f"sha256={digest.decode('ascii')}", len(data)))
        rows.writerow((record, "", ""))
        archive.writestr(record, index.getvalue())
    return wheel


def test_wheel_cannot_omit_a_packaged_contract(tmp_path, wheel_source):
    del wheel_source[RESOURCE]
    with ZipFile(write_wheel(tmp_path, wheel_source)) as archive:
        with pytest.raises(ValueError, match="membership differs from source"):
            verify_wheel_archive(archive, tmp_path)


def test_wheel_record_cannot_describe_different_bytes(tmp_path, wheel_source):
    with ZipFile(write_wheel(tmp_path, wheel_source, wrong_record_digest=CLI)) as archive:
        with pytest.raises(ValueError, match="RECORD digest or size differs"):
            verify_wheel_archive(archive, tmp_path)


def test_wheel_with_a_valid_record_must_match_its_source(tmp_path, wheel_source):
    wheel_source[CLI] += b"# archive only\n"
    with ZipFile(write_wheel(tmp_path, wheel_source)) as archive:
        with pytest.raises(ValueError, match="Wheel bytes differ from source"):
            verify_wheel_archive(archive, tmp_path)


def test_wheel_cannot_depend_on_a_separate_core(tmp_path, wheel_source):
    wheel_source[f"{DIST_INFO}/METADATA"] += b"Requires-Dist: Okto_Pulse_Core==0.4.3\n"
    with ZipFile(write_wheel(tmp_path, wheel_source)) as archive:
        with pytest.raises(ValueError, match="separate Pulse distribution"):
            verify_wheel_archive(archive, tmp_path)


def test_installed_wheel_must_match_the_qualified_archive(tmp_path, wheel_source, monkeypatch):
    wheel = write_wheel(tmp_path, wheel_source)
    venv = tmp_path / "venv"
    site = venv / "site-packages"
    for path, data in wheel_source.items():
        installed = site / path
        installed.parent.mkdir(parents=True, exist_ok=True)
        installed.write_bytes(data)

    def isolated_probe(command, **kwargs):
        assert command[1:3] == ["-I", "-c"]
        return subprocess.CompletedProcess(command, 0, json.dumps({
            "prefix": str(venv), "base_prefix": str(tmp_path / "system"),
            "site_packages": str(site), "distribution_root": str(site),
            "version": "0.4.3", "distributions": ["okto-pulse-lite"],
            "origins": {
                package: str(site / package / "__init__.py") for package in ("core", "pulse_lite")
            },
        }))

    monkeypatch.setattr(subprocess, "run", isolated_probe)
    python = venv / "bin/python"
    evidence = verify_installed_wheel(wheel, tmp_path, python)
    assert evidence["source_member_count"] == 5
    assert evidence["installed_member_count"] == 6
    (site / CLI).write_bytes(b"# installed modification\n")
    with pytest.raises(ValueError, match="Installed bytes differ from wheel"):
        verify_installed_wheel(wheel, tmp_path, python)
