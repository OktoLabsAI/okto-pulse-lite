"""Bind Gate Matrix references to the two pinned Python source trees."""

from argparse import ArgumentParser
import ast
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from audit_lite_declarations import source_declarations
from lite_baseline_inventory import BASELINES, FUNCTIONS, REVIEW_TERMS, git, tree_files, write_json
from lite_baseline_rest_handlers import REPORT as REST_HANDLER_BINDINGS
from lite_delivery_readiness_inventory import verify_delivery_readiness_inventory
from lite_evidence_gate_inventory import verify_evidence_gate_inventory
from lite_final_gate_candidate_inventory import verify_final_gate_candidate_inventory
from lite_gate_call_inventory import verify_gate_candidate_call_paths
from lite_governance_gate_inventory import verify_governance_gate_inventory
from lite_kg_recovery_gate_inventory import verify_kg_recovery_gate_inventory
from lite_operational_gate_inventory import ARCHITECTURE_FIRST_START
from lite_projection_gate_inventory import verify_projection_gate_inventory
from lite_resource_gate_inventory import verify_resource_gate_inventory
from lite_validation_gate_inventory import verify_validation_gate_inventory
from lite_sdlc_transition_census import TRANSITION_GATE_PREFIX
from verify_lite_file_delta import destination, read_blobs
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


REPORT = "inventory/r5-gate-source-references.json"
CANDIDATE_BINDINGS = "inventory/r5-gate-candidate-bindings.json"
TEST_EXECUTION = "inventory/r5-gate-test-execution.json"
SCHEMAS = "src/okto_pulse/core/models/schemas.py"
GATE_REPLAY_INPUTS = ("src", "frontend", "tests", "upstream/core/tests", "contracts", "pyproject.toml", "uv.lock")
PLANNING_GATE_PREFIX = "gate_contract:spec_planning_"
PLANNING_READINESS_PATH = "src/okto_pulse/core/services/spec_planning_readiness.py"
PLANNING_SERVICE_PATH = "src/okto_pulse/core/services/main.py"
PLANNING_RESOURCE_PATH = "src/okto_pulse/core/services/resource_gate.py"
PLANNING_COVERAGE_TEST = (
    "test_baseline:core:tests/test_spec_validation_composition.py"
    "#test_native_coverage_readiness_matches_promotion_and_rollback"
)
PLANNING_RESOURCE_TEST = (
    "test_baseline:community:tests/test_spec_planning_resource_parity.py"
    "#test_native_resource_readiness_matches_public_promotions"
)
PLANNING_COVERAGE_FIELDS = {
    "acceptance_coverage": "acceptance_criteria",
    "test_card_coverage": "test_scenarios",
    "business_coverage": "functional_requirements",
    "technical_coverage": "technical_requirements",
    "contract_coverage": "api_contracts",
    "integration_coverage": "integration_requirements",
    "observability_coverage": "observability_requirements",
    "decision_verification": "decisions",
}
PLANNING_TESTS = {
    **{gate: (PLANNING_COVERAGE_TEST, (f"{field}-{gate}-",))
       for gate, field in PLANNING_COVERAGE_FIELDS.items()},
    "task_requirement_links": (
        "test_baseline:core:tests/test_task_requirement_link_gate.py"
        "#test_spec_gate_lists_normal_cards_without_requirement_links", (),
    ),
    "code_evidence": (
        "test_baseline:core:tests/test_spec_planning_readiness.py"
        "#test_code_evidence_summary_preserves_native_integrity_even_with_skip", (),
    ),
    "requirement_lint": (
        "test_baseline:community:tests/test_spec_planning_lint_parity.py"
        "#test_native_lint_readiness_and_public_promotions", (),
    ),
    "policy_compliance": (
        "test_baseline:community:tests/test_spec_planning_policy_parity.py"
        "#test_native_policy_readiness_and_public_promotions", (),
    ),
    "architecture": (PLANNING_RESOURCE_TEST, ("architecture_missing-", "architecture_na-", "architecture_off-")),
    "resource_coverage": (PLANNING_RESOURCE_TEST, ("uncovered_mockup-",)),
}


