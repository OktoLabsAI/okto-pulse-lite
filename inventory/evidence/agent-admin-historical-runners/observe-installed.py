"""Record actual HTTP route dispatch while running retained tests on the Lite wheel."""
from collections import Counter, defaultdict
from importlib import import_module
from pathlib import Path
import json
import os
import sys

workspace = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
lab = Path(__file__).resolve().parent
group = sys.argv[1]
output = lab / group
output.mkdir(exist_ok=True)
assert Path.cwd() == lab
for name in (
    "API_KEY", "DATABASE_URL", "DATA_DIR", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR", "MCP_TRACE_DIR",
    "MCP_TRACE_ENABLED", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME", "HF_HOME", "PYTHONPATH", "PYTHONHOME",
):
    os.environ.pop(name, None)
os.environ.update(
    PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
    DATA_DIR=str(output / "data"), OKTO_PULSE_DATA_HOME=str(output / "data"), KG_EMBEDDING_MODE="stub",
)
sys.path.append("C:/Users/jpamb/AppData/Roaming/Python/Python313/site-packages")
import pytest
from starlette.routing import Route
from core import configure_settings
from pulse_lite.config import CommunitySettings

configure_settings(CommunitySettings(_env_file=None))
from core.runtime_registry import register_relational_runtime_factory
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
register_relational_runtime_factory(lambda url, echo=False: configure_community_database(url, echo=echo))
package_origins = {
    name: str(Path(import_module(name).__file__).resolve())
    for name in ("core", "pulse_lite")
}
site = Path(sys.prefix).resolve() / "Lib" / "site-packages"
assert all(Path(value).is_relative_to(site) for value in package_origins.values())
seen = defaultdict(Counter)
original_handle = Route.handle

async def observe(self, scope, receive, send):
    test = os.environ.get("PYTEST_CURRENT_TEST", "")
    module = getattr(self.endpoint, "__module__", "")
    template = getattr(self, "path_format", "")
    if not (test.endswith(" (call)") and module.startswith("pulse_lite.api.") and template.startswith("/api/v1/")):
        await original_handle(self, scope, receive, send)
        return

    async def capture(message):
        if message["type"] == "http.response.start":
            seen[test.removesuffix(" (call)")][(scope["method"], template, message["status"], module)] += 1
        await send(message)

    await original_handle(self, scope, receive, capture)

Route.handle = observe
files = [line for line in (lab / f"{group}.txt").read_text(encoding="utf-8").splitlines() if line]
result = pytest.main([
    "--noconftest", "-p", "pytest_asyncio.plugin",
    "-k", "not test_ska_tests_import_core_from_the_active_sibling_checkout", "-o", "asyncio_mode=auto",
    "-o", "asyncio_default_fixture_loop_scope=function",
    "-o", "junit_family=xunit2", "--import-mode=prepend", "-q", "--tb=short",
    f"--junitxml={output / 'junit.xml'}", f"--basetemp={output / 'fixture'}",
    *(str(workspace / "tests" / item) for item in files),
])
records = {}
for node, counts in sorted(seen.items()):
    prefix, name = node.split("::", 1)
    case = f"{Path(prefix).stem}::{name}"
    assert case not in records
    records[case] = [
        {"operation": f"{method}:{path}", "status": status, "module": module, "requests": count}
        for (method, path, status, module), count in sorted(counts.items())
    ]
(output / "observed.json").write_text(json.dumps({
    "package_origins": package_origins,
    "suite": files, "exit": int(result),
    "cases": records,
}, indent=2) + "\n", encoding="utf-8")
raise SystemExit(result)



