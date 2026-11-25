"""Run retained v0.4.3 acceptance methods against the R5 checkout."""

from __future__ import annotations

import argparse
from hashlib import file_digest
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = ("tests/acceptance_v043.py", "tests/task_delivery_scenario_runner.py")
COMMUNITY_TAG = "refs/tags/upstream/community/v0.4.3"
# M01/R07 mapping recorded in inventory/r5-retained-test-replacements.json.
SELECTOR_REPLACEMENTS = {
    ("community", "tests/test_f14_distribution_packaging.py::test_community_declares_every_runtime_dependency_directly"):
        "tests/test_f14_distribution_packaging.py::test_lite_declares_every_runtime_dependency_directly",
}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def declared_scenarios():
    selected, opt_in = {}, []
    for path in SOURCE_FILES:
        spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for cls in vars(module).values():
            if not isinstance(cls, type) or not issubclass(cls, unittest.TestCase):
                continue
            for method in unittest.defaultTestLoader.getTestCaseNames(cls):
                name = f"{cls.__name__}.{method}"
                if not getattr(cls, "__test__", True):
                    opt_in.append(name)
                else:
                    selected[name] = (path, cls, method)
    return selected, opt_in


def report_artifact(path: Path) -> dict:
    with path.open("rb") as stream:
        return {"path": path.as_posix(), "sha256": file_digest(stream, "sha256").hexdigest()}


