import os
from pathlib import Path
import site
import sys
import pytest

for setting in (
    "API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "DATA_DIR", "DATABASE_URL", "KG_BASE_DIR",
    "UPLOAD_DIR", "METRICS_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR",
):
    os.environ.pop(setting, None)
suite = sys.argv[1]
work = Path(__file__).resolve().parent
files = (work / f"{suite}.txt").read_text(encoding="utf-8-sig").splitlines()
options = [
    "-p", "pytest_asyncio.plugin",
    "-m", "not e2e and not stress",
    "-q", "--basetemp", str(work / f"{suite}-temp"),
    "--junitxml", str(work / f"{suite}.xml"),
]
raise SystemExit(pytest.main([*options, *files]))

