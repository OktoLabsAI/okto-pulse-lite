import os
from pathlib import Path
import sys

stage = Path(__file__).resolve().parent
root = stage / "source-1"
for name in ("API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR",
             "METRICS_DIR", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME"):
    os.environ.pop(name, None)
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
                  DATA_DIR=str(stage / "guidance-test-home"), OKTO_PULSE_DATA_HOME=str(stage / "guidance-test-home"))
os.chdir(root)
sys.path.insert(0, str(root / "src"))
sys.path.append(str(root / "tests"))
import core
import pulse_lite
import pytest

assert Path(core.__file__).is_relative_to(root / "src")
assert Path(pulse_lite.__file__).is_relative_to(root / "src")
raise SystemExit(pytest.main([
    "-q", "-p", "pytest_asyncio.plugin", "-p", "no:cacheprovider", "--import-mode=importlib",
    f"--basetemp={stage / 'guidance-test-fixtures'}", f"--junitxml={stage / 'guidance-source.xml'}",
    "tests/test_lite_code_evidence_remediation.py",
    "tests/test_code_traceability_rest.py::test_rest_error_envelope_matches_typed_core_contract",
    "tests/test_spec_planning_code_evidence_parity.py",
    "tests/test_spec_validation_lifecycle_gate.py::TestStateGuard::test_code_evidence_coverage_blocks_submit_before_validation_write",
]))
