from collections import Counter
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys




def collect(output, selectors):
    sys.path.insert(0, str(Path.cwd()))
    import pytest

    class Selection:
        def pytest_collection_finish(self, session):
            cases = []
            for item in session.items:
                markers = sorted({marker.name for marker in item.iter_markers()})
                cases.append({
                    "node": item.nodeid,
                    "markers": markers,
                    "opt_in": bool({"e2e", "stress"}.intersection(markers)),
                })
            (output / "collection.json").write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8", newline="\n")

    args = ["--collect-only", "-p", "no:cacheprovider", "-q", *selectors]
    raise SystemExit(pytest.main(args, plugins=[Selection()]))


if len(sys.argv) > 1:
    collect(Path(sys.argv[1]), sys.argv[2:])

from replay_lite_gate_reviews import isolated_environment, write

root = Path.cwd()
lab = Path(os.environ["PULSE_R5_KG_LAB"]).resolve(strict=True)
source = (lab / "before-source").resolve(strict=True)
assert source.parent == lab and root != source and not source.is_relative_to(root.resolve())
report = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
commit = report["frozen_commit"]
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
assert head == commit
assert not subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=source)

output = lab / "frozen-collection-with-root"
script = Path(__file__).resolve()
frozen = {path: record for path, record in report["changed_test_files"].items() if record["frozen_test_blob"]}
cases = []
for edition in ("core", "community"):
    folder = output / edition
    data = folder / "data"
    data.mkdir(parents=True)
    selectors = sorted(path for path in frozen if path.startswith("upstream/core/") == (edition == "core"))
    blobs = {}
    for path in selectors:
        blobs[path] = subprocess.check_output(["git", "rev-parse", f"{commit}:{path}"], cwd=source, text=True).strip()
        assert blobs[path] == frozen[path]["frozen_test_blob"]
    write(folder / "selection.json", {
        "edition": edition, "source_commit": commit, "selectors": selectors, "test_blobs": blobs,
        "original_stores_used": False, "python": sys.version, "pytest": version("pytest"),
        "pytest_asyncio": version("pytest-asyncio"),
    })
    with (folder / "pytest.log").open("wb") as log:
        result = subprocess.run([sys.executable, "-B", str(script), str(folder), *selectors], cwd=source,
                                env=isolated_environment(data), stdout=log, stderr=subprocess.STDOUT, timeout=300)
    write(folder / "exit.json", {"exit_code": result.returncode})
    result.check_returncode()
    selection = json.loads((folder / "collection.json").read_bytes())
    cases.extend(selection)
    print(edition, len(selection), "collected", flush=True)

counts = Counter(row["node"].partition("::")[0] for row in cases if not row["opt_in"])
assert len(cases) == len({case["node"] for case in cases})
assert all(counts[path] == record["frozen_standard_variants"] for path, record in frozen.items()), counts
assert sorted(case["node"] for case in cases if case["opt_in"]) == report["frozen_opt_in_variants"]
assert counts.total() == report["retained_standard_variants"]
print(f"{counts.total()} frozen standard selectors and one installed opt-in verified", flush=True)
