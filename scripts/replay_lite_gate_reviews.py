"""Re-run the inventory's gate review suites in an isolated source checkout."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

import lite_delivery_readiness_inventory as delivery
import lite_evidence_gate_inventory as evidence
import lite_final_gate_candidate_inventory as final
import lite_governance_gate_inventory as governance
import lite_kg_recovery_gate_inventory as recovery
import lite_projection_gate_inventory as projection
import lite_resource_gate_inventory as resource
import lite_validation_gate_inventory as validation
from replay_lite_stage_creation import verify_wheels
from verify_lite_standard_qualification import read_json


ROOT = Path(__file__).resolve().parents[1]
REVIEWS = {"governance": governance, "validation": validation, "evidence": evidence,
           "projection": projection, "recovery": recovery, "final": final, "resource": resource,
           "delivery": delivery}


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def isolated_environment(data):
    excluded = {"API_KEY", "APPDATA", "DATABASE_URL", "DATA_DIR", "HOME", "KG_BASE_DIR", "LOCALAPPDATA",
                "METRICS_DIR", "OKTO_PULSE_API_KEY", "OKTO_PULSE_COMMUNITY_REPO", "OKTO_PULSE_CORE_REPO",
                "OKTO_PULSE_CREDENTIALS", "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME", "PYTHONHOME",
                "PYTHONPATH", "PYTEST_ADDOPTS", "PYTEST_PLUGINS", "UPLOAD_DIR", "USERPROFILE", "VIRTUAL_ENV",
                "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"}
    env = {name: value for name, value in os.environ.items() if name.upper() not in excluded}
    env.update(APPDATA=str(data), LOCALAPPDATA=str(data), USERPROFILE=str(data), HOME=str(data),
               TEMP=str(data), TMP=str(data), TMPDIR=str(data), DATA_DIR=str(data), OKTO_PULSE_DATA_HOME=str(data),
               KG_BASE_DIR=str(data), KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
               DATABASE_URL=f"sqlite+aiosqlite:///{data.as_posix()}/pulse-test.db", HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8")
    return env


def replay(source, output, group, selectors):
    data = output / "data"
    data.mkdir(parents=True)
    command = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "--tb=short",
               "--basetemp", str(data / "pytest"), "--junitxml", str(output / "junit.xml"), *selectors]
    with (output / "pytest.log").open("wb") as log:
        result = subprocess.run(command, cwd=source, env=isolated_environment(data), stdout=log,
                                stderr=subprocess.STDOUT, timeout=900)
    (output / "exit.txt").write_text(f"{result.returncode}\n", encoding="ascii", newline="\n")
    print(f"{group}: {len(selectors)} suite files, pytest exit {result.returncode}", flush=True)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reviews", nargs="+", choices=REVIEWS, required=True)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True)
    wheel = verify_wheels("lite")["lite"]
    release = read_json(ROOT / "inventory/r5-stage-creation-visual-pair.json")
    commit = subprocess.check_output(["rtk", "proxy", "git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    diff = subprocess.check_output(["rtk", "proxy", "git", "status", "--porcelain", "--untracked-files=no"], cwd=source)
    if source == ROOT or commit != release["lite_source_commit"] or diff:
        raise ValueError("Gate suite replay requires a clean disposable checkout of the qualified source revision")
    if {key: wheel[key] for key in ("path", "sha256")} != release["lite_wheel"]:
        raise ValueError("Gate suite replay requires the qualified wheel's distribution metadata")
    write(output / "installation.json", {"source_commit": commit, "wheel": wheel, "original_stores_used": False})
    tasks = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for name in args.reviews:
            for group, owners in REVIEWS[name].SUITES.items():
                path = output / name / group
                selectors = sorted(owner.replace(".", "/") + ".py" for owner in owners)
                path.mkdir(parents=True)
                write(path / "selection.json", {"review": name, "group": group, "selectors": selectors})
                tasks.append(pool.submit(replay, source, path, f"{name}/{group}", selectors))
        results = [task.result() for task in tasks]
    raise SystemExit(max(results))


if __name__ == "__main__":
    main()
