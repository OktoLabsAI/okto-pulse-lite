"""Run the original Core REST test suite against bytes extracted from the Lite wheel."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZipFile

lab = Path(__file__).resolve().parent
repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
package = json.loads((repo / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
package["wheel"] = {"path": "dist/excalidraw-import/okto_pulse_lite-0.4.3-py3-none-any.whl",
                    "sha256": "c64ba34a260da3c9049276458d3a295d6c7001c4df5faccd4be188902f7b4bc5"}
wheel = Path(os.environ["REPLAY_LITE_WHEEL"])
assert sha256(wheel.read_bytes()).hexdigest() == package["wheel"]["sha256"]
stage = lab / "amendment-wheel-tree"
stage.mkdir()
source = stage / "src"
with ZipFile(wheel) as archive:
    members = [name for name in archive.namelist() if name.startswith(("core/", "pulse_lite/"))]
    archive.extractall(source, members=members)
    assert all((source / name).read_bytes() == archive.read(name) for name in members)

core_tests = repo / "upstream/core/tests"
subject = "test_bug_regression_locked_spec.py"
selected = "test_rest_confirms_bound_amendment_coverage_and_preserves_gate"
staged_tests = stage / "upstream/core/tests"
staged_tests.mkdir(parents=True)
for name in ("conftest.py", subject):
    shutil.copyfile(core_tests / name, staged_tests / name)
assert all((core_tests / name).read_bytes() == (staged_tests / name).read_bytes() for name in ("conftest.py", subject))
shutil.copyfile(repo / "pyproject.toml", stage / "pyproject.toml")
work = stage / "tmp"
work.mkdir()
tempfile.tempdir = str(work)
for key in ("DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "API_KEY",
            "PYTHONPATH", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_CORE_REPO"):
    os.environ.pop(key, None)
os.environ.update(DATA_DIR=str(work), OKTO_PULSE_DATA_HOME=str(work), KG_EMBEDDING_MODE="stub",
                  KG_CLEANUP_ENABLED="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.path[:0] = [str(source), str(Path(sys.prefix) / "Lib/site-packages"), str(core_tests)]

import pytest

os.chdir(stage)
node_id = f"upstream/core/tests/{subject}::{selected}"
result = pytest.main(["-q", node_id, "--junitxml", str(lab / "amendment-final.xml")])
paths = {}
for name in ("core", "pulse_lite", "pulse_lite.api.amendment_revisions", "core.services.main"):
    assert name in sys.modules, name
    paths[name] = Path(sys.modules[name].__file__).resolve().relative_to(source.resolve()).as_posix()
(lab / "amendment-final-package.json").write_text(json.dumps({
    "wheel": package["wheel"], "source_commit": package["source_commit"], "node_id": node_id,
    "loaded_modules": paths, "exit": int(result), "original_stores_used": False,
}, indent=2) + "\n", encoding="utf-8")
sys.exit(result)
