"""Run the pinned architecture closeout cases from source or an installed wheel."""

import argparse
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
import sysconfig
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "upstream" / "core" / "tests"
REPORT = ROOT / "inventory" / "r5-architecture-closeout-gate-verification.json"
SERVICE = "core/services/resource_gate.py"
SOURCE_FIXTURE = '_CORE_SRC = Path(__file__).resolve().parents[3] / "src"'
INSTALLED_FIXTURE = '_CORE_SRC = Path(importlib_util.find_spec("core").origin).resolve().parent.parent'


def installed_fixture(source: str) -> str:
    if source.count(SOURCE_FIXTURE) != 1:
        raise ValueError("The Core test fixture changed its source bootstrap")
    return source.replace(SOURCE_FIXTURE, INSTALLED_FIXTURE)


def installed_tests(output: Path, wheel: Path, cases: list[tuple[str, str]]) -> Path:
    site = Path(sysconfig.get_path("purelib")).resolve()
    with ZipFile(wheel) as archive:
        member = archive.read(SERVICE)
    if not member == (site / SERVICE).read_bytes() == (ROOT / "src" / SERVICE).read_bytes():
        raise ValueError("The installed architecture gate differs from the wheel or source")

    directory = output / "tests"
    directory.mkdir()
    filenames = {filename for filename, _ in cases} | {"test_logging.py"}
    filenames.update(
        path.name for path in TESTS.glob("*.py")
        if not path.name.startswith("test_") and path.name not in {"conftest.py", "__init__.py"}
    )
    for filename in sorted(filenames):
        copyfile(TESTS / filename, directory / filename)
    fixture = (TESTS / "conftest.py").read_text(encoding="utf-8")
    # Use the same fixture and replace only its Core source root.
    (directory / "conftest.py").write_text(installed_fixture(fixture), encoding="utf-8", newline="\n")
    return directory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--wheel", type=Path, help="Exercise this wheel using the current Python environment")
    args = parser.parse_args()

    report = json.loads(REPORT.read_bytes())
    cases = [
        (Path(test["id"].partition("tests/")[2].partition("#")[0]).name, test["name"])
        for test in report["test_declarations"]
    ]
    output = args.output.resolve()
    output.mkdir(parents=True)
    temp = output / "data"
    temp.mkdir()
    test_root = installed_tests(output, args.wheel.resolve(), cases) if args.wheel else TESTS
    collection_root = output if args.wheel else ROOT
    env = os.environ.copy()
    env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    command = [
        sys.executable, "-I", "-B", "-m", "pytest", "-q", "-c", str(ROOT / "pyproject.toml"),
        "--rootdir", str(collection_root), "-p", "no:cacheprovider", f"--junitxml={output / 'closeout.xml'}",
        *(f"{test_root / filename}::{test}" for filename, test in cases),
    ]
    with (output / "closeout.log").open("wb") as log:
        return subprocess.run(command, cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
