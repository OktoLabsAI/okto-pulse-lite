"""Verify the unified runtime lock and the container smoke exit status."""

import json
from pathlib import Path
import re
import tomllib

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = "inventory/r5-release-config-verification.json"
WORKFLOW = ".github/workflows/release.yml"
MANIFEST = "pyproject.toml"
LOCK = "uv.lock"
REVIEWED_FILES = {
    *(f"files:{edition}:{path}" for edition in BASELINES for path in (MANIFEST, LOCK)),
    f"files:community:{WORKFLOW}",
}
SMOKE_STEP = "      - name: Verify the container's Lite UI, REST and MCP contract"


def runtime_requirements(content):
    # uv exports continued lines for every hashed requirement.
    normalized = re.sub(r"\\[ \t]*\n[ \t]*", " ", content)
    packages = {}
    for line in filter(str.strip, normalized.splitlines()):
        name, separator, _ = line.partition("==")
        require(separator and re.fullmatch(r"[a-z0-9_.-]+", name) and " --hash=" in line,
                "The runtime export must contain a hashed, versioned requirement on every line")
        packages.setdefault(name, []).append(line)
    return {name: sorted(rows) for name, rows in packages.items()}


def runtime_comparison(exports):
    lite = exports["lite"]
    for edition in BASELINES:
        before = exports[edition]
        require(before.keys() <= lite.keys() and all(lite[name] == rows for name, rows in before.items()),
                f"Unified runtime lock changed a pinned requirement, platform marker or hash from {edition}")
    additions = sorted(lite.keys() - exports["community"].keys())
    require(additions == ["mini-racer"], "Unified runtime export has an undeclared registry dependency")
    return {"packages": {edition: len(rows) for edition, rows in exports.items()}, "additions": additions}


def verify_release_config(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    require({identity for identity in REVIEWED_FILES if matrix[identity]["disposition"] == "MODIFY"
             and EVIDENCE in entries[identity]["evidence"]} == REVIEWED_FILES,
            "The release configuration evidence is missing a pinned file")
    commits = {edition: pin[1] for edition, pin in BASELINES.items()} | {"lite": report["checked_out_commit"]}
    projects = {edition: tomllib.loads(git("show", f"{commit}:{MANIFEST}").decode())["project"]
                for edition, commit in commits.items()}
    retained = set(projects["core"]["dependencies"]) | set(projects["community"]["dependencies"])
    retained.remove("okto-pulse-core==0.4.3")
    lite = projects["lite"]
    require(set(lite["dependencies"]) == retained | {"mini-racer>=0.14.1,<0.15.0", "jsonschema>=4.20.0,<5.0.0"}
            and projects["core"]["requires-python"] == projects["community"]["requires-python"] == lite["requires-python"],
            "The unified manifest changed a pinned runtime requirement or Python version constraint")
    require(all((root / path).read_bytes().replace(b"\r\n", b"\n") == git("show", f"{commits['lite']}:{path}")
                for path in (MANIFEST, LOCK)), "The runtime export is stale for the current project or lock")
    workflow = (root / WORKFLOW).read_text(encoding="utf-8")
    require(f"{SMOKE_STEP}\n        shell: bash\n" in workflow and report["workflow"]["shell"] == "bash",
            "The container smoke step is missing its explicit Bash pipeline failure handling")
    expected = {"failure": 23, "success": 0}
    require(report["workflow"]["before"]["simulated_smoke_exit"] == 23
            and report["workflow"]["before"]["step_exit"] == 0
            and report["workflow"]["after"].keys() == expected.keys()
            and all(report["workflow"]["after"][case]["simulated_smoke_exit"] == code
                    and report["workflow"]["after"][case]["step_exit"] == code for case, code in expected.items()),
            "The smoke evidence does not show that a failure reaches the release step")
    if verify_artifacts:
        exports = {edition: runtime_requirements(verify_file(root, report["exports"][edition]).read_text())
                   for edition in commits}
        require(runtime_comparison(exports) == report["runtime_comparison"],
                "Offline lock exports differ from the recorded runtime comparison")
        for phase in ("before", "after"):
            raw = json.loads(verify_file(root, report["workflow"][f"{phase}_result"]).read_bytes())
            require(raw == report["workflow"][phase], f"Shell replay evidence differs for {phase}")
    return {"direct_runtime_requirements_retained": len(retained),
            "reviewed_files": len(REVIEWED_FILES), **report["runtime_comparison"]}
