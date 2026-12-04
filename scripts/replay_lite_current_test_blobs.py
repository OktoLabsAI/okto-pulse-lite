"""Recreate raw pytest evidence for the retained source-blob rechecks."""

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_inventory import (
    CURRENT_TEST_BLOB_RECHECK,
    INVENTORY,
    RECHECK_RESULTS_FILE,
    ROOT,
    indexed_csv,
    retained_test_source,
)


def execute(output):
    import pytest

    plan = json.loads((output / "selection.json").read_bytes())

    class Collector:
        def pytest_collection_finish(self, session):
            write(output / "collected.json", [item.nodeid for item in session.items])

    result = pytest.main([
        "-p", "no:cacheprovider", "-q", "--tb=short",
        "--basetemp", str(output / "data/pytest"),
        "--junitxml", str(output / "junit.xml"), *plan["nodes"],
    ], plugins=[Collector()])
    write(output / "exit.json", {"source_commit": plan["source_commit"], "exit_code": int(result)})
    return int(result)


def replay(source, output, commit, nodes):
    data = output / "data"
    data.mkdir(parents=True)
    source_test_files = {}
    for path in sorted({node.partition("::")[0] for node in nodes}):
        blob = subprocess.check_output(["git", "rev-parse", f"{commit}:{path}"], cwd=source, text=True).strip()
        committed = subprocess.check_output(["git", "cat-file", "blob", blob], cwd=source).replace(b"\r\n", b"\n")
        checkout = (source / path).read_bytes().replace(b"\r\n", b"\n")
        if committed != checkout:
            raise ValueError(f"Test source differs from the pinned revision: {path}")
        source_test_files[path] = {"git_blob": blob, "sha256_lf": sha256(committed).hexdigest()}
    write(output / "selection.json", {"source_commit": commit, "nodes": nodes, "source_test_files": source_test_files})
    with (output / "pytest.log").open("wb") as log:
        result = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--execute", str(output)],
                                cwd=source, env=isolated_environment(data), stdout=log,
                                stderr=subprocess.STDOUT, timeout=900)
    print(f"{output.name}: {len(nodes)} selectors, pytest exit {result.returncode}", flush=True)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute is not None:
        return execute(args.execute)
    if args.source is None or args.output is None:
        parser.error("--source and --output are required")

    source = args.source.resolve(strict=True)
    report = json.loads((ROOT / CURRENT_TEST_BLOB_RECHECK).read_bytes())
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=source)
    if source == ROOT or commit != report["source_commit"] or status:
        raise ValueError("Source-blob replay requires a clean disposable checkout of the pinned source")
    declarations = indexed_csv(ROOT, INVENTORY / "test_baseline.csv")
    results = indexed_csv(ROOT, INVENTORY / RECHECK_RESULTS_FILE)
    runs = {name: {} for name in report["runs"]}
    for identity, row in results.items():
        if row["run_id"] in runs:
            item = declarations[identity]
            selector = f"{retained_test_source(item)}::{item['symbol'].replace('.', '::')}"
            runs[row["run_id"]][selector] = identity
    replacement = report["replacement"]
    runs["replacement"] = {replacement["selector"]: replacement["pinned_declaration"]}
    if sum(map(len, runs.values())) != report["declarations"] or not all(runs.values()):
        raise ValueError("The replay did not select every pinned declaration")
    output = args.output.resolve()
    output.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(replay, source, output / name, commit, nodes) for name, nodes in runs.items()]
        outcomes = [job.result() for job in jobs]
    return int(any(outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
