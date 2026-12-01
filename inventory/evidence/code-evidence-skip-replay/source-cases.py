import os
from pathlib import Path
import sys

stage = Path(__file__).resolve().parent
root = stage / "source-0"
for name in ("API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR",
             "METRICS_DIR", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME"):
    os.environ.pop(name, None)
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  KG_EMBEDDING_MODE="stub", DATA_DIR=str(stage / "source-test-home"),
                  OKTO_PULSE_DATA_HOME=str(stage / "source-test-home"))
os.chdir(root)
sys.path.insert(0, str(root / "src"))
import core
import pulse_lite
import pytest

assert Path(core.__file__).is_relative_to(root / "src")
assert Path(pulse_lite.__file__).is_relative_to(root / "src")
raise SystemExit(pytest.main([
    "-q", "-p", "pytest_asyncio.plugin", "-p", "no:cacheprovider", "--import-mode=importlib",
    f"--basetemp={stage / 'source-test-fixtures'}", f"--junitxml={stage / 'source-cases.xml'}",
    "tests/test_code_evidence_board_skip_persistence.py",
    "tests/test_code_evidence_coverage_gate_persistence.py",
    "tests/test_code_traceability_persistence.py::test_spec_context_keeps_active_v3_evidence_in_v4_snapshot_denominator",
]))