class ScenarioRuns:
    def __init__(self, output: Path):
        self.output = output
        self.records = {}
        self.used = []

    def execute(self, kind, role, selectors, options, timeout):
        key = (kind, role, tuple(selectors), tuple(options), timeout)
        if key not in self.records:
            self.records[key] = self.run_command(*key)
        result = self.records[key]
        self.used.append(result["id"])
        if result["status"] != "passed":
            raise AssertionError(f"{result['status']} running {result['id']}. See {result['log']['path']}")

    def run_command(self, kind, role, selectors, options, timeout):
        run_id = f"{len(self.records) + 1:03d}-{role}"
        run = self.output / run_id
        for name in ("data", "temp"):
            (run / name).mkdir(parents=True)
        env = os.environ.copy()
        for variable in (
            "PYTHONHOME", "PYTHONPATH", "DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR",
            "METRICS_DIR", "DATA_DIR_ORIGIN", "OKTO_PULSE_CORE_REPO", "OKTO_PULSE_COMMUNITY_REPO",
        ):
            env.pop(variable, None)
        env.update(
            DATA_DIR=str(run / "data"), OKTO_PULSE_DATA_HOME=str(run / "data"),
            TEMP=str(run / "temp"), TMP=str(run / "temp"), TMPDIR=str(run / "temp"),
            KG_EMBEDDING_MODE="stub", KG_CLEANUP_ENABLED="false", PYTHONDONTWRITEBYTECODE="1",
        )
        replacements = {value: SELECTOR_REPLACEMENTS[(role, value)]
                        for value in selectors if (role, value) in SELECTOR_REPLACEMENTS}
        if kind == "pytest":
            report = run / "junit.xml"
            prefix = "upstream/core/" if role == "core" else ""
            resolved = [replacements.get(value, value) for value in selectors]
            resolved = [prefix + value if value.startswith("tests/") else value for value in resolved]
            argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
                    f"--basetemp={run / 'pytest'}", f"--junitxml={report}", *resolved]
            cwd = ROOT
        else:
            report = run / "vitest.json"
            argv = ["node", "node_modules/vitest/vitest.mjs", "run", *selectors,
                    "--maxWorkers=1", "--reporter=json", f"--outputFile={report}", *options]
            cwd = ROOT / "frontend"

        log = run / "run.log"
        exit_code = None
        with log.open("wb") as stream:
            try:
                exit_code = subprocess.run(
                    argv, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout
                ).returncode
                status = "failed"
            except (OSError, subprocess.TimeoutExpired) as exc:
                stream.write(f"\n{exc}\n".encode("utf-8", errors="replace"))
                status = "execution_error"
        valid, counts = self.report_outcome(kind, report, "-t" in options)
        return {
            "id": run_id, "role": role, "kind": kind, "selectors": list(selectors), "args": argv,
            "authorized_selector_replacements": replacements,
            "timeout_seconds": timeout,
            "status": "passed" if exit_code == 0 and valid else status, "exit_code": exit_code,
            "counts": counts, "log": report_artifact(log),
            "report": report_artifact(report) if report.is_file() else None,
        }

    @staticmethod
    def report_outcome(kind, path, filtered):
        try:
            if kind == "pytest":
                cases = list(ElementTree.parse(path).iter("testcase"))
                failed = sum(any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))
                             for case in cases)
                return bool(cases) and failed == 0, {"passed": len(cases) - failed, "other": failed}
            report = json.loads(path.read_bytes())
            passed = report["numPassedTests"]
            other = report["numTotalTests"] - passed
            valid = (report["success"] and passed > 0 and not report["numFailedTests"]
                     and (filtered or other == 0))
            return valid, {"passed": passed, "other": other}
        except (OSError, ValueError, KeyError, ElementTree.ParseError):
            return False, {}

    def case(self, cls, method):
        runner = self
        default_pytest_timeout = 240 if cls.__name__ == "TaskDeliveryScenarios" else 300

        class LiteScenario(cls):
            def _pytest(self, role, *selectors, timeout=default_pytest_timeout):
                # Preserve the full native selections that exceeded five minutes.
                extended = {
                    ("ValidationAcceptance", "test_canonical_census_matches_native_gates_and_authority"),
                    ("VerificationAuthorityAcceptance", "test_verified_copy_preservation_and_format_admission"),
                }
                if role == "community" and (cls.__name__, method) in extended:
                    timeout = max(timeout, 600)
                runner.execute("pytest", role, selectors, (), timeout)

            def _react(self, *selectors, suite_timeout=300, case_timeout_ms=5000):
                runner.execute("vitest", "frontend", selectors, (f"--testTimeout={case_timeout_ms}",), suite_timeout)

            def _vitest(self, files, pattern=None):
                runner.execute("vitest", "frontend", files, ("-t", pattern) if pattern else (), 240)

        return LiteScenario(method)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="append", help="Run one or more unittest class names.")
    parser.add_argument("--scenario", action="append", help="Run one or more exact Class.method selectors.")
    parser.add_argument("--output-dir", type=Path, help="New directory for isolated runs and their evidence.")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    scenarios, opt_in = declared_scenarios()
    if args.suite and set(args.suite) - {cls.__name__ for _, cls, _ in scenarios.values()}:
        parser.error("Unknown scenario suite")
    if args.scenario and set(args.scenario) - scenarios.keys():
        parser.error("Unknown source scenario")
    chosen = {key: value for key, value in scenarios.items()
              if (not args.suite or value[1].__name__ in args.suite)
              and (not args.scenario or key in args.scenario)}
    if not chosen:
        parser.error("No matching source scenarios")
    if args.list:
        print(json.dumps({"scenarios": list(chosen), "installed_opt_in": opt_in}, indent=2))
        return
    if not args.output_dir:
        parser.error("--output-dir is required")
    if git("status", "--porcelain", "--untracked-files=no"):
        parser.error("Run the acceptance checks from a clean tracked candidate")

    candidate = git("rev-parse", "HEAD")
    baseline = git("rev-parse", f"{COMMUNITY_TAG}^{{commit}}")
    runner_path = Path(__file__).resolve()
    runner_sha256 = report_artifact(runner_path)["sha256"]
    sources = {p: {"pinned_blob": git("rev-parse", f"{baseline}:{p}"),
                   "candidate_blob": git("rev-parse", f"{candidate}:{p}")} for p in SOURCE_FILES}
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    runner = ScenarioRuns(output)
    results = {}
    for name, (source, cls, method) in chosen.items():
        result = unittest.TestResult()
        runner.used.clear()
        runner.case(cls, method).run(result)
        failures = [reason for _, reason in [*result.failures, *result.errors]]
        status = "passed" if result.wasSuccessful() and not result.skipped and runner.used else "failed"
        results[name] = {
            "id": f"test_baseline:community:{source}#{name}",
            "status": status, "runs": list(runner.used), "failures": failures,
        }
        print(f"{status.upper()} {name} ({', '.join(runner.used)})", flush=True)
    stable = (
        git("rev-parse", "HEAD") == candidate and not git("status", "--porcelain", "--untracked-files=no")
        and report_artifact(runner_path)["sha256"] == runner_sha256
    )
    summary = {"candidate": candidate, "baseline": baseline, "sources": sources, "stable": stable,
               "runner_sha256": runner_sha256,
               "installed_opt_in": opt_in, "scenarios": results, "runs": list(runner.records.values())}
    (output / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if stable and all(case["status"] == "passed" for case in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