def planning_test_references(tests):
    references = {}
    for gate, (identity, _) in PLANNING_TESTS.items():
        row = tests[identity]
        references[gate] = [f"{row['repository']}:{row['path']}:{row['line']}"]
    return references


def planning_native_rules(read):
    """Inventory the native callbacks and direct guards in the pinned planning gates."""
    sources = {}
    for path in (PLANNING_READINESS_PATH, PLANNING_SERVICE_PATH, PLANNING_RESOURCE_PATH):
        text = read(path).decode("utf-8-sig")
        sources[path] = text, ast.parse(text)
    text, readiness = sources[PLANNING_READINESS_PATH]
    registry, = (item.value for item in readiness.body if isinstance(item, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == "PLANNING_COVERAGE_CHECKS"
                         for target in item.targets))
    dispatcher, = (item for item in readiness.body
                   if isinstance(item, ast.AsyncFunctionDef) and item.name == "require_planning_coverage")
    loop, = (item for item in dispatcher.body if isinstance(item, ast.For))
    qualification, = (item for item in loop.body if isinstance(item, ast.If))
    invocation, = (item for item in loop.body if isinstance(item, ast.Expr))
    projection, = (item for item in readiness.body
                   if isinstance(item, ast.AsyncFunctionDef) and item.name == "read_spec_planning_readiness")
    coverage_projection, = (item for item in projection.body if isinstance(item, ast.For)
                            and isinstance(item.iter, ast.Name) and item.iter.id == "PLANNING_COVERAGE_CHECKS")
    read_default, read_adjustment, read_call = coverage_projection.body
    read_options = {item.arg: ast.get_source_segment(text, item.value)
                    for item in read_call.value.value.keywords if item.arg in {"enabled", "applicable"}}
    observers = {
        call.args[0].value: call
        for call in ast.walk(projection)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "observe"
        and call.args and isinstance(call.args[0], ast.Constant)
    }

    def method(path, owner, name):
        definition, = (item for item in sources[path][1].body if isinstance(item, ast.ClassDef) and item.name == owner)
        result, = (item for item in definition.body if isinstance(item, FUNCTIONS) and item.name == name)
        return result

    def implementation(path, owner, name):
        node = method(path, owner, name)
        source = sources[path][0]
        body = ast.get_source_segment(source, node)
        guards = [
            {"line": branch.lineno, "when": ast.get_source_segment(source, branch.test),
             "result": type(statement).__name__.lower()}
            for branch in sorted((item for item in ast.walk(node) if isinstance(item, ast.If)), key=lambda item: item.lineno)
            for statement in branch.body if isinstance(statement, (ast.Raise, ast.Return))
        ]
        return {"symbol": f"{owner}.{name}", "source": f"core:{path}:{node.lineno}",
                "sha256": sha256(body.encode()).hexdigest(), "direct_guard_exits": guards}

    rules = {}
    for entry in registry.elts:
        key, callback, entity_skip, content_field = ast.literal_eval(entry)
        rules[key] = {
            "coverage_registry": f"core:{PLANNING_READINESS_PATH}:{entry.lineno}",
            "registry_arguments": {"callback": callback, "entity_skip": entity_skip, "content_field": content_field},
            "writer_dispatch": {
                "location": f"core:{PLANNING_READINESS_PATH}:{invocation.lineno}",
                "skip_when": ast.get_source_segment(text, qualification.test),
                "call": ast.get_source_segment(text, invocation),
            },
            "read_projection": {
                "location": f"core:{PLANNING_READINESS_PATH}:{read_call.lineno}",
                "enabled_default": ast.get_source_segment(text, read_default.value),
                "enabled_adjustment": ast.get_source_segment(text, read_adjustment),
                "conditions": read_options,
            },
            "dependencies": [implementation(PLANNING_SERVICE_PATH, "CardService", callback)],
        }
    rules["task_requirement_links"]["dependencies"].append(
        implementation(PLANNING_SERVICE_PATH, "CardService", "_board_skips_task_requirement_link_gate")
    )
    additional = {
        "requirement_lint": (PLANNING_SERVICE_PATH, "SpecService", ("require_planning_lint", "_enforce_spec_requirement_lint_gate")),
        "policy_compliance": (PLANNING_SERVICE_PATH, "GuidelineService", ("preview_policy_transition",)),
        "architecture": (PLANNING_RESOURCE_PATH, "ResourceGateService",
                         ("is_spec_architecture_required_for_validation", "validate_or_raise_spec_architecture_validation_resource")),
        "resource_coverage": (PLANNING_RESOURCE_PATH, "ResourceGateService",
                              ("is_spec_resource_task_coverage_required", "validate_or_raise_spec_resource_task_coverage")),
    }
    for key, (path, owner, methods) in additional.items():
        call = observers[key]
        rules[key] = {
            "read_projection": {
                "location": f"core:{PLANNING_READINESS_PATH}:{call.lineno}",
                "callback": ast.get_source_segment(text, call.args[2]),
                "conditions": {item.arg: ast.get_source_segment(text, item.value)
                               for item in call.keywords if item.arg in {"enabled", "applicable"}},
            },
            "dependencies": [implementation(path, owner, name) for name in methods],
        }
    return rules


