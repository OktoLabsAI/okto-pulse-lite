from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic


def run_case(output, node, phase):
    sys.path.insert(0, str(Path.cwd()))
    import pytest

    records = {"forced_expirations": 0, "route_exceptions": [], "health_responses": []}
    active_probe = ContextVar("active_controlled_deadline", default=None)

    class Instrumentation:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            from core.kg.interfaces import get_kg_registry
            from core.services import kg_health_service as service
            from pulse_lite.adapters.routed_board_graph_composition import _GrafxBoardAccess

            observation = get_kg_registry().graph_health_observation
            assert isinstance(observation, _GrafxBoardAccess), type(observation)
            original_step = service._run_health_probe_step
            original_timeout = _GrafxBoardAccess.health_query_timeout
            original_health = item.module.get_kg_health
            step_to_expire = {
                "graph": ("graph_snapshot", "graph_metrics"),
                "parity": ("parity_snapshot", "digest_layer_parity"),
            }[phase]

            def timeout(access, subject):
                try:
                    return original_timeout(access, subject)
                except Exception as error:
                    if active_probe.get() is not None:
                        details = getattr(error, "details", {})
                        record = {"type": type(error).__name__, "reason": details.get("reason"),
                                  "probe": active_probe.get(), "routed_graph": subject}
                        records["route_exceptions"].append(record)
                        print("KG_PROBE_EXCEPTION", record, flush=True)
                    raise

            def step(*, probe_name, board_id, step_name, build):
                if (probe_name, step_name) != step_to_expire:
                    return original_step(probe_name=probe_name, board_id=board_id, step_name=step_name, build=build)

                def after_deadline():
                    port = get_kg_registry().graph_health_observation
                    assert isinstance(port, _GrafxBoardAccess)
                    assert port._health_observation.get() is not None
                    token = port._health_observation.set(monotonic() - 1)
                    label = active_probe.set(step_name)
                    records["forced_expirations"] += 1
                    try:
                        if phase == "graph":
                            port.health_query_timeout(board_id)
                        return build()
                    finally:
                        active_probe.reset(label)
                        port._health_observation.reset(token)

                return original_step(probe_name=probe_name, board_id=board_id, step_name=step_name, build=after_deadline)

            async def get_health(*args, **kwargs):
                health = await original_health(*args, **kwargs)
                diagnostics = health["probe_diagnostics"]
                result = {
                    "graph": {"status": diagnostics["graph_snapshot"]["status"],
                              "reason": diagnostics["graph_snapshot"]["reason"]},
                    "parity": diagnostics["digest_layer_parity"],
                    "mismatch_counts": [entry["count"] for entry in health["health_issues"]
                                        if entry["code"] == "digest_vs_board_layer_mismatch"],
                }
                records["health_responses"].append(result)
                print("KG_HEALTH_RESPONSE", result, flush=True)
                return health

            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(_GrafxBoardAccess, "health_query_timeout", timeout)
                patch.setattr(service, "_run_health_probe_step", step)
                patch.setattr(item.module, "get_kg_health", get_health)
                return (yield)

    options = ["-p", "no:cacheprovider", "-v", "-s", "--tb=short", "--basetemp", str(output / "data/pytest"),
               "--junitxml", str(output / "junit.xml"), node]
    exit_code = pytest.main(options, plugins=[Instrumentation()])
    (output / "observations.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8", newline="\n")
    return exit_code


if len(sys.argv) > 1:
    raise SystemExit(run_case(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit

root = Path.cwd()
lab = Path(os.environ["PULSE_R5_KG_TRACE_LAB"]).resolve(strict=True)
before = Path("C:/Users/jpamb/AppData/Local/Temp/pulse-r5-kg-health-772a7c81/before-source")
qualified = Path("C:/Users/jpamb/AppData/Local/Temp/pulse-r5-gate-reviews-687cf22b/source")
report = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
node = report["open_standard_variants"][0]["node"]
sources = (
    node.partition("::")[0], "src/core/services/kg_health_service.py",
    "src/core/kg/global_discovery/layer_parity.py",
    "src/pulse_lite/adapters/routed_board_graph_composition.py",
)


def replay(label, source, commit, phase):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()

    assert git("rev-parse", "HEAD") == commit
    assert not git("status", "--porcelain", "--untracked-files=no")
    output = lab / label
    data = output / "data"
    data.mkdir(parents=True)
    write(output / "selection.json", {
        "source_commit": commit, "node": node, "phase": phase, "original_stores_used": False,
        "source_blobs": {path: git("rev-parse", f"{commit}:{path}") for path in sources},
        "python": sys.version, "pytest": version("pytest"), "pytest_asyncio": version("pytest-asyncio"),
    })
    with (output / "pytest.log").open("wb") as log:
        proc = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), str(output), node, phase],
                              cwd=source, env=isolated_environment(data), stdout=log, stderr=subprocess.STDOUT,
                              timeout=360)
    write(output / "exit.json", {"exit_code": proc.returncode})
    print(label, observe_junit(output / "junit.xml"), f"exit {proc.returncode}", flush=True)


with ThreadPoolExecutor(max_workers=2) as pool:
    for step in (
        pool.submit(replay, "historical-graph", before, report["candidate"], "graph"),
        pool.submit(replay, "qualified-graph", qualified, release["lite_source_commit"], "graph"),
        pool.submit(replay, "historical-parity", before, report["candidate"], "parity"),
    ):
        step.result()
