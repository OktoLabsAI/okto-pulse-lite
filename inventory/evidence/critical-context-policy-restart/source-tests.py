import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
source = root / "source"
cases = {
    "lite": ["tests/test_delivery_readiness_critical_context.py", "tests/test_lite_lifecycle_transition_transport.py"],
    "core": ["upstream/core/tests/test_board_governance_critical_context_guard.py",
             "upstream/core/tests/test_board_governance_critical_context_wiring.py"],
}
suite, = sys.argv[1:]
for name in ("API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR",
             "MCP_TRACE_DIR", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME"):
    os.environ.pop(name, None)
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  DATA_DIR=str(root / (suite + "-test-home")), KG_EMBEDDING_MODE="stub",
                  OKTO_PULSE_DATA_HOME=str(root / (suite + "-test-home")), OKTO_PULSE_SKIP_DEMO_SEED="1")
os.chdir(source)
sys.path.insert(0, str(source / "src"))
sys.path.append(str(source / "upstream/core/tests"))
import core
import pulse_lite
import pytest

assert Path(core.__file__).is_relative_to(source / "src")
assert Path(pulse_lite.__file__).is_relative_to(source / "src")
raise SystemExit(pytest.main(["-q", "-p", "pytest_asyncio.plugin", "-p", "no:cacheprovider",
    f"--basetemp={root / (suite+'-fixtures')}", f"--junitxml={root / ('source-'+suite+'.xml')}", *cases[suite],
]))
