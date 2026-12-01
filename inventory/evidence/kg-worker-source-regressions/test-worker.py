import os
from pathlib import Path
import sys

stage = Path(__file__).resolve().parent
root = stage / "source"
selection = {
    "core": [
        "upstream/core/tests/test_consolidation_queue_resilience_s1.py",
        "upstream/core/tests/test_consolidation_queue_resilience_s2.py",
        "upstream/core/tests/test_consolidation_queue_resilience_s3.py",
    ],
    "community": [
        "tests/test_worker_runners.py",
        "tests/test_consolidation_worker_singleton_wiring.py",
        "tests/test_r08c_worker_registry.py",
    ],
}
suite, = sys.argv[1:]
(stage / suite).mkdir(exist_ok=True)
for name in ("API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR",
             "METRICS_DIR", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME"):
    os.environ.pop(name, None)
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                  KG_EMBEDDING_MODE="stub", DATA_DIR=str(stage / suite / "home"),
                  OKTO_PULSE_DATA_HOME=str(stage / suite / "home"))
os.chdir(root)
sys.path.insert(0, str(root / "src"))
sys.path.append(str(root / "upstream/core/tests"))
import core
import pulse_lite
import pytest

assert Path(core.__file__).is_relative_to(root / "src")
assert Path(pulse_lite.__file__).is_relative_to(root / "src")
raise SystemExit(pytest.main([
    "-q", "-p", "pytest_asyncio.plugin", "-p", "no:cacheprovider",
    f"--junitxml={stage / (suite + '-locked.xml')}",
    f"--basetemp={stage / suite / 'pytest-fixtures'}", *selection[suite],
]))
