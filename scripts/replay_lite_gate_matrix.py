"""Run the Gate Matrix's bound pytest selectors against the qualified Lite wheel."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from lite_baseline_inventory import git
from lite_gate_source_inventory import GATE_REPLAY_INPUTS, TEST_EXECUTION
from verify_lite_standard_qualification import read_json
from verify_lite_wheel import verify_installed_wheel


ROOT = Path(__file__).resolve().parents[1]
CORE_ORIGIN = '_CORE_SRC = Path(__file__).resolve().parents[3] / "src"'
INSTALLED_ORIGIN = '_CORE_SRC = Path(importlib_util.find_spec("core").origin).resolve().parent.parent'
COMMUNITY_ORIGIN = 'if checkout.edition == "community"\n    ),\n    None,\n)'
INSTALLED_COMMUNITY = 'if checkout.edition == "community"\n    ),\n    _CORE_SRC,\n)'


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("community", "core"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    data = output / "data"
    data.mkdir()
    tests = read_json(ROOT / TEST_EXECUTION)
    release = read_json(ROOT / "inventory/r5-stage-creation-visual-pair.json")
    wheel = release["lite_wheel"]
    commit = release["lite_source_commit"]
    python = Path(sys.executable)
    installed = verify_installed_wheel(ROOT / wheel["path"], ROOT, python)
    if installed["wheel_sha256"] != wheel["sha256"]:
        raise ValueError("Gate replay requires the qualified installed wheel")
    if git("diff", "--name-only", commit, "--", *GATE_REPLAY_INPUTS):
        raise ValueError("Gate replay source and test inputs differ from the qualified wheel revision")

    selections = sorted(row["selector"] for row in tests["bindings"].values() if row["edition"] == args.edition)
    write(output / "selection.json", {args.edition: selections})
    write(output / "installation.json", {"edition": args.edition, "source_commit": commit, "wheel": wheel,
                                         "installed": installed, "original_stores_used": False})
    with ZipFile(BytesIO(git("archive", "--format=zip", commit, "pyproject.toml", "tests", "upstream/core/tests"))) as archive:
        archive.extractall(output)
    if args.edition == "core":
        fixture = output / "upstream/core/tests/conftest.py"
        original = fixture.read_text(encoding="utf-8")
        if original.count(CORE_ORIGIN) != 1 or original.count(COMMUNITY_ORIGIN) != 1:
            raise ValueError("Could not bind the upstream fixture to the installed wheel modules")
        installed_fixture = original.replace(CORE_ORIGIN, INSTALLED_ORIGIN).replace(COMMUNITY_ORIGIN, INSTALLED_COMMUNITY)
        fixture.write_text(installed_fixture, encoding="utf-8", newline="\n")

    env = {name: value for name, value in os.environ.items() if name.upper() not in {
        "API_KEY", "APPDATA", "DATABASE_URL", "DATA_DIR", "HOME", "KG_BASE_DIR", "LOCALAPPDATA", "METRICS_DIR",
        "OKTO_PULSE_API_KEY", "OKTO_PULSE_COMMUNITY_REPO", "OKTO_PULSE_CORE_REPO", "OKTO_PULSE_CREDENTIALS",
        "OKTO_PULSE_DATA_DIR", "OKTO_PULSE_DATA_HOME", "PYTHONHOME", "PYTHONPATH", "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS", "UPLOAD_DIR", "USERPROFILE", "VIRTUAL_ENV", "XDG_CACHE_HOME", "XDG_CONFIG_HOME",
        "XDG_DATA_HOME", "XDG_STATE_HOME",
    }}
    env.update(APPDATA=str(data), LOCALAPPDATA=str(data), USERPROFILE=str(data), HOME=str(data),
               TEMP=str(data), TMP=str(data), TMPDIR=str(data), DATA_DIR=str(data), OKTO_PULSE_DATA_HOME=str(data),
               KG_BASE_DIR=str(data), KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false",
               DATABASE_URL=f"sqlite+aiosqlite:///{data.as_posix()}/pulse-test.db", HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8")
    command = [str(python), "-B", "-m", "pytest", "-q", "--tb=short", "--junitxml=junit.xml", *selections]
    with (output / "pytest.log").open("wb") as log:
        result = subprocess.run(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=900)
    (output / "exit.txt").write_text(f"{result.returncode}\n", encoding="ascii", newline="\n")
    print(f"{args.edition}: {len(selections)} selectors, pytest exit {result.returncode}")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
