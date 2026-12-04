"""Verify the unified runtime lock, container release and data isolation."""

import json
from pathlib import Path
import re
import tomllib

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file


EVIDENCE = "inventory/r5-release-config-verification.json"
CONTAINER_EVIDENCE = "inventory/r5-compose-isolation-verification.json"
CONTAINER_FILES = (".dockerignore", "Dockerfile", "build.sh", "docker-compose.yml", "docker-compose.prod.yml")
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


def verify_compose_isolation(root, matrix, entries, *, verify_artifacts):
    report = json.loads((root / CONTAINER_EVIDENCE).read_bytes())
    candidate = report["candidate_config_commit"]
    resolver = json.loads(verify_file(root, report["build_script"]["resolver_followup"]).read_bytes())
    original_build = git("show", f"{candidate}:build.sh")
    expected_build = original_build.replace(
        b"npm --prefix frontend ci\n",
        b"# Use the resolver verified against the tagged cross-platform lockfile.\n"
        b"npm exec --yes --package=npm@11.6.1 -- bash -e <<'FRONTEND_BUILD'\n"
        b"npm --prefix frontend ci\n",
        1,
    ).replace(b'uv build --wheel "$@"\n', b'FRONTEND_BUILD\nuv build --wheel "$@"\n', 1)
    resolver_source = resolver["source_commit"]
    require(expected_build == git("show", f"{resolver_source}:build.sh")
            and resolver["build_git_blob"] == git("rev-parse", f"{resolver_source}:build.sh").decode().strip()
            and resolver["npm"]["selected_npm"] == "11.6.1"
            and resolver["dispatch"]["verification_failure_exit"] == 27
            and resolver["dispatch"]["stopped_before_wheel_after_verification_failure"],
            "The resolver follow-up must preserve the qualified build commands and their failure propagation")
    for path in CONTAINER_FILES:
        identity = f"files:community:{path}"
        source = resolver_source if path == "build.sh" else candidate
        require(matrix[identity]["disposition"] == "MODIFY" and CONTAINER_EVIDENCE in entries[identity]["evidence"]
                and (root / path).read_bytes().replace(b"\r\n", b"\n") == git("show", f"{source}:{path}"),
                f"The Compose isolation evidence differs from the current configuration for {path}")
    require(report["baseline_commit"] == BASELINES["community"][1], "Wrong baseline for Compose isolation")
    profiles = report["profiles"]
    require(set(profiles) == {"baseline_local", "baseline_pypi", "lite_local", "lite_pypi", "lite_pypi_version_override"},
            "The Compose replay did not resolve both editions and a version override")
    for key, profile in profiles.items():
        edition, target, *_ = key.split("_")
        service = "okto-pulse" if edition == "baseline" else "pulse-lite"
        volume = f"{service}-data"
        require(profile["service"] == service and profile["volume"] == f"{report['compose_project']}_{volume}"
                and all(profile["mount"][field] == value for field, value in
                        {"source": volume, "target": "/data", "type": "volume"}.items())
                and {profile["environment"][name] for name in ("DATA_DIR", "KG_BASE_DIR")} == {"/data"}
                and [(port["host_ip"], int(port["published"]), port["target"]) for port in profile["ports"]]
                == [("127.0.0.1", 8100, 8100), ("127.0.0.1", 8101, 8101)]
                and profile["profile"] == f"{target}-runtime",
                f"Compose networking, build profile or storage isolation changed for {key}")
        if verify_artifacts:
            config = json.loads(verify_file(root, profile["resolved_config"]).read_bytes())
            observed = config["services"][service]
            require(set(config["services"]) == {service} and set(config["volumes"]) == {volume}
                    and config["volumes"][volume]["name"] == profile["volume"]
                    and not config["volumes"][volume].get("external") and observed["volumes"] == [profile["mount"]]
                    and all(observed[field] == profile[field] for field in ("ports", "environment", "image"))
                    and observed["build"]["target"] == profile["profile"],
                    f"Resolved Compose evidence differs for {key}")
            if edition == "lite" and target == "pypi":
                version = "0.4.3.post1" if key.endswith("override") else "0.4.3"
                require(observed["image"] == f"{service}:{version}" and observed["build"]["args"] == {"PULSE_LITE_VERSION": version},
                        f"The image and wheel version differ for {key}")
    boot = report["host_wheel_serve"]
    release = json.loads((root / "inventory/r5-task-threshold-labels-verification.json").read_bytes())
    runs = boot["runs"]
    require(boot["wheel"] == release["wheel"] and boot["wheel_product_commit"] == release["source_commit"]
            and boot["data_environment"]["DATA_DIR"] == boot["data_environment"]["KG_BASE_DIR"]
            and report["original_stores_used"] is False and [run["run"] for run in runs] == [1, 2]
            and all(run["exit_code"] == 0 and run["spa_http_status"] == 200 and run["sqlite_quick_check"] == "ok"
                    and run["terms_preaccepted"] is False and run["terms_source"] is None for run in runs)
            and all(runs[0][field] == runs[1][field] for field in
                    ("volume_marker_sha256", "sqlite_tables", "sqlite_table_names_sha256")),
            "The installed wheel did not reuse its isolated data directory cleanly across restarts")
    build = report["build_script"]["results"]
    require([result["exit_code"] for result in build] == [0, 27] and build[1]["commands"] == build[0]["commands"][:-1]
            and build[1]["commands"][-1] == "npm|--prefix frontend run verify:frontend-dist"
            and build[0]["commands"][-1].startswith("uv|build --wheel "),
            "The wheel build ran after a failing frontend verification")
    if verify_artifacts:
        verify_file(root, boot["wheel"])
        for run in runs:
            log = verify_file(root, run["log"]).read_bytes()
            require(all(line in log for line in (
                b'GET / HTTP/1.1" 200', b'GET /api/v1/me/system-flags HTTP/1.1" 200', b"Finished server process",
            )), f"Installed wheel boot {run['run']} did not serve the SPA and stop cleanly")
        for run in build:
            trace = verify_file(root, run["trace"]).read_text(encoding="utf-8").splitlines()
            require([line.partition("|")[2] for line in trace] == run["commands"],
                    f"Build trace differs from the recorded {run['mode']} command order")
    return {"reviewed_files": len(CONTAINER_FILES), "resolved_compose_profiles": len(profiles),
            "installed_wheel_boots": len(runs), "sqlite_tables": runs[0]["sqlite_tables"], "build_script_paths": len(build)}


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
            "reviewed_files": len(REVIEWED_FILES), **report["runtime_comparison"],
            "compose_isolation": verify_compose_isolation(root, matrix, entries, verify_artifacts=verify_artifacts)}
