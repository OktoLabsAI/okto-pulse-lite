"""Replay the 14 named planning gate checks against the installed Lite package."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

root, target, wheel = map(Path, sys.argv[1:4])
edition = sys.argv[4]
sys.path.insert(0, str(root / "scripts"))
from lite_baseline_inventory import git
from lite_gate_source_inventory import PLANNING_TESTS
from replay_lite_gate_matrix import CORE_ORIGIN, INSTALLED_ORIGIN, COMMUNITY_ORIGIN, INSTALLED_COMMUNITY
from verify_lite_wheel import verify_installed_wheel

pin = "0c832d0fd1a48aec416eb844da0937e7380c94df"
assert not git("diff", "--name-only", pin, "--", "src", "tests", "upstream/core/tests", "pyproject.toml")
target.mkdir()
data = target / "data"
data.mkdir()
installed = verify_installed_wheel(wheel, root, Path(sys.executable))
tests = sorted({identity.removeprefix(f"test_baseline:{edition}:") for identity, _ in PLANNING_TESTS.values()
                if identity.startswith(f"test_baseline:{edition}:")})
selectors = [("upstream/core/" if edition == "core" else "") + test.replace("#", "::", 1) for test in tests]
(target / "installation.json").write_text(json.dumps(installed, indent=2) + "\n", encoding="utf-8", newline="\n")
(target / "selection.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")
with ZipFile(BytesIO(git("archive", "--format=zip", pin, "pyproject.toml",
                         "upstream/core/tests" if edition == "core" else "tests"))) as archive:
    archive.extractall(target)
if edition == "core":
    fixture = target / "upstream/core/tests/conftest.py"
    original = fixture.read_text(encoding="utf-8")
    assert original.count(CORE_ORIGIN) == original.count(COMMUNITY_ORIGIN) == 1
    core_fixture = original.replace(CORE_ORIGIN, INSTALLED_ORIGIN).replace(COMMUNITY_ORIGIN, INSTALLED_COMMUNITY)
    start = core_fixture.index("_COMMUNITY_SRC = next(")
    end = core_fixture.index("\n\n# ", start)
    fixture.write_text(core_fixture[:start] + "_COMMUNITY_SRC = _CORE_SRC" + core_fixture[end:],
                       encoding="utf-8", newline="\n")
env = {key: value for key, value in os.environ.items() if key.upper() not in {
    "API_KEY", "APPDATA", "DATABASE_URL", "DATA_DIR", "HOME", "KG_BASE_DIR", "LOCALAPPDATA", "METRICS_DIR",
    "OKTO_PULSE_API_KEY", "OKTO_PULSE_COMMUNITY_REPO", "OKTO_PULSE_CORE_REPO", "OKTO_PULSE_CREDENTIALS",
    "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME", "PYTHONHOME", "PYTHONPATH", "PYTEST_ADDOPTS",
    "PYTEST_PLUGINS", "UPLOAD_DIR", "USERPROFILE", "VIRTUAL_ENV", "XDG_CACHE_HOME", "XDG_CONFIG_HOME",
    "XDG_DATA_HOME", "XDG_STATE_HOME",
}}
env.update(APPDATA=str(data), LOCALAPPDATA=str(data), USERPROFILE=str(data), HOME=str(data),
           TEMP=str(data), TMP=str(data), TMPDIR=str(data), DATA_DIR=str(data), OKTO_PULSE_DATA_HOME=str(data),
           KG_BASE_DIR=str(data), KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
           DATABASE_URL=f"sqlite+aiosqlite:///{data.as_posix()}/pulse-test.db", HF_HUB_OFFLINE="1",
           TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8")
test = """
import importlib
import sys
from pathlib import Path
import pytest
for package in ("core", "pulse_lite"):
    module = importlib.import_module(package)
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), module.__file__
result = pytest.main(sys.argv[1:])
for package, module in list(sys.modules.items()):
    if package.startswith(("core.", "pulse_lite.")) and getattr(module, "__file__", None) is not None:
        assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), module.__file__
sys.exit(result)
"""
with (target / "pytest.log").open("wb") as log:
    result = subprocess.run([sys.executable, "-B", "-c", test, "-q", "--tb=short", "--junitxml=junit.xml", *selectors],
                            cwd=target, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=420)
(target / "exit.txt").write_text(str(result.returncode) + "\n", encoding="ascii", newline="\n")
print(edition, "pytest", result.returncode)
raise SystemExit(result.returncode)


