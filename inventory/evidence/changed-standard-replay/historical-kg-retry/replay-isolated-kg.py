from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit

root = Path.cwd()
lab = Path(os.environ["PULSE_R5_KG_LAB"]).resolve(strict=True)
source = (lab / "before-source").resolve(strict=True)
assert source.parent == lab and not source.is_relative_to(root.resolve())
report = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
assert head == report["frozen_commit"]
assert not subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=source)
commit = report["candidate"]
subprocess.run(["rtk", "proxy", "git", "switch", "--detach", commit], cwd=source, check=True)
case = report["open_standard_variants"][0]["node"]
paths = [case.partition("::")[0], "src/core/services/kg_health_service.py",
         "src/pulse_lite/adapters/routed_board_graph_composition.py", "src/core/kg/global_discovery/layer_parity.py"]
output = lab / "isolated-historical-kg-recheck"
data = output / "data"
data.mkdir(parents=True)
blobs = {path: subprocess.check_output(["git", "rev-parse", f"{commit}:{path}"], cwd=source, text=True).strip()
         for path in paths}
write(output / "selection.json", {"source_commit": commit, "node": case, "original_stores_used": False,
      "blobs": blobs, "python": sys.version, "pytest": version("pytest"), "pytest_asyncio": version("pytest-asyncio")})
args = [sys.executable, "-B", "-m", "pytest", "-v", "--tb=short", "-p", "no:cacheprovider",
        "--basetemp", str(data / "pytest"), "--junitxml", str(output / "junit.xml"), case]
with (output / "pytest.log").open("wb") as log:
    process = subprocess.run(args, cwd=source, env=isolated_environment(data), stdout=log, stderr=subprocess.STDOUT, timeout=300)
write(output / "exit.json", {"exit_code": process.returncode})
print(observe_junit(output / "junit.xml"), f"exit {process.returncode}")
