"""Reconcile file-level scope reviews with the pinned Git comparison."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, git, tree_files
from verify_lite_core_test_deltas import junit_outcomes, test_declarations
from verify_lite_file_delta import FILE_REVIEW, destination, read_blobs
from verify_lite_replaced_test_selectors import REPORT as REPLACED_TEST_SELECTORS
from verify_lite_retained_fixture_deltas import REPORT as FIXTURE_DELTAS, verify_retained_fixture_deltas
from verify_lite_standard_followups import require, verify_file, verify_replay_source


INDEX = "inventory/a04-file-review-index.csv"
CORE_DISTRIBUTION = "inventory/r5-core-distribution-test-deltas.json"
STRICT_AUTHORITY = "inventory/r5-product-file-authority.json"
WORKFLOWS = "inventory/r5-delivery-validation-file-deltas.json"
PACKAGED_GUIDES = "inventory/r5-readiness-and-packaged-guides-qualification.json"
RETAINED_ROUTES = "inventory/r5-mcp-retained-route-file-deltas.json"
GRAPH_AND_PLANNING = "inventory/r5-graph-planning-file-deltas.json"
NATIVE_DELIVERY = "inventory/r5-native-delivery-test-file-deltas.json"
LIFECYCLE_DELIVERY = "inventory/r5-lifecycle-review-file-deltas.json"
MERMAID_AND_CREDENTIALS = "inventory/r5-mermaid-credential-file-deltas.json"
FRONTEND_TESTS = "inventory/r5-frontend-test-file-deltas.json"
FRONTEND_RUNTIME = "inventory/r5-frontend-runtime-file-deltas.json"
CORE_BEHAVIORAL_TESTS = "inventory/r5-core-behavioral-test-file-deltas.json"
STARTUP_STORAGE = "inventory/r5-startup-storage-file-deltas.json"
RESOURCE_LINEAGE = "inventory/r5-resource-lineage-file-deltas.json"
DELIVERY_CURRENTNESS = "inventory/r5-delivery-currentness-file-deltas.json"
KNOWLEDGE_OPERATIONS = "inventory/r5-knowledge-operations-file-deltas.json"
POLICY_LIFECYCLE = "inventory/r5-policy-lifecycle-file-deltas.json"
RETAINED_TRANSPORTS = "inventory/r5-retained-transport-file-deltas.json"
BROWSER_FILE_SCOPE = "inventory/r5-browser-file-deltas.json"
INSTALLED_OPERATIONS = "inventory/r5-installed-operations-file-deltas.json"
RETAINED_UI_RUNTIME = "inventory/r5-retained-ui-runtime-file-deltas.json"
RETAINED_OPERATIONS = "inventory/r5-retained-operation-file-deltas.json"
FINAL_RUNTIME = "inventory/r5-final-runtime-file-deltas.json"
FILE_REPORTS = (
    CORE_DISTRIBUTION,
    "inventory/r5-distribution-boundary-deltas.json",
    "inventory/r5-community-distribution-test-deltas.json",
    "inventory/r5-accessibility-file-deltas.json",
    "inventory/r5-retained-package-deltas.json",
    "inventory/r5-guideline-metric-file-deltas.json",
    "inventory/r5-delivery-and-board-qualification.json",
    PACKAGED_GUIDES,
    "inventory/r5-graph-and-release-qualification.json",
    WORKFLOWS,
    FIXTURE_DELTAS,
    RETAINED_ROUTES,
    GRAPH_AND_PLANNING,
    NATIVE_DELIVERY,
    LIFECYCLE_DELIVERY,
    MERMAID_AND_CREDENTIALS,
    FRONTEND_TESTS,
    FRONTEND_RUNTIME,
    CORE_BEHAVIORAL_TESTS,
    STARTUP_STORAGE,
    RESOURCE_LINEAGE,
    DELIVERY_CURRENTNESS,
    KNOWLEDGE_OPERATIONS,
    POLICY_LIFECYCLE,
    RETAINED_TRANSPORTS,
    BROWSER_FILE_SCOPE,
    INSTALLED_OPERATIONS,
    RETAINED_UI_RUNTIME,
    RETAINED_OPERATIONS,
    FINAL_RUNTIME,
)
FIELDS = (
    "id", "candidate_path", "authority", "disposition", "baseline_blob", "candidate_blob",
    "review_state", "evidence",
)
REVIEW_FIELDS = {"review", "verified_behavior", "authorized_delta", "justification"}


def read_json(root, relative):
    return json.loads((root / relative).read_bytes())


def pinned_file_deltas(root, matrix):
    archive = read_json(root, STRICT_AUTHORITY)["latest_pinned_file_check"]["artifacts"]["deltas"]
    path = verify_file(root, archive)
    baselines = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    current = tree_files("HEAD")
    deltas = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            identity = row["id"]
            _, edition, name = identity.split(":", 2)
            target = destination(edition, name)
            mode, blob, _ = current.get(target, ("", "", 0))
            require(identity not in deltas and row["candidate_path"] == target
                    and row["disposition"] in {"MODIFY", "REMOVE"}
                    and matrix[identity]["disposition"] == row["disposition"]
                    and matrix[identity]["authority"] == row["authority"]
                    and baselines[edition][name][:2] == (row["baseline_mode"], row["baseline_blob"])
                    and (mode, blob) == (row["candidate_mode"], row["candidate_blob"]),
                    f"Stale A04 Git comparison: {identity}")
            deltas[identity] = row
    return deltas


def reported_file_reviews(value, deltas, hinted=None):
    """Read named whole-file receipts, with the before and after blobs in the same record."""
    if isinstance(value, list):
        for child in value:
            yield from reported_file_reviews(child, deltas)
    elif isinstance(value, dict):
        identity = next((value[key] for key in ("id", "matrix_id", "file_id")
                         if isinstance(value.get(key), str) and value[key].startswith("files:")), hinted)
        row = deltas.get(identity)
        before = value.get("baseline_blob", value.get("tagged_blob", value.get("before_blob")))
        after = value.get("candidate_blob", value.get("lite_blob", value.get("after_blob")))
        if (row is not None and before == row["baseline_blob"] and (after or "") == row["candidate_blob"]
                and REVIEW_FIELDS & value.keys()):
            yield identity
        for key, child in value.items():
            yield from reported_file_reviews(child, deltas, key if key.startswith("files:") else None)


def verify_release_identity(root, proof):
    release = read_json(root, WORKFLOWS)
    require(all(proof[key] == release[key] for key in ("product_source", "wheel_sha256")),
            "File review evidence refers to another release")


def verify_passing_replays(root, replays, tree):
    case_names = {}
    for evidence in replays:
        runner = evidence["runner"]
        cases = ElementTree.parse(verify_file(root, evidence["junit"])).findall(".//testcase")
        require(runner in {"pytest", "vitest", "playwright"} and len(cases) == evidence["passed"]
                and all(not list(case) for case in cases), f"{runner} replay did not pass")
        if runner == "pytest":
            modules = {path.removesuffix(".py").replace("/", ".") for path in evidence["files"]}
        elif runner == "playwright":
            modules = {Path(path).name for path in evidence["files"]}
        else:
            modules = {path.removeprefix("frontend/") for path in evidence["files"]}
        require(len(modules) == len(evidence["files"]), f"Ambiguous {runner} replay sources")
        observed = set()
        names = defaultdict(set)
        for case in cases:
            owner = case.attrib["classname"]
            matches = {module for module in modules if owner == module
                       or (runner == "pytest" and owner.startswith(module + "."))}
            require(len(matches) == 1, f"Unexpected {runner} test module: {owner}")
            observed.update(matches)
            module, = matches
            names[module].add(case.attrib["name"])
        require(observed == modules and all(tree[path][1] == blob for path, blob in evidence["files"].items()),
                f"{runner} replay sources changed")
        case_names[evidence["junit"]["path"]] = names
    return case_names


def verify_frontend_test_renames(receipts, case_names):
    renamed = {path: receipt for path, receipt in receipts.items() if receipt.get("renamed_cases")}
    blobs = read_blobs({receipt[key] for receipt in renamed.values() for key in ("baseline_blob", "candidate_blob")})
    for path, receipt in renamed.items():
        before = blobs[receipt["baseline_blob"]].decode()
        after = blobs[receipt["candidate_blob"]].decode()
        module = path.removeprefix("frontend/")
        passed = {name.rsplit(" > ", 1)[-1] for replay in receipt["replays"]
                  for name in case_names[replay].get(module, ())}
        for original, replacement in receipt["renamed_cases"].items():
            require(f"it('{original}'" in before and f"it('{original}'" not in after
                    and f"it('{replacement}'" not in before and f"it('{replacement}'" in after
                    and replacement in passed, f"Missing executed frontend test rename: {path} ({replacement})")


def verify_frontend_runtime_witnesses(report, root, suites, case_names):
    observations = {}
    for name, source in report["file_observations"].items():
        verify_replay_source(root, source["artifact"])
        evidence = read_json(root, source["artifact"]["path"])
        commit = evidence
        for key in source["source_commit_field"].split("."):
            commit = commit[key]
        require(commit == source["source_commit"], f"UI observation source changed: {name}")
        observations[name] = commit

    used = set()
    for path, receipt in report["files"].items():
        cases = receipt["case_witnesses"]
        references = receipt["file_observations"]
        require(cases or references, f"No behavioral witness for frontend file: {path}")
        for source, names in cases.items():
            module = source.removeprefix("frontend/")
            observed = set()
            for replay in receipt["replays"]:
                if suites[replay]["runner"] == "vitest" and source in suites[replay]["files"]:
                    observed.update(case_names[replay].get(module, ()))
            require(names and set(names) <= observed, f"Missing executed frontend cases: {path} ({source})")
        for name in references:
            require(git("rev-parse", f"{observations[name]}:{path}").decode().strip() == receipt["candidate_blob"],
                    f"UI observation evaluated another source blob: {path} ({name})")
            used.add(name)
    require(used == observations.keys(), "Unlinked frontend observation evidence")


def verify_browser_file_scope(root, report, suites, case_names, tree):
    verify_replay_checkout(report)
    installed = json.loads(verify_file(root, report["installed_browser"]).read_bytes())
    require(installed["wheel_sha256"] == report["wheel_sha256"]
            and installed["wheel_member"] == "pulse_lite/frontend_dist" + installed["served_entrypoint"]
            and installed["entrypoint_sha256"] == installed["packaged_entrypoint_sha256"]
            and installed["original_stores_used"] is False, "Browser ran against a different installed build")
    for path, receipt in report["files"].items():
        source = receipt.get("fixture_consumer", path)
        observed = set()
        for replay in receipt["replays"]:
            suite = suites[replay]
            if source in suite["files"]:
                module = Path(source).name if suite["runner"] == "playwright" else source.removeprefix("frontend/")
                observed.update(case_names[replay][module])
        require(observed and observed == set(receipt["cases"]), f"Missing browser file cases: {path}")
        if source != path:
            template = Path(path).with_suffix(".html").as_posix()
            require(path.startswith("frontend/tests/fixtures/") and source.startswith("frontend/tests/e2e/")
                    and tree[template][1] == receipt["fixture_template_blob"],
                    f"Browser fixture has an unverified entrypoint: {path}")
            require(f'src="./{Path(path).name}"' in (root / template).read_text(encoding="utf-8")
                    and f"/{template.removeprefix('frontend/')}" in (root / source).read_text(encoding="utf-8"),
                    f"Browser case does not load the reviewed fixture: {path}")


def passing_pytest_selectors(root, replay):
    modules = {path.removesuffix(".py").replace("/", "."): path for path in replay["files"]}
    observed = set()
    passed_declarations = defaultdict(set)
    for path, context, name in junit_outcomes(root, replay["junit"], modules):
        declaration = name.split("[", 1)[0]
        owner = context.split(".") if context else []
        observed.add("::".join([path, *owner, name]))
        passed_declarations[path].add(".".join([*owner, declaration]))
    return observed, passed_declarations


def verify_reviewed_pytest_declarations(root, files, passed_declarations, *, edition, prefix=""):
    passing = {"::".join([path, *name.split(".")])
               for path, names in passed_declarations.items() for name in names}
    replacements = read_json(root, REPLACED_TEST_SELECTORS)["scope"]["replacements"]
    blobs = read_blobs({receipt[key] for receipt in files.values() for key in ("baseline_blob", "candidate_blob")})
    for path, receipt in files.items():
        tagged = test_declarations(blobs[receipt["baseline_blob"]])
        lite = test_declarations(blobs[receipt["candidate_blob"]])
        require(lite.keys() == passed_declarations[path], f"Unreplayed test source: {path}")
        scope = path.removeprefix(prefix)
        removed = {f"test_baseline:{edition}:{scope}#{name}" for name in tagged.keys() - lite.keys()}
        require(removed == set(receipt["replaced_selectors"]), f"Unaccounted test replacements: {path}")
        for identity in removed:
            replacement = replacements[identity]
            require(replacement["baseline_blob"] == receipt["baseline_blob"]
                    and replacement["authority"] == receipt["authority"]
                    and replacement["replacements"] and set(replacement["replacements"]) <= passing,
                    f"Missing authorized passing test replacement: {identity}")


def verify_replay_checkout(report):
    require(not git("diff", "--name-only", report["product_source"], report["test_source"], "--",
                    "src", "frontend", "contracts", "pyproject.toml", "uv.lock"),
            "Replay checkout differs from the packaged product source")
    tested = tree_files(report["test_source"])
    require(all(tested[path][1] == blob for replay in report["replays"] for path, blob in replay["files"].items()),
            "Replay was collected from different test source blobs")


def verify_core_behavioral_test_scope(root, report):
    replay, = report["replays"]
    files = report["files"]
    require(replay["runner"] == "pytest" and files.keys() == replay["files"].keys(),
            "Core file reviews and replay sources differ")
    require(all(path.startswith("upstream/core/tests/") for path in files),
            "Unexpected test source in the Core behavioral review")
    verify_replay_checkout(report)
    observed, passed_declarations = passing_pytest_selectors(root, replay)
    collected = verify_file(root, report["collection"]).read_text(encoding="utf-8").splitlines()
    require(len(collected) == len(observed) and set(collected) == observed,
            "Core behavioral replay differs from the collected test variants")
    verify_reviewed_pytest_declarations(root, files, passed_declarations, edition="core", prefix="upstream/core/")


def verify_community_pytest_scope(root, report):
    verify_replay_checkout(report)
    by_replay = {}
    declarations = defaultdict(set)
    for replay in report["replays"]:
        require(replay["runner"] == "pytest", "File scope witnesses must be Pytest results")
        observed, passed = passing_pytest_selectors(root, replay)
        by_replay[replay["junit"]["path"]] = observed
        for path, names in passed.items():
            declarations[path].update(names)
    tests = {path: receipt for path, receipt in report["files"].items() if path.startswith("tests/")}
    verify_reviewed_pytest_declarations(root, tests, declarations, edition="community")
    for path, receipt in report["files"].items():
        if path.startswith(("src/", "scripts/")):
            observed = set().union(*(by_replay[replay] for replay in receipt["replays"]))
            require(receipt["cases"] and set(receipt["cases"]) <= observed,
                    f"Missing executed file scope witnesses for {path}")
        if path.startswith("scripts/"):
            tested_blob = git("rev-parse", f"{report['test_source']}:{path}").decode().strip()
            require(tested_blob == receipt["candidate_blob"], f"Replay script differs from the reviewed source: {path}")


def verify_release_workflow_scope(root, report):
    path = ".github/workflows/ci.yml"
    receipt = report["files"][path]
    raw = git("show", f"HEAD:{path}").replace(b"\r\n", b"\n")
    digest = sha256(raw).hexdigest()
    proof = json.loads(verify_file(root, report["workflow_evidence"]["grafx_source"]).read_bytes())
    require(proof["workflow_git_blob"] == receipt["candidate_blob"]
            and proof["working_tree_sha256_lf"] == digest,
            "The pinned Grafx CI check refers to a different workflow")
    require(proof["pytest_suites"] == ["tests", "upstream/core/tests"]
            and proof["results"]["no-source"]["exit"] == 1
            and proof["results"]["pinned-source"]["exit"] == 0,
            "The CI prerequisite replay must exercise both test shard selections")
    bootstrap = json.loads(verify_file(root, report["workflow_evidence"]["bootstrap_compatibility"]).read_bytes())
    bootstrap_source = bootstrap["source_commit"]
    require(bootstrap["workflow_git_blob"] == git("rev-parse", f"{bootstrap_source}:{path}").decode().strip()
            and bootstrap["build_git_blob"] == git("rev-parse", "HEAD:build.sh").decode().strip()
            and bootstrap["frontend_lock_git_blob"] ==
            git("rev-parse", "HEAD:frontend/package-lock.json").decode().strip(),
            "The npm and Core fixture replays refer to different build inputs")
    require(bootstrap["npm"]["replays"]["11.19.1"]["exit"] == 1
            and bootstrap["npm"]["replays"]["exec-proof"]["exit"] == 0
            and bootstrap["python"]["isolated_passed"] == 12
            and bootstrap["dispatch"]["stopped_before_frontend_and_wheel_build"],
            "The CI bootstrap review lost an installation or isolation witness")
    filesystem = json.loads(verify_file(root, report["workflow_evidence"]["runner_filesystem"]).read_bytes())
    r4_guard = filesystem["r4_scope_guard"]
    guard_path = "frontend/src/lib/__tests__/r4ScopeGuard.test.ts"
    filesystem_source = filesystem["workflow_source_commit"]
    require(filesystem["workflow_git_blob"] == git("rev-parse", f"{filesystem_source}:{path}").decode().strip()
            and r4_guard["pinned_worktrees"] == {edition: pin[1] for edition, pin in BASELINES.items()}
            and r4_guard["guard_git_blob"] == git("rev-parse", f"HEAD:{guard_path}").decode().strip()
            == git("rev-parse", f"{BASELINES['community'][1]}:{guard_path}").decode().strip()
            and r4_guard["clean_checks_passed"] == r4_guard["dirty_controls_rejected"] == 2,
            "The retained R4 checks must use the tagged repositories and reject out-of-scope fixture changes")
    require(filesystem["pytest_retention"]["observed"] == {
        "all": ["failed fixture", "successful fixture"], "failed": ["failed fixture"],
    }, "The pytest storage policy must keep the failure artifacts and release the successful fixtures")
    legacy_setup = (
        b"          # The retained R4 tests resolve their original Windows checkout paths here.\n"
        b"          legacy_root=\"$RUNNER_TEMP/r4-paths/Projetos/Techridy\"\n"
        b"          mkdir -p \"$legacy_root\"\n"
        b"          git worktree add --detach \"$legacy_root/okto_labs_pulse_core\" refs/tags/upstream/core/v0.4.3\n"
        b"          git worktree add --detach \"$legacy_root/okto_labs_pulse_community\" refs/tags/upstream/community/v0.4.3\n"
        b"          ln -sT -- \"$RUNNER_TEMP/r4-paths\" 'frontend/D:'\n"
        b"          trap 'rm -f -- frontend/D:' EXIT\n"
    )
    frontend_command = b"          npm --prefix frontend test\n"
    pytest_flags = b"          pytest_args=(-x -v --tb=short -m 'not e2e and not stress')\n"
    pytest_storage = (
        b'          export TMPDIR="$RUNNER_TEMP/pytest"\n'
        b'          mkdir -p "$TMPDIR"\n'
        b'          df -h "$TMPDIR"\n'
        b"          pytest_args=(-x -v --tb=short -m 'not e2e and not stress' -o tmp_path_retention_policy=failed)\n"
    )
    prior_workflow = git("show", f"{bootstrap_source}:{path}").replace(b"\r\n", b"\n")
    qualified_workflow = git("show", f"{filesystem_source}:{path}").replace(b"\r\n", b"\n")
    require(prior_workflow.count(frontend_command) == prior_workflow.count(pytest_flags) == 1
            and qualified_workflow == prior_workflow.replace(frontend_command, legacy_setup + frontend_command, 1)
            .replace(pytest_flags, pytest_storage, 1),
            "The CI fixture and storage setup must preserve the previously qualified workflow commands")
    before, _, qualified_jobs = qualified_workflow.partition(b"  python-tests:\n")
    _, build_marker, qualified_build = qualified_jobs.partition(b"  build-verify:\n")
    current_before, python_marker, current_jobs = raw.partition(b"  python-tests:\n")
    python_job, current_build_marker, current_build = current_jobs.partition(b"  build-verify:\n")
    previous_group = b"  group: ci-${{ github.workflow }}-${{ github.ref }}\n"
    community_group = previous_group.rstrip(b"\n") + b"-community-shards-ubuntu24\n"
    require(python_marker and before.count(previous_group) == 1
            and before.replace(previous_group, community_group, 1) == current_before
            and build_marker == current_build_marker,
            "The CI jobs must retain the qualified triggers and permissions with a separate Community matrix group")
    require(python_job.count(b"    runs-on: ubuntu-24.04\n") == 1,
            "The CI tests require an Ubuntu image supported by the locked Playwright")
    docker_step = b"      - uses: docker/setup-buildx-action@v4\n"
    app_job, docker_setup, docker_build = qualified_build.partition(docker_step)
    image_job = (
        b"  image-verify:\n"
        b"    name: Build the local Docker image\n"
        b"    runs-on: ubuntu-latest\n"
        b"    timeout-minutes: 180\n\n"
        b"    steps:\n"
        b"      - uses: actions/checkout@v7\n"
        b"        with:\n"
        b"          persist-credentials: false\n\n"
        b"      - name: Show available disk space\n"
        b"        run: df -h /\n\n"
    )
    require(docker_setup and current_build == app_job.replace(
        b"Verify the frontend, installed wheel and container", b"Verify the frontend and installed wheel", 1
    ) + image_job + docker_step + docker_build,
            "The frontend, installed wheel and image commands must run unchanged across separate runner disks")
    shard_report = json.loads(verify_file(root, report["workflow_evidence"]["core_shards"]).read_bytes())
    core_shards = shard_report["core_shards"]
    test_trees = {suite: git("rev-parse", f"HEAD:{suite}").decode().strip() for suite in ("upstream/core/tests", "tests")}
    require(shard_report["workflow_git_blob"] == receipt["candidate_blob"]
            and shard_report["python_job_sha256"] == sha256(python_job).hexdigest()
            and shard_report["test_trees"] == test_trees
            and [shard["shard"] for shard in core_shards] == list(range(1, 9))
            and sum(shard["cases"] for shard in core_shards) ==
            shard_report["original_core_cases"] == shard_report["assigned_core_cases"] == 15845
            and shard_report["original_core_node_ids_sha256"] == shard_report["assigned_core_node_ids_sha256"]
            and shard_report["core_duplicate_cases"] == 0
            and shard_report["isolated_rkg01_cases"] == 12,
            "The Python workflow shards must select every previously collected Core case once")
    community = shard_report["community_shards"]
    require([shard["shard"] for shard in community["shards"]] == list(range(1, 5))
            and sum(shard["cases"] for shard in community["shards"]) ==
            community["original_cases"] == community["assigned_cases"] == 8001
            and community["original_case_ids_sha256"] == community["assigned_case_ids_sha256"]
            and community["duplicate_cases"] == 0 and community["empty_sessions"] == 0,
            "The Python workflow shards must select every previously collected Community case once")
    batches = shard_report["session_batches"]
    require(batches["same_modules_in_order_per_shard"] and batches["separate_session_directories"]
            and batches["temporary_directories_released"] and batches["continued_after_failed_batch"]
            and batches["reported_failed_batch_status"] != 0,
            "The Python workflow must retain its test selection and report failures across isolated sessions")
    refinement = batches["refinement_db_isolation"]
    require(refinement["shared_session_failures"] == 1 and refinement["isolated_session_passes"] == 12
            and refinement["module_is_one_separate_command"],
            "The retained Refinement integration tests require their own session database")
    readiness = batches["readiness_ui_bootstrap"]
    require(readiness["configured_shard"] == 1 and readiness["npm_version"] == "11.6.1"
            and readiness["browser"] == "chromium" and readiness["frontend_scenarios_passed"] == 4
            and readiness["propagated_setup_exit"] != 0 and readiness["continued_after_failed_setup"],
            "The retained Readiness scenarios require the locked frontend and browser on their own shard")
    frontend = read_json(root, "inventory/r5-tagged-frontend-inventory-replay.json")
    require(frontend["source_hashes"][path] == digest,
            "The frontend workflow replay refers to a different source")
    verify_file(root, frontend["workflow_shell_replay"])
    required_commands = (
        "Verify the frontend and installed wheel",
        "Build the local Docker image",
        "python -B scripts/verify_lite_inventory.py",
        "python -B scripts/verify_lite_file_delta.py --candidate HEAD --check",
        "python -B scripts/audit_lite_declarations.py --candidate HEAD --check",
        "tmp_path_retention_policy=failed",
        'isolated="$SUITE/test_cognitive_effectiveness_inventory_rkg01.py"',
        'UV_PROJECT_ENVIRONMENT="$test_root/venv" uv sync --no-cache --locked --extra dev',
        'TMPDIR="$session" "$test_root/venv/bin/python" -m pytest "${pytest_args[@]}" "$@"',
        'run_tests "$isolated"',
        'job_shard="$COMMUNITY_SHARD"',
        'batch=("${selected[@]:offset:batch_size}")',
        'run_tests "$clean_db_module"',
        "npm ci --ignore-scripts --prefer-offline --no-audit --no-fund",
        "npm exec -- playwright install --with-deps chromium",
        'bash build.sh --out-dir "$RUNNER_TEMP/lite-dist"',
        "npm --prefix frontend test",
        "uv pip sync --require-hashes",
        "uv pip check",
        "scripts/smoke_lite_wheel.py",
        "target: local-runtime",
        "push: false",
    )
    workflow = raw.decode("utf-8")
    require(all(command in workflow for command in required_commands),
            "The R5 workflow no longer runs its reviewed preservation checks")


def verify_startup_storage_scope(root, report):
    verify_community_pytest_scope(root, report)
    smoke = report["installed_smoke"]
    verify_replay_source(root, smoke["runner"])
    result = json.loads(verify_file(root, smoke["result"]).read_bytes())
    require(smoke["original_databases_used"] is False
            and result["provenance"]["wheel_sha256"] == report["wheel_sha256"]
            and result["version"] == "pulse-lite 0.4.3"
            and result["runtime"]["tools"] == 19 and result["runtime"]["resources"] == 8
            and all(result[key] is True for key in ("init", "restart", "preserved_unmarked_store", "cold_board_deletion_verified",
                    "sqlite_backup_verified", "full_backup_verified", "full_backup_restored"))
            and all(result["runtime"][key] is True for key in ("authenticated_project_read", "board_graph_ready",
                    "created_project_graph_ready")), "Missing installed startup and recovery results")

    migration = report["installed_migration"]
    verify_replay_source(root, migration)
    record = read_json(root, migration["path"])
    cli, = (source for source in record["source_files"] if source["candidate_path"] == "src/pulse_lite/cli.py")
    require(cli["candidate_blob"] == report["files"]["src/pulse_lite/cli.py"]["candidate_blob"],
            "Installed upgrade-copy evidence evaluated a different CLI")


def verify_installed_operations_scope(root, report):
    verify_community_pytest_scope(root, report)
    evidence = report["installed_operations"]
    for release in evidence["installed_release"]:
        installed = json.loads(verify_file(root, release).read_bytes())
        require(installed["wheel_sha256"] == report["wheel_sha256"], "Recovery used a different wheel")

    matrix = json.loads(verify_file(root, evidence["runtime_matrix"]).read_bytes())
    sqlite = matrix["sqlite"]
    require(matrix["status"] == "passed" and matrix["kg_parity"]["fail_closed"]
            and not matrix["kg_parity"]["mismatches"]
            and sqlite["concurrency"]["hash_identical_to_single"]
            and sqlite["crash_resume"]["logical_sha256"] == sqlite["fresh"]["logical_sha256"]
            and sqlite["incompatible_storage"]["byte_identical"]
            and sqlite["incompatible_storage"]["sidecars_unchanged"]
            and sqlite["non_sqlite"]["rejected"], "Missing installed runtime matrix gates")

    smoke = json.loads(verify_file(root, evidence["offline_smoke"]).read_bytes())
    require(smoke["gate_report"]["status"] == "passed"
            and smoke["core_version"] == smoke["community_version"] == "0.4.3"
            and all(smoke["checks"][name]["status"] == "passed" for name in (
                "cli", "composition", "imports", "install", "mcp", "routes", "seed",
            )), "Missing installed preservation smoke checks")


def verify_reviewer_recheck(root, report):
    recheck = report["reviewer_guide_recheck"]
    verify_release_identity(root, recheck)
    tree = tree_files("HEAD")
    guides = [record for record in report["qualified"].values()
              if record.get("authorized_delta") and record.get("wheel_member")]
    blobs = read_blobs({guide["candidate_blob"] for guide in guides})
    require(len(guides) == recheck["files"], "The packaged reviewer guide count changed")
    for guide in guides:
        require(tree[guide["candidate_path"]][1] == guide["candidate_blob"]
                and sha256(blobs[guide["candidate_blob"]]).hexdigest() == guide["payload_sha256"],
                f"Packaged reviewer guide differs from current Git: {guide['candidate_path']}")
    verify_passing_replays(root, recheck["replays"], tree)


def verify_packaged_file_review(root, report, deltas, *, frontend_runtime=False, browser_tests=False):
    verify_release_identity(root, report)
    tree = tree_files("HEAD")
    case_names = verify_passing_replays(root, report["replays"], tree)
    suites = {suite["junit"]["path"]: suite for suite in report["replays"]}
    require(suites and len(suites) == len(report["replays"]), "Duplicate packaged file replays")
    files = report["files"]
    reviewed = {receipt["id"] for receipt in files.values()}
    require(len(reviewed) == len(files) and reviewed == set(reported_file_reviews(files, deltas)),
            "Packaged file review has incomplete Git receipts")
    for path, receipt in files.items():
        require(deltas[receipt["id"]]["candidate_path"] == path
                and deltas[receipt["id"]]["authority"] == receipt["authority"]
                and set(receipt["replays"]) <= suites.keys()
                and (receipt["replays"] or (frontend_runtime and receipt["file_observations"])),
                f"Packaged file review lacks scope or replay evidence: {path}")
        if not browser_tests and (path.startswith(("tests/", "upstream/core/tests/", "frontend/tests/"))
                                  or "/__tests__/" in path):
            require(any(path in suites[replay]["files"] for replay in receipt["replays"]),
                    f"The retained test source is absent from its replay: {path}")
    packaged = report["packaged_sources"]
    require(packaged.keys() == {path for path in files if path.startswith("src/")},
            "Packaged sources differ from reviewed runtime files")
    blobs = read_blobs({files[path]["candidate_blob"] for path in packaged})
    for path, payload in packaged.items():
        source = blobs[files[path]["candidate_blob"]].replace(b"\r\n", b"\n")
        require(payload["wheel_member"] == path.removeprefix("src/")
                and sha256(source).hexdigest() == payload["sha256_lf"], f"Packaged source differs: {path}")
    for reference in report["installed_replay_references"]:
        verify_replay_source(root, reference)
    for observation in report.get("test_failure_observations", []):
        path = observation["source_path"]
        tested = tree_files(observation["source_commit"])
        require(tested[path][1] == observation["source_blob"] and path in files
                and tested[path][1] != tree[path][1]
                and observation["resolved_by"] in files[path]["replays"],
                f"A resolved test failure lacks matching before and after sources: {path}")
        cases = ElementTree.parse(verify_file(root, observation["junit"])).findall(".//testcase")
        owner = path.removesuffix(".py").replace("/", ".")
        if "test_class" in observation:
            owner += "." + observation["test_class"]
        require(len(cases) == 1 and cases[0].get("classname") == owner
                and cases[0].get("name") == observation["case"] and cases[0].find("failure") is not None,
                f"Test failure observation has no matching replay: {path}")
    for outcome in report.get("behavior_observations", []):
        verify_file(root, outcome)
    verify_frontend_test_renames(files, case_names)
    if frontend_runtime:
        verify_frontend_runtime_witnesses(report, root, suites, case_names)
    if browser_tests:
        verify_browser_file_scope(root, report, suites, case_names, tree)


def build_file_review_index(root: Path, matrix):
    deltas = pinned_file_deltas(root, matrix)
    strict = read_json(root, FILE_REVIEW)
    strict_reviews = set(reported_file_reviews(strict, deltas))
    recorded_strict = {identity for identity, row in deltas.items() if row["matching_file_review"] == "true"}
    require(strict_reviews == recorded_strict, "The consolidated file review lost a strict file receipt")
    links = defaultdict(set)
    for relative in FILE_REPORTS:
        reviewed = read_json(root, relative)
        if relative == FIXTURE_DELTAS:
            require(reviewed["product_source"] == read_json(root, WORKFLOWS)["product_source"],
                    "The retained fixture replay refers to another product source")
            verify_retained_fixture_deltas(root, deltas, reviewed)
        if relative == PACKAGED_GUIDES:
            verify_reviewer_recheck(root, reviewed)
        if relative in {RETAINED_ROUTES, GRAPH_AND_PLANNING, NATIVE_DELIVERY,
                        LIFECYCLE_DELIVERY, MERMAID_AND_CREDENTIALS, FRONTEND_TESTS, FRONTEND_RUNTIME,
                        CORE_BEHAVIORAL_TESTS, STARTUP_STORAGE, RESOURCE_LINEAGE, DELIVERY_CURRENTNESS,
                        KNOWLEDGE_OPERATIONS, POLICY_LIFECYCLE, RETAINED_TRANSPORTS, BROWSER_FILE_SCOPE,
                        INSTALLED_OPERATIONS, RETAINED_UI_RUNTIME, RETAINED_OPERATIONS, FINAL_RUNTIME}:
            verify_packaged_file_review(root, reviewed, deltas,
                                        frontend_runtime=relative in {FRONTEND_RUNTIME, RETAINED_UI_RUNTIME},
                                        browser_tests=relative == BROWSER_FILE_SCOPE)
        if relative == CORE_BEHAVIORAL_TESTS:
            verify_core_behavioral_test_scope(root, reviewed)
        if relative == STARTUP_STORAGE:
            verify_startup_storage_scope(root, reviewed)
        if relative == INSTALLED_OPERATIONS:
            verify_installed_operations_scope(root, reviewed)
        if relative == RETAINED_UI_RUNTIME:
            verify_replay_checkout(reviewed)
        if relative in {RESOURCE_LINEAGE, DELIVERY_CURRENTNESS, KNOWLEDGE_OPERATIONS, POLICY_LIFECYCLE,
                        RETAINED_TRANSPORTS, RETAINED_OPERATIONS, FINAL_RUNTIME}:
            verify_community_pytest_scope(root, reviewed)
        if relative == FINAL_RUNTIME:
            verify_release_workflow_scope(root, reviewed)
        for identity in reported_file_reviews(reviewed, deltas):
            links[identity].add(relative)
        if relative == CORE_DISTRIBUTION:
            delegated = reviewed["review"]["previous_reviews"]
            require(delegated.keys() <= deltas.keys(), "Delegated Core test review refers to an unknown delta")
            for identity, proof in delegated.items():
                require((root / proof).is_file(), f"Missing delegated Core test evidence: {identity}")
                links[identity].update((relative, proof))

    rows = []
    pending = Counter()
    for identity, delta in sorted(deltas.items()):
        record = {field: delta[field] for field in FIELDS[:-2]}
        evidence = links[identity]
        if identity in strict_reviews:
            state = "strict_file_review"
            evidence.add(FILE_REVIEW)
        elif evidence:
            state = "scoped_file_review"
        else:
            state = "review_pending"
            pending[delta["authority"]] += 1
        record.update(review_state=state, evidence=json.dumps(sorted(evidence), separators=(",", ":")))
        rows.append(record)
    counts = Counter(row["review_state"] for row in rows)
    return rows, {"changed_file_rows": len(rows), "by_review_state": dict(counts),
                  "pending_by_authority": dict(sorted(pending.items()))}


def verify_file_review_index(root: Path, matrix):
    expected, counts = build_file_review_index(root, matrix)
    with (root / INDEX).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == list(FIELDS), "Invalid A04 file index columns")
        require(list(reader) == expected, "The A04 file index differs from its source receipts")
    return counts