def setting_source(row, schemas, declarations, blob, lexical_names):
    model = "BoardSettings"
    *parents, field = row["setting"].split(".")
    for parent in parents:
        model = schemas[model]["properties"][parent]["$ref"].removeprefix("#/components/schemas/")
    pointer = f"inventory/baseline-openapi.json#/components/schemas/{model}/properties/{field}"
    if row["schema"] != pointer or json.loads(row["baseline_contract"]) != schemas[model]["properties"][field]:
        raise ValueError(f"Gate Matrix field does not match the tagged schema: {row['id']}")
    model_node, = declarations[model]
    fields = [
        node for node in model_node.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == field
    ]
    if len(fields) != 1:
        raise ValueError(f"Missing or ambiguous tagged Python field {model}.{field}")
    node, = fields
    return {"model": model, "field": field, "annotation": ast.unparse(node.annotation),
            "reference": f"core:{SCHEMAS}:{node.lineno}", "git_blob": blob, "lexical_lookup": field in lexical_names}


def build_gate_source_inventory(gates, candidates, tests, schemas):
    exact_planning_references = planning_test_references(tests)
    sources = {}
    for edition, pin in BASELINES.items():
        sources[edition] = {
            path: blob for path, (_, blob, _) in tree_files(pin[1]).items()
            if path.startswith(("src/", "tests/")) and path.endswith(".py")
        }
    blobs = read_blobs({blob for files in sources.values() for blob in files.values()})
    settings = {key: row for key, row in gates.items() if key.startswith("board_setting:")}
    setting_names = schemas["BoardSettings"]["properties"].keys() | schemas["CodeTraceabilitySettings"]["properties"].keys()
    mentions = {
        name: {"service_reference_candidates": set(), "test_reference_candidates": set()}
        for name in setting_names
    }
    pattern = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, setting_names))) + r")\b")
    for edition, files in sources.items():
        for path, blob in files.items():
            field = "test_reference_candidates" if path.startswith("tests/") else "service_reference_candidates"
            for line, text in enumerate(blobs[blob].decode("utf-8-sig").splitlines(), 1):
                for name in set(pattern.findall(text)):
                    mentions[name][field].add(f"{edition}:{path}:{line}")

    schema_blob = sources["core"][SCHEMAS]
    schema_declarations = source_declarations(blobs[schema_blob], SCHEMAS)
    setting_counts = {}
    for key, row in settings.items():
        name = row["setting"].rsplit(".", 1)[-1]
        verified = {}
        for field in ("service_reference_candidates", "test_reference_candidates"):
            observed = mentions[name][field] if name in mentions else set()
            references = json.loads(row[field])
            if len(references) != len(observed) or set(references) != observed:
                missing = sorted(observed - set(references))[:3]
                extra = sorted(set(references) - observed)[:3]
                raise ValueError(f"Tagged settings references differ for {key} {field}: missing {missing}, extra {extra}")
            verified[field] = len(observed)
        setting_counts[key] = {
            **verified, "field_source": setting_source(row, schemas, schema_declarations, schema_blob, setting_names),
        }

    inventory_ids = defaultdict(list)
    for identity, row in (candidates | tests).items():
        location = row["repository"], row["path"], row["symbol"], int(row["line"])
        inventory_ids[location].append(identity)
    declarations = {}
    candidate_contracts = defaultdict(set)
    observations = Counter()

    def anchor(reference, contract):
        edition, _, tail = reference.partition(":")
        path, sep, line = tail.partition(":")
        if edition not in sources or path not in sources[edition]:
            raise ValueError(f"Gate reference does not identify tagged Python source: {reference}")
        location = edition, path
        blob = sources[edition][path]
        entry = {"reference": reference, "git_blob": blob}
        if not sep:
            observations["module_anchors"] += 1
            return entry
        if not line.isdecimal() or not 1 <= int(line) <= len(blobs[blob].splitlines()):
            raise ValueError(f"Gate reference is outside the tagged source: {reference}")
        if location not in declarations:
            declarations[location] = source_declarations(blobs[blob], path)
        line_number = int(line)
        owners = [
            (node.lineno, node.end_lineno, symbol)
            for symbol, nodes in declarations[location].items()
            for node in nodes
            if node.lineno <= line_number <= node.end_lineno
        ]
        if not owners:
            raise ValueError(f"Gate reference is outside any tagged declaration: {reference}")
        start, end, symbol = max(owners, key=lambda owner: (owner[0], -owner[1], owner[2]))
        ids = sorted(inventory_ids[edition, path, symbol, start])
        for identity in ids:
            if identity in candidates:
                candidate_contracts[identity].add(contract)
        observations["declaration_anchors"] += 1
        entry.update(declaration=symbol, declaration_line=start, declaration_end=end, inventory_ids=ids)
        return entry

    normalized = {}
    for key, row in gates.items():
        if not key.startswith("gate_contract:"):
            continue
        test_references = json.loads(row["test_reference_candidates"])
        if key.startswith(PLANNING_GATE_PREFIX):
            if test_references != exact_planning_references[key.removeprefix(PLANNING_GATE_PREFIX)]:
                raise ValueError(f"Planning test reference does not match its pinned declaration: {key}")
        normalized[key] = {
            "services": [anchor(ref, key) for ref in json.loads(row["service_reference_candidates"])],
            "tests": [anchor(ref, key) for ref in test_references],
        }

    return {
        "scope": "Exact tagged Python locations for normalized gate references and typed settings. The lexical scan covers the BoardSettings and CodeTraceabilitySettings property names in pinned Python source and tests. Nested Analytics and Flow Health fields have exact typed declarations.",
        "baseline_commits": {edition: pin[1] for edition, pin in BASELINES.items()},
        "normalized_contracts": normalized,
        "board_setting_mentions": setting_counts,
        "gate_candidate_anchors": {key: sorted(value) for key, value in sorted(candidate_contracts.items())},
        "counts": {
            "normalized_contracts": len(normalized),
            "declaration_anchors": observations["declaration_anchors"],
            "module_anchors": observations["module_anchors"],
            "board_settings": len(settings),
            "board_settings_with_lexical_lookup": sum(row["field_source"]["lexical_lookup"] for row in setting_counts.values()),
            "board_setting_service_mentions": sum(row["service_reference_candidates"] for row in setting_counts.values()),
            "board_setting_test_mentions": sum(row["test_reference_candidates"] for row in setting_counts.values()),
            "gate_candidates": len(candidates),
            "gate_candidates_with_direct_anchors": len(candidate_contracts),
        },
    }


