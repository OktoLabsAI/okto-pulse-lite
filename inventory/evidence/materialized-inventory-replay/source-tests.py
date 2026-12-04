import os
from pathlib import Path
import sys

lab = Path(__file__).resolve().parent
root = lab / "source"
for name in ("API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR",
             "METRICS_DIR", "MCP_TRACE_DIR", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME"):
    os.environ.pop(name, None)
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", DATA_DIR=str(lab / "pytest-home"),
                  OKTO_PULSE_DATA_HOME=str(lab / "pytest-home"), HF_HUB_OFFLINE="1",
                  TRANSFORMERS_OFFLINE="1", KG_EMBEDDING_MODE="stub")
os.chdir(root)
sys.path.insert(0, str(root / "src"))
sys.path.append(str(root / "upstream/core/tests"))
import core
import pytest

assert Path(core.__file__).is_relative_to(root / "src")
raise SystemExit(pytest.main([
    "-q", "-p", "pytest_asyncio.plugin", "--import-mode=importlib",
    "upstream/core/tests/test_cognitive_effectiveness_inventory_rkg01.py",
    "upstream/core/tests/test_kg_health_query_batching.py",
    f"--junitxml={lab / 'cognitive-junit.xml'}", f"--basetemp={lab / 'pytest-fixtures'}",
]))
