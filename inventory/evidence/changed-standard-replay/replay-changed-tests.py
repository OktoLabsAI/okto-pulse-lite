from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit


root = Path.cwd()
lab = Path(os.environ["PULSE_R5_KG_LAB"]) / "changed-tests-current"
source = Path(os.environ["PULSE_R5_KG_CURRENT"]).resolve(strict=True)
report = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
commit = release["lite_source_commit"]
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip() == commit
assert not subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=source)


def replay(label):
    run = report["runs"][label]
    output = lab / label
    data = output / "data"
    data.mkdir(parents=True)
    blobs = {
        file: subprocess.check_output(["git", "rev-parse", f"{commit}:{file}"], cwd=source, text=True).strip()
        for file in run["files"]
    }
    write(output / "selection.json", {
        "source_commit": commit,
        "original_stores_used": False,
        "selectors": run["files"],
        "test_blobs": blobs,
        "marker_expression": report["marker_expression"],
        "pytest": version("pytest"),
        "pytest_asyncio": version("pytest-asyncio"),
        "python": sys.version,
    })
    args = [
        sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-v", "--tb=short",
        "-m", report["marker_expression"], "--basetemp", str(data / "pytest"),
        "--junitxml", str(output / "junit.xml"), *run["files"],
    ]
    with (output / "pytest.log").open("wb") as log:
        process = subprocess.run(args, cwd=source, env=isolated_environment(data), stdout=log,
                                 stderr=subprocess.STDOUT, timeout=1800)
    write(output / "exit.json", {"exit_code": process.returncode})
    counts = Counter(status for variants in observe_junit(output / "junit.xml").values() for status in variants)
    print(label, dict(counts), f"exit {process.returncode}", flush=True)
    return process.returncode


labels = [label for label in report["runs"] if label != "core-boundaries"]
with ThreadPoolExecutor(max_workers=2) as executor:
    results = list(executor.map(replay, labels))
raise SystemExit(int(any(results)))