def gate_candidate_bindings(root, candidates, source_report):
    """Join lexical candidates to independently inventoried tagged declarations."""
    rest = json.loads((root / REST_HANDLER_BINDINGS).read_bytes())["routes"]
    route_ids = defaultdict(list)
    for identity, row in rest.items():
        source = row["source"]
        route_ids["community", source["path"], source["line"]].append(identity)
    tool_ids = defaultdict(list)
    with (root / "inventory/mcp_tools.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            tool_ids["core", row["path"], row["handler"]].append((int(row["line"]), row["id"]))

    files = {edition: tree_files(pin[1]) for edition, pin in BASELINES.items()}
    paths = {(row["repository"], row["path"]) for row in candidates.values()}
    selected = {location: files[location[0]][location[1]][1] for location in paths}
    contents = read_blobs(set(selected.values()))
    declarations = {location: source_declarations(contents[blob], location[1])
                    for location, blob in selected.items()}
    contracts = source_report["gate_candidate_anchors"]
    records = {}
    for identity, row in sorted(candidates.items()):
        location = row["repository"], row["path"]
        line = int(row["line"])
        symbol = row["symbol"].partition("@")[0]
        matches = [node for node in declarations[location][symbol] if node.lineno == line]
        if len(matches) != 1 or not isinstance(matches[0], FUNCTIONS):
            raise ValueError(f"Gate candidate has no unique tagged function: {identity}")
        tokens = [match.group().lower() for match in REVIEW_TERMS.finditer(symbol)]
        if not tokens:
            raise ValueError(f"Gate candidate name has no recorded review term: {identity}")
        owner, separator, _ = symbol.rpartition(".")
        tagged_owner = None
        if separator:
            owners = [node for node in declarations[location][owner] if isinstance(node, ast.ClassDef)
                      and node.lineno < line <= node.end_lineno]
            if len(owners) != 1:
                raise ValueError(f"Gate candidate has no unique tagged class: {identity}")
            tagged_owner = {"class": owner, "line": owners[0].lineno,
                            "bases": [ast.unparse(base) for base in owners[0].bases]}
        declaration_key = (*location, line)
        declaration_lines = {line, *(node.lineno for node in matches[0].decorator_list)}
        # MCP inspection reports the start of decorated function source.
        tools = [tool for source_line, tool in tool_ids[*location, symbol] if source_line in declaration_lines]
        records[identity] = {
            "git_blob": selected[location], "review_terms": tokens, "owner": tagged_owner,
            "gate_contracts": contracts.get(identity, []), "rest_routes": sorted(route_ids[declaration_key]),
            "mcp_tools": sorted(tools),
        }

    # Direct REST/MCP names and policy anchors identify different layers of
    # the source. A name match by itself provides no policy interpretation.
    unbound = [record for record in records.values()
               if not (record["gate_contracts"] or record["rest_routes"] or record["mcp_tools"])]
    return {
        "scope": "Tagged functions selected by the gate inventory name filter, with class ownership and exact declaration links to the existing normalized gates, REST handlers and MCP catalog. Candidates without direct links still require semantic review.",
        "baseline_commits": source_report["baseline_commits"],
        "counts": {
            "candidates": len(records),
            "with_gate_contract": sum(bool(row["gate_contracts"]) for row in records.values()),
            "with_rest_routes": sum(bool(row["rest_routes"]) for row in records.values()),
            "with_mcp_tools": sum(bool(row["mcp_tools"]) for row in records.values()),
            "with_class_owner": sum(row["owner"] is not None for row in records.values()),
            "without_direct_links": len(unbound),
        },
        "candidates": records,
    }


def gate_test_bindings(source_report, tests, candidate):
    contracts = {
        gate: sorted({identity for anchor in row["tests"] for identity in anchor.get("inventory_ids", [])
                      if identity in tests and tests[identity]["runner"] == "pytest"})
        for gate, row in source_report["normalized_contracts"].items()
    }
    test_ids = sorted({identity for identities in contracts.values() for identity in identities})
    tree = tree_files(candidate)
    bindings = {}
    for identity in test_ids:
        row = tests[identity]
        edition = row["repository"]
        path = destination(edition, row["path"])
        bindings[identity] = {
            "edition": edition,
            "selector": f"{path}::{row['symbol'].replace('.', '::')}",
            "test_git_blob": tree[path][1],
        }
    return contracts, bindings


def gate_test_variants(bindings, report_paths):
    variants = {}
    for edition, path in report_paths.items():
        expected = {junit_identity(row["selector"]): identity for identity, row in bindings.items()
                    if row["edition"] == edition}
        for (owner, name), outcomes in observe_junit(path).items():
            key = (owner, name.partition("[")[0])
            if key not in expected or outcomes != ["passed"]:
                raise ValueError(f"Unexpected or nonpassing gate test: {owner}::{name}")
            variants.setdefault(expected[key], []).append(name)
    if variants.keys() != bindings.keys():
        raise ValueError(f"Missing gate test selectors: {sorted(bindings.keys() - variants.keys())}")
    return {identity: sorted(names) for identity, names in sorted(variants.items())}


def planning_gate_variants(contracts, variants):
    covered = {}
    assigned = defaultdict(list)
    for gate, (identity, prefixes) in PLANNING_TESTS.items():
        key = PLANNING_GATE_PREFIX + gate
        if contracts[key] != [identity]:
            raise ValueError(f"Planning gate lacks its exact test declaration: {key}")
        results = variants[identity]
        selected = [name for name in results if not prefixes or name.partition("[")[2].startswith(prefixes)]
        if not selected or any(not any(name.partition("[")[2].startswith(prefix) for name in selected)
                               for prefix in prefixes):
            raise ValueError(f"Planning gate lacks a passing case for each declared parameter: {key}")
        covered[key] = selected
        assigned[identity].extend(selected)
    for identity, cases in assigned.items():
        if sorted(cases) != variants[identity]:
            raise ValueError(f"Planning test cases must belong to exactly one gate: {identity}")
    return covered


def verify_gate_test_execution(root, source_report, tests, entries, *, verify_artifacts):
    report = json.loads((root / TEST_EXECUTION).read_bytes())
    release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    if (report["source_commit"] != release["lite_source_commit"] or report["wheel"] != release["lite_wheel"]
            or report["runner"] != "scripts/replay_lite_gate_matrix.py"):
        raise ValueError("Gate test execution used a different qualified release or runner")
    contracts, bindings = gate_test_bindings(source_report, tests, report["source_commit"])
    if report["contracts"] != contracts or report["bindings"] != bindings:
        raise ValueError("Gate test execution does not match the pinned test selectors and tested blobs")
    expected_links = {gate for gate, identities in contracts.items() if identities} | bindings.keys()
    linked = {identity for identity, row in entries.items() if TEST_EXECUTION in row["evidence"]}
    if linked != expected_links:
        raise ValueError("Gate test execution evidence is missing or linked beyond its selector scope")
    variants = report["passing_variants"]
    if variants.keys() != bindings.keys():
        raise ValueError("Gate test execution is missing observed selectors")
    for identity, results in variants.items():
        _, name = junit_identity(bindings[identity]["selector"])
        if (not results or results != sorted(set(results))
                or any(result.partition("[")[0] != name for result in results)
                or (name in results and len(results) != 1)):
            raise ValueError(f"Invalid gate test variants for {identity}")
    planning = planning_gate_variants(contracts, variants)
    if report["planning_gate_passing_variants"] != planning:
        raise ValueError("Planning gate results differ from their exact parameter variants")
    editions = {row["edition"] for row in bindings.values()}
    if report["runs"].keys() != editions:
        raise ValueError("Gate test execution is missing an edition")
    for edition, run in report["runs"].items():
        if run["source_commit"] != report["source_commit"] and git(
            "diff", "--name-only", run["source_commit"], report["source_commit"], "--", *GATE_REPLAY_INPUTS,
        ):
            raise ValueError(f"Reused gate test evidence has different product or test inputs: {edition}")
    if verify_artifacts:
        verify_file(root, report["wheel"])
        junit = {}
        for edition, run in report["runs"].items():
            selection = json.loads(verify_file(root, run["selection"]).read_bytes())
            expected = sorted(row["selector"] for row in bindings.values() if row["edition"] == edition)
            if selection[edition] != expected:
                raise ValueError(f"The replay used a different gate test selection for {edition}")
            if verify_file(root, run["exit"]).read_text().strip() != "0":
                raise ValueError(f"Gate test replay did not exit successfully for {edition}")
            installation = json.loads(verify_file(root, run["installation"]).read_bytes())
            if (installation["original_stores_used"] is not False or installation["edition"] != edition
                    or installation["source_commit"] != report["source_commit"] or installation["wheel"] != report["wheel"]
                    or installation["installed"]["wheel_sha256"] != report["wheel"]["sha256"]
                    or installation["installed"]["installed_member_count"] <= installation["installed"]["source_member_count"]):
                raise ValueError(f"Gate test replay used an unexpected installation for {edition}")
            verify_file(root, run["log"])
            junit[edition] = verify_file(root, run["junit"])
        if gate_test_variants(bindings, junit) != variants:
            raise ValueError("Gate test results differ from the JUnit evidence")
    architecture_cases = verify_architecture_first_start(root, report, entries, verify_artifacts=verify_artifacts)
    _, current = gate_test_bindings(source_report, tests, "HEAD")
    return {
        "contracts_with_exact_pytest_selectors": sum(bool(identities) for identities in contracts.values()),
        "contracts_without_exact_pytest_selectors": sum(not identities for identities in contracts.values()),
        "selectors": len(bindings),
        "passing_variants": sum(map(len, variants.values())),
        "architecture_first_start_passing_variants": architecture_cases,
        "planning_contracts_with_exact_variants": len(planning),
        "planning_passing_variants": sum(map(len, planning.values())),
        "sdlc_contracts_with_exact_selectors": sum(
            bool(identities) for gate, identities in contracts.items() if gate.startswith(TRANSITION_GATE_PREFIX)
        ),
        "test_selectors_with_unchanged_file": sum(current[identity] == row for identity, row in bindings.items()),
    }


def verify_architecture_first_start(root, gate_execution, entries, *, verify_artifacts):
    report = json.loads((root / ARCHITECTURE_FIRST_START).read_bytes())
    gate = "gate_contract:spec_architecture_classification"
    test_ids = gate_execution["contracts"][gate]
    variants = {identity: gate_execution["passing_variants"][identity] for identity in test_ids}
    linked = {identity for identity, row in entries.items() if ARCHITECTURE_FIRST_START in row["evidence"]}
    source_commit = gate_execution["source_commit"]
    if (report["gate_id"] != gate or linked != {gate, *test_ids}
            or report["baseline_commits"] != {edition: ref[1] for edition, ref in BASELINES.items()}
            or report["source_commit"] != source_commit or report["original_stores_used"] is not False
            or report["wheel_source_commit"] != source_commit or report["wheel"] != gate_execution["wheel"]
            or report["passing_variants"] != variants):
        raise ValueError("Architecture first-start evidence differs from its gate, sources, or replay")
    symbols = {
        "core/services/main.py": "SpecService.require_execution_contract_ready",
        "core/services/architecture_classification.py": "ArchitectureClassificationService.review",
    }
    sources = {path: git("show", f"{source_commit}:src/{path}") for path in symbols}
    expected = {path: {"symbol": symbol, "sha256": sha256(sources[path]).hexdigest()}
                for path, symbol in symbols.items()}
    if report["installed_members"] != expected:
        raise ValueError("Architecture first-start service hashes differ from the tested source")
    if verify_artifacts:
        with ZipFile(verify_file(root, report["wheel"])) as wheel:
            for path, source in sources.items():
                if wheel.read(path) != source:
                    raise ValueError(f"Architecture first-start wheel member differs from the tested source: {path}")
        harness = report["installed_harness"]
        if (harness["runner"] != gate_execution["runner"]
                or any(harness[f"{edition}_log"] != gate_execution["runs"][edition]["log"]
                       for edition in ("core", "community"))):
            raise ValueError("Architecture first-start evidence is detached from the Gate Matrix replay")
        fixture = verify_file(root, harness["core_conftest"]).read_text(encoding="utf-8")
        original = git("show", f"{source_commit}:upstream/core/tests/conftest.py").decode("utf-8")
        adjusted = original.replace('_CORE_SRC = Path(__file__).resolve().parents[3] / "src"',
                                    '_CORE_SRC = Path(importlib_util.find_spec("core").origin).resolve().parent.parent')
        adjusted = adjusted.replace('if checkout.edition == "community"\n    ),\n    None,\n)',
                                    'if checkout.edition == "community"\n    ),\n    _CORE_SRC,\n)')
        if fixture != adjusted:
            raise ValueError("The archived Core harness changed more than the installed module origins")
    return sum(map(len, variants.values()))


def verify_gate_source_inventory(root, gates, candidates, tests, entries, matrix, *, verify_artifacts):
    schemas = json.loads((root / "inventory/baseline-openapi.json").read_bytes())["components"]["schemas"]
    actual = build_gate_source_inventory(gates, candidates, tests, schemas)
    recorded = json.loads((root / REPORT).read_bytes())
    if recorded != actual:
        raise ValueError("Gate source references differ from the pinned Python trees")
    expected = gates.keys() | actual["gate_candidate_anchors"].keys()
    linked = {key for key, entry in entries.items() if REPORT in entry["evidence"]}
    if linked != expected:
        raise ValueError("Gate source evidence is missing or attached to an unrelated inventory row")
    bindings = gate_candidate_bindings(root, candidates, actual)
    if json.loads((root / CANDIDATE_BINDINGS).read_bytes()) != bindings:
        raise ValueError("Gate candidate bindings differ from the tagged declarations and registered surfaces")
    if {key for key, entry in entries.items() if CANDIDATE_BINDINGS in entry["evidence"]} != candidates.keys():
        raise ValueError("Gate candidate source evidence does not cover the exact candidate inventory")
    return {
        **actual["counts"],
        "candidate_bindings": bindings["counts"],
        "candidate_call_paths": verify_gate_candidate_call_paths(root, candidates, bindings, actual, entries),
        "governance_gate_review": verify_governance_gate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "validation_gate_review": verify_validation_gate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "evidence_gate_review": verify_evidence_gate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "projection_gate_review": verify_projection_gate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "kg_recovery_gate_review": verify_kg_recovery_gate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "final_candidate_review": verify_final_gate_candidate_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "resource_gate_review": verify_resource_gate_inventory(
            root, candidates, bindings, entries, verify_artifacts=verify_artifacts,
        ),
        "delivery_readiness_review": verify_delivery_readiness_inventory(
            root, candidates, bindings, matrix, entries, verify_artifacts=verify_artifacts,
        ),
        "direct_test_execution": verify_gate_test_execution(
            root, actual, tests, entries, verify_artifacts=verify_artifacts,
        ),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate-bindings", type=Path)
    args = parser.parse_args()

    def read(path):
        with Path(path).open(encoding="utf-8", newline="") as stream:
            return {row["id"]: row for row in csv.DictReader(stream)}

    schemas = json.loads(Path("inventory/baseline-openapi.json").read_bytes())["components"]["schemas"]
    candidates = read("inventory/gate_candidates.csv")
    report = build_gate_source_inventory(read("GATE_MATRIX.csv"), candidates, read("inventory/test_baseline.csv"), schemas)
    write_json(args.output, report)
    print(json.dumps(report["counts"]))
    if args.candidate_bindings:
        bindings = gate_candidate_bindings(Path.cwd(), candidates, report)
        write_json(args.candidate_bindings, bindings)
        print(json.dumps(bindings["counts"]))


if __name__ == "__main__":
    main()
