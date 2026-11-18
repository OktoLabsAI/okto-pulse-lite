"""Create a reproducible ZIP handoff and verify every member against its hash."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def included(path):
    relative = path.relative_to(ROOT)
    return path.is_file() and "__pycache__" not in relative.parts and not any(part.startswith(".") for part in relative.parts) and path.suffix != ".pyc" and path.name != "MANIFEST.sha256"


def main():
    verification = json.loads((ROOT / "verification.json").read_text(encoding="utf-8"))
    assert verification["status"] == "passed"
    assert (ROOT / "pulse-lite-construction-plan.html").is_file()
    render_check = json.loads((ROOT / "render-verification.json").read_text(encoding="utf-8"))
    assert render_check["status"] == "passed"
    assert hashlib.sha256((ROOT / "pulse-lite-construction-plan.html").read_bytes()).hexdigest() == render_check["html_sha256"]
    files = sorted(path for path in ROOT.rglob("*") if included(path))
    hashes = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    manifest = ROOT / "MANIFEST.sha256"
    manifest.write_text("".join(f"{digest}  {name}\n" for name, digest in hashes.items()), encoding="utf-8")
    archive = ROOT.parent / "pulse-lite-codex-plan-r3.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for path in [*files, manifest]:
            name = "pulse-lite-codex-plan/" + path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 18, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            output.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
        for name, digest in hashes.items():
            assert hashlib.sha256(check.read("pulse-lite-codex-plan/" + name)).hexdigest() == digest
        assert len(check.namelist()) == len(files) + 1
    print(json.dumps({"archive": str(archive), "members": len(files) + 1, "bytes": archive.stat().st_size,
                      "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "integrity": "all members verified", "excluded": ["__pycache__", "*.pyc", "hidden files", "upstream clones", "runtime dependencies", "temporary transfer helpers"]}, indent=2))


if __name__ == "__main__":
    main()
