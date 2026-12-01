"""Run the current package's scope and amendment route integration cases."""
import importlib
import json
import os
from pathlib import Path
import sys

lab = Path(__file__).resolve().parent
repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
package = json.loads((repo / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
package["wheel"] = {"path": "dist/excalidraw-import/okto_pulse_lite-0.4.3-py3-none-any.whl",
                    "sha256": "c64ba34a260da3c9049276458d3a295d6c7001c4df5faccd4be188902f7b4bc5"}
installed = Path(sys.prefix) / "Lib/site-packages"
deps = Path(sys.prefix) / "Lib/site-packages"
tests = {
    "progress": "tests/test_lite_mcp_progress.py::test_report_commits_the_same_guide_as_next_and_preserves_scope",
    "amendment": "upstream/core/tests/test_bug_regression_locked_spec.py::test_rest_confirms_bound_amendment_coverage_and_preserves_gate",
}
kind = sys.argv[1]
data = lab / f"python-{kind}"
data.mkdir(exist_ok=True)
for key in ("DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "API_KEY",
            "PYTHONPATH", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_CORE_REPO"):
    os.environ.pop(key, None)
os.environ.update(DATA_DIR=str(data), OKTO_PULSE_DATA_HOME=str(data), KG_EMBEDDING_MODE="stub",
                  KG_CLEANUP_ENABLED="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.path[:0] = [str(installed), str(deps), str(repo / "tests"), str(repo / "upstream/core/tests")]

import pytest
import core
import pulse_lite

expected_modules = {
    "progress": ("pulse_lite.api.scope_progress", "core.application.lite_scope_progress"),
    "amendment": ("pulse_lite.api.amendment_revisions", "core.services.main"),
}
modules = (*expected_modules[kind], "core", "pulse_lite")
origins = {}
for name in modules:
    origin = Path(importlib.import_module(name).__file__).resolve()
    assert origin.is_relative_to(installed.resolve()), (name, origin)
    origins[name] = origin.relative_to(installed).as_posix()
result = pytest.main(["-q", str(repo / tests[kind]), "--junitxml", str(lab / f"{kind}.xml")])
for name in modules:
    assert Path(sys.modules[name].__file__).resolve().is_relative_to(installed.resolve())
(lab / f"{kind}-package.json").write_text(json.dumps({
    "wheel": package["wheel"], "source_commit": package["source_commit"], "node_id": tests[kind],
    "loaded_modules": origins, "exit": int(result), "original_stores_used": False,
}, indent=2) + "\n", encoding="utf-8")
sys.exit(result)
