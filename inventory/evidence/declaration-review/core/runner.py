from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


def execute(overlay, output, selectors):
    sys.path.insert(0, str(overlay))
    sys.path.insert(1, str(Path.cwd()))
    import pytest

    class InstalledOrigins:
        def pytest_sessionfinish(self, session, exitstatus):
            packages = {}
            for name, module in sorted(sys.modules.copy().items()):
                filename = getattr(module, "__file__", None)
                if not filename or name.partition(".")[0] not in {"core", "pulse_lite"}:
                    continue
                relative = Path(filename).resolve().relative_to(overlay)
                packages[name] = relative.as_posix()
            assert {"core", "pulse_lite"} <= packages.keys(), packages.keys()
            (output / "imports.json").write_text(json.dumps(packages, indent=2) + "\n", encoding="utf-8", newline="\n")

    return pytest.main(["-p", "no:cacheprovider", "-v", "--tb=short", "--basetemp", str(output / "data/pytest"),
                        "--junitxml", str(output / "junit.xml"), *selectors], plugins=[InstalledOrigins()])


if len(sys.argv) > 1:
    raise SystemExit(execute(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))

from audit_lite_declarations import DECLARATION_REVIEW_TESTS
from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit

root = Path.cwd()
lab = Path(os.environ["PULSE_DECLARATION_LAB"]).resolve(strict=True)
source = lab / "test-source"
source.mkdir(exist_ok=True)
site = lab / "installed"
site.mkdir(exist_ok=True)
report = json.loads((root / "inventory/r5-current-declaration-review-reconciliation.json").read_bytes())
commit = report["test_source_commit"]
wheel = verify_file(root, report["wheel"])
if not (site / "pulse_lite/__init__.py").is_file():
    subprocess.run(["rtk", "proxy", "uv", "pip", "install", "--offline", "--no-deps", "--target", str(site), str(wheel)],
                   cwd=lab, check=True)
with ZipFile(wheel) as archive:
    checked = 0
    for entry in archive.infolist():
        if entry.is_dir() or entry.filename.endswith(".dist-info/RECORD"):
            continue
        assert (site / entry.filename).read_bytes() == archive.read(entry), entry.filename
        checked += 1
if not (source / "pyproject.toml").is_file():
    subprocess.run(["rtk", "proxy", "git", "archive", "--format=zip", "--output", str(lab / "test-source.zip"),
                    commit, "tests", "upstream/core/tests", "scripts", "pyproject.toml"], cwd=root, check=True)
    with ZipFile(lab / "test-source.zip") as archive:
        archive.extractall(source)
assert not (source / "src").exists()
for path, oid in report["tests"].items():
    pinned = subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=root)
    assert (source / path).read_bytes().replace(b"\r\n", b"\n") == pinned
    (source / path).write_bytes(pinned)
    assert subprocess.check_output(["git", "rev-parse", f"{commit}:{path}"], cwd=root, text=True).strip() == oid

conftest = source / "upstream/core/tests/conftest.py"
original = subprocess.check_output(
    ["git", "show", f"{commit}:upstream/core/tests/conftest.py"], cwd=root)
line = b'_CORE_SRC = Path(__file__).resolve().parents[3] / "src"'
assert original.count(line) == 1
installed = b'_CORE_SRC = Path(os.environ["PULSE_DECLARATION_INSTALLED_SITE"]).resolve(strict=True)'
overlay = original.replace(line, installed)
assert conftest.read_bytes().replace(b"\r\n", b"\n") in {original, overlay}
community_source = (
    b'        if checkout.edition == "community"\n'
    b'    ),\n'
    b'    None,\n'
    b')'
)
assert overlay.count(community_source) == 1
overlay = overlay.replace(community_source, community_source.replace(b"    None,", b"    _CORE_SRC,"))
conftest.write_bytes(overlay)
provenance = {
    "test_source_commit": commit, "wheel_source_commit": report["wheel_source_commit"],
    "wheel": report["wheel"], "installed_members_checked": checked,
    "test_blobs": report["tests"], "original_stores_used": False,
    "core_conftest_before_sha256": sha256(original).hexdigest(),
    "core_conftest_after_sha256": sha256(overlay).hexdigest(),
    "python": sys.version, "pytest": version("pytest"), "pytest_asyncio": version("pytest-asyncio"),
}
write(lab / "core-provenance.json", provenance)
write(lab / "selection.json", DECLARATION_REVIEW_TESTS)


def replay(edition, selectors):
    output = lab / "core-with-installed-community"
    data = output / "data"
    data.mkdir(parents=True)
    env = isolated_environment(data)
    env.update(PULSE_DECLARATION_INSTALLED_SITE=str(site), PYTHONPATH=str(site))
    args = [sys.executable, "-B", str(Path(__file__).resolve()), str(site), str(output), *selectors]
    with (output / "pytest.log").open("wb") as log:
        proc = subprocess.run(args, cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=600)
    write(output / "exit.json", {"exit_code": proc.returncode})
    if not (output / "junit.xml").is_file():
        raise RuntimeError(f"{edition} produced no JUnit; inspect {output / 'pytest.log'}")
    cases = observe_junit(output / "junit.xml")
    print(edition, len(cases), f"exit {proc.returncode}", flush=True)
    proc.check_returncode()
    assert len(cases) == report["runs"][edition]["passed"] and set(tuple(outcomes) for outcomes in cases.values()) == {("passed",)}


replay("core", DECLARATION_REVIEW_TESTS["core"])
