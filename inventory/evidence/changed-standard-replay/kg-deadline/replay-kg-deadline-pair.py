from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit


root = Path.cwd()
lab = Path(os.environ["PULSE_R5_KG_TRACE_LAB"]).resolve(strict=True)
validation = root.parent / "validation/repos"
tagged = {"core": validation / "okto-pulse-core", "community": validation / "okto-pulse"}
commits = {
    "core": "58d9f64b18e46951eb86aecd2df38d7c6c5a99f5",
    "community": "d2bfa4d235dfc4e522fcb94588fe9640c2795cad",
}
release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
src = Path("C:/Users/jpamb/AppData/Local/Temp/pulse-r5-gate-reviews-687cf22b/source")
report = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
node = report["open_standard_variants"][0]["node"]


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()


def replay(label, source, expected_commit, selectors, *, tags=None):
    assert git(source, "rev-parse", "HEAD") == expected_commit
    assert not git(source, "status", "--porcelain", "--untracked-files=no")
    output = lab / label
    data = output / "data"
    data.mkdir(parents=True)
    env = isolated_environment(data)
    if tags:
        env.update(OKTO_PULSE_CORE_REPO=str(tags["core"]), OKTO_PULSE_COMMUNITY_REPO=str(tags["community"]))
    paths = {selector.partition("::")[0] for selector in selectors}
    selection = {
        "source_commit": expected_commit,
        "selectors": selectors,
        "source_blobs": {path: git(source, "rev-parse", f"{expected_commit}:{path}") for path in sorted(paths)},
        "tagged_commits": commits if tags else None,
        "python": sys.version, "pytest": version("pytest"), "pytest_asyncio": version("pytest-asyncio"),
        "original_stores_used": False,
    }
    if tags:
        selection["community_composition_blobs"] = {
            path: git(tags["community"], "rev-parse", f"{commits['community']}:{path}")
            for path in ("src/okto_pulse/community/adapters/routed_board_graph_composition.py",)
        }
    write(output / "selection.json", selection)
    args = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-s", "-v", "--tb=short",
            "--basetemp", str(data / "pytest"), "--junitxml", str(output / "junit.xml"), *selectors]
    with (output / "pytest.log").open("wb") as log:
        proc = subprocess.run(args, cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=360)
    write(output / "exit.json", {"exit_code": proc.returncode})
    print(label, observe_junit(output / "junit.xml"), f"exit {proc.returncode}", flush=True)
    proc.check_returncode()


assert all(git(path, "rev-parse", "HEAD") == commits[edition]
           and not git(path, "status", "--porcelain", "--untracked-files=no") for edition, path in tagged.items())
with ThreadPoolExecutor(max_workers=2) as pool:
    pending = [
        pool.submit(replay, "tagged", tagged["core"], commits["core"], [node.removeprefix("upstream/core/")], tags=tagged),
        pool.submit(replay, "qualified", src, release["lite_source_commit"], [
            "tests/test_health_graph_open_observation.py::test_nested_deadline_cannot_extend_parent_and_expiry_prevents_open",
            "tests/test_health_graph_open_observation.py::test_managed_graph_worker_shares_one_deadline_across_steps",
            node,
        ]),
    ]
    for run in pending:
        run.result()
