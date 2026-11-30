"""Verify paired installed lineage, Discovery and graph exploration observations."""

from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import re
from uuid import UUID

from verify_lite_planning_rest_replay import digest
from verify_lite_rest_regressions import CONTRACT_REPORTS, contract_only_operations_at, verify_replayed_test_plan
from verify_lite_standard_followups import verify_file
from verify_lite_standard_qualification import observe_junit


EVIDENCE = Path("inventory/r5-exploration-rest-replay.json")
LINEAGE = "api_routes:community:GET:/api/v1/boards/{board_id}/lineage"
COMMIT = re.compile(r"(?P<database>[0-9a-f]{32}):(?P<sequence>[0-9a-f]{16})")
TIMING_CASES = {"analytics.components", "exploration.history.initial"}


def observation_clock(value):
    stamp = datetime.fromisoformat(value)
    if stamp.year < 2025:
        raise ValueError("Expected a generated observation timestamp")
    return {"fixture_clock": True, "offset_aware": stamp.utcoffset() is not None}


def merge_observations(records):
    first = dict(records["first"])
    probe = first.pop("lineage.graph.dependencies")
    if probe["status"] != 422:
        raise ValueError("The noncanonical dependency view must be rejected")
    first["lineage.graph.invalid_view"] = probe
    return {**first, **records["first_completed"], **records["restart"],
            **records["projected_graph"], **records["native_fixture_reads"]}


def generated_identities(raw, identifiers):
    identities = dict(identifiers)
    for name in ("analytics.components", "analytics.peer"):
        for component in raw[name]["body"]["components"]:
            for node in component:
                if not re.fullmatch(r"entity_[0-9a-f]{24}", node["id"]):
                    raise ValueError("Invalid projected Entity identity")
                title = node["title"]
                label = title if not title.startswith("Board ") else "root " + identities[title[6:]]
                identities[node["id"]] = label
    for record in raw["history.commits.projected"]["body"]["entries"]:
        metadata = record["metadata"]
        if metadata and metadata["correlation_id"]:
            UUID(metadata["correlation_id"])
            identities[metadata["correlation_id"]] = "graph commit " + COMMIT.fullmatch(record["commit"])["sequence"]
    return identities


def normalize_value(value, identities, database):
    if isinstance(value, list):
        return [normalize_value(item, identities, database) for item in value]
    if isinstance(value, dict):
        return {normalize_value(key, identities, database): normalize_value(item, identities, database)
                for key, item in value.items()}
    if isinstance(value, str):
        token = COMMIT.fullmatch(value)
        if token:
            if token["database"] != database:
                raise ValueError("The reported commit is from a foreign native graph")
            return "<fixture database>:" + token["sequence"]
        for key, label in identities.items():
            value = value.replace(key, f"<{label}>")
    return value


def runtime_round_trips(raw, native):
    restarted = {name for name in raw if name.endswith(".restart")}
    if len(restarted) != 19:
        raise ValueError("Expected all 19 installed restart reads")
    for name in restarted:
        before, after = (deepcopy(raw[label]) for label in (name.removesuffix(".restart"), name))
        for case in (before, after):
            if isinstance(case["body"], dict) and "projection_freshness" in case["body"]:
                observation_clock(case["body"]["projection_freshness"].pop("checked_at"))
        if before != after:
            raise ValueError(f"An installed read changed after restart: {name}")
    if not native["physical_binding_preserved"]:
        raise ValueError("Preparing the native fixture changed the board's physical routing")
    snapshots = [(name, title, native[name]) for name, title in (("before", "Cedar initial"), ("after", "Cedar revised"))]
    for name, title, token in snapshots:
        result = raw["native.as_of." + ("initial" if name == "before" else "revised")]["body"]
        witness, = (node for node in result["nodes"] if node["id"] == "cedar-witness")
        if result["at"] != token or witness["properties"]["title"] != title or result["omitted_properties"] != ["embedding"]:
            raise ValueError("The historical read lost the selected revision or its redaction contract")
    delta = raw["native.diff"]["body"]
    change, = delta["changes"]
    title, = (field for field in change["properties"] if field["name"] == "title")
    if (delta["before"] != native["before"] or delta["after"] != native["after"]
            or change["after_entity"]["id"] != "cedar-witness"
            or (title["before"], title["after"]) != ("Cedar initial", "Cedar revised")):
        raise ValueError("The history diff did not retain both title values")
    if raw["exploration.ready"]["body"]["ready"] or not raw["native.readiness"]["body"]["ready"]:
        raise ValueError("Ranked search readiness did not distinguish the compatible index")
    initial_history = raw["discovery.history"]["body"]
    if [row["result_count"] for row in initial_history] != list(range(51, 1, -1)):
        raise ValueError("Search history did not preserve the per-user 50-result bound and ordering")
    dependency = raw["lineage.graph.dependencies"]["body"]
    if len(dependency["nodes"]) != 3 or len(dependency["edges"]) != 3:
        raise ValueError("The branching and merge fixture lost precedence edges")


def normalize_lineage_pages(raw, identifiers):
    observations = raw.copy()
    labels = {f"spec:{identity}": label for identity, label in identifiers.items() if label in {"A", "B"}}
    if set(labels.values()) != {"A", "B"}:
        raise ValueError("Missing a paginated predecessor fixture")
    for suffix in ("", ".restart"):
        names = tuple("lineage." + name + suffix for name in ("read", "first", "next"))
        complete, first, second = (raw[name]["body"] for name in names)
        items = complete["items"]
        if (len(items) != 2 or {row["subject_ref"] for row in items} != labels.keys()
                or items != sorted(items, key=lambda row: (row["depth"], row["subject_ref"]))
                or (first["items"], second["items"]) != (items[:1], items[1:])
                or complete["next_cursor"] is not None or second["next_cursor"] is not None
                or not (first["next_cursor"] or "").endswith(":1")):
            raise ValueError("Lineage pagination did not preserve the ordered predecessor set")
        canonical = sorted(items, key=lambda row: (row["depth"], labels[row["subject_ref"]]))
        for name, body, rows in zip(names, (complete, first, second), (canonical, canonical[:1], canonical[1:])):
            observations[name] = raw[name] | {"body": body | {"items": rows}}
    return observations


def verify_projection_witnesses(raw, native):
    early, later = (raw[name]["body"] for name in ("exploration.history.initial", "history.commits.projected"))
    size = len(early["entries"])
    if (size < 3 or early["entries"] != later["entries"][:size]
            or early["tracked_after"] != later["tracked_after"]
            or early["snapshot"] != early["entries"][-1]["commit"]
            or early["next_after"] is not None or early["has_more"]):
        raise ValueError("The first projected history did not retain an ordered prefix of the later read")
    graph = raw["analytics.components"]["body"]
    components = sorted(sorted(node["title"] for node in group) for group in graph["components"])
    expected = [[f"Board {native['board']}"], ["Cedar destination", "Cedar intermediate", "Cedar source"]]
    if not graph["complete"] or (graph["nodes"], graph["edges"]) != (4, 3) or components != expected:
        raise ValueError("The materialized graph lost the expected dependency graph or isolated Board root")


def qualified_exploration_cases(raw, identifiers, native):
    identities = generated_identities(raw, identifiers)
    database = COMMIT.fullmatch(native["before"])["database"]
    cases = {}
    for name, observation in raw.items():
        if name.startswith("fixture."):
            continue
        case = deepcopy(observation)
        body = case["body"]
        if name == "native.readiness":
            route = "/api/v1/kg/boards/{board_id}/exploration/search/readiness/"
            if body["node_type"] != "Decision" or case["route"] != route + "Decision":
                raise ValueError("The installed readiness probe did not address the indexed type")
            case["route"] = route + "{node_type}"
        if name.startswith("discovery.intents"):
            for row in body:
                for field in ("created_at", "updated_at"):
                    row[field] = observation_clock(row[field])
        if isinstance(body, dict) and "projection_freshness" in body:
            freshness = body["projection_freshness"]
            freshness["checked_at"] = observation_clock(freshness["checked_at"])
            if not re.fullmatch(r"[0-9a-f]{64}", freshness["source_checkpoint"]):
                raise ValueError("Invalid generated lineage source checkpoint")
            freshness["source_checkpoint"] = "<fixture source checkpoint>"
            if body["next_cursor"]:
                match = re.fullmatch(r"lineage-v1:[0-9a-f]{64}:(\d+)", body["next_cursor"])
                if not match:
                    raise ValueError("Invalid public lineage cursor")
                body["next_cursor"] = f"lineage-v1:<fixture source digest>:{match[1]}"
        if isinstance(body, dict) and "entries" in body and "/history/commits" in case["route"]:
            for entry in body["entries"]:
                for field in ("observed_at", "ordered_at"):
                    entry[field] = observation_clock(entry[field])
        normalized = normalize_value(case, identities, database)
        if name.startswith("lineage.graph.dependencies"):
            # Source/target semantics are independent of UUID ordering among outgoing edges.
            normalized["body"]["edges"].sort(key=lambda edge: edge["id"])
        cases[name] = {"operation": f"{case['method']}:{case['route']}",
                       "status": case["status"], "response_sha256": digest(normalized)}
    return cases


def verify_exploration_replay(root, routes, entries, matrix, *, verify_artifacts):
    report = json.loads((root / EVIDENCE).read_bytes())
    preceding = json.loads((root / "inventory/r5-catalog-gate-rest-replay.json").read_bytes())
    for key in ("tags", "tagged_wheels", "lite_source_commit", "lite_wheel"):
        if report[key] != preceding[key]:
            raise ValueError("Lineage and Discovery must use the same installed editions")
    cases = report["paired_cases"]
    operations = {"api_routes:community:" + record["operation"] for record in cases.values()}
    linked = {identity for identity, row in entries.items() if EVIDENCE.as_posix() in row["evidence"]}
    prior = contract_only_operations_at(report["input_commit"])
    if (len(cases) != 58 or len(operations) != 12 or linked != operations
            or not operations <= routes.keys() or not operations <= prior
            or matrix[LINEAGE]["authority"] != "M07/K03/A10/A55" or matrix[LINEAGE]["disposition"] != "MODIFY"
            or any(matrix[key]["disposition"] != "KEEP" for key in operations - {LINEAGE})):
        raise ValueError("The graph replay did not qualify the intended retained operations")
    if set(report["observations"]) != {"tagged", "lite"}:
        raise ValueError("Both installed graph editions must have observations")
    if {name: suite["passed"] for name, suite in report["installed_tests"].items()} != {"retained": 66, "lite_corrects": 1}:
        raise ValueError("The retained graph suite and the authorized Lite correction test are required")
    if verify_artifacts:
        for artifact in report["runners"]:
            verify_file(root, artifact)
        suites = report["installed_tests"]
        installed = report.get("qualified_test_replay")
        if installed:
            verify_file(root, installed["runner"])
            plan = verify_replayed_test_plan(
                root, installed["selection"], report["lite_source_commit"], report["lite_wheel"],
                selector_key="suites", relative_to_tests=True,
            )
            if plan != {name: suite["suite"] for name, suite in suites.items()} or installed["suites"].keys() != suites.keys():
                raise ValueError("The exploration replay used an unexpected test selection")
        for name, suite in suites.items():
            proof = suite["junit"]
            if installed:
                fresh = installed["suites"][name]
                observed = json.loads(verify_file(root, fresh["observed"]).read_bytes())
                if observed["exit"] != 0 or observed["suite"] != suite["suite"]:
                    raise ValueError(f"Installed exploration test selection differs: {name}")
                proof = fresh["junit"]
            results = observe_junit(verify_file(root, proof))
            if Counter(outcome for test in results.values() for outcome in test) != {"passed": suite["passed"]}:
                raise ValueError("Installed graph test results differ from the capture")
        observations = report["observations"]
        replay = report.get("qualified_rest_replay")
        if replay:
            for proof in replay["runners"]:
                verify_file(root, proof)
            observations = replay["observations"]
            if (observations.keys() != report["observations"].keys()
                    or replay["readiness"].keys() != observations.keys()
                    or replay["timing_digests"].keys() != TIMING_CASES):
                raise ValueError("Expected both installed replays and the timed projection observations")
            cases = cases | {
                name: cases[name] | {"response_sha256": value}
                for name, value in replay["timing_digests"].items()
            }
        for edition, proofs in observations.items():
            files = {name: json.loads(verify_file(root, proof).read_bytes()) for name, proof in proofs.items()}
            raw = merge_observations(files)
            runtime_round_trips(raw, files["native_fixture"])
            if replay:
                progress = {
                    name: json.loads(verify_file(root, proof).read_bytes())[-1]
                    for name, proof in replay["readiness"][edition].items()
                }
                history = progress["projection-progress.json"]["responses"]
                topology = progress["topology-progress.json"]
                if (history["board"]["status"] != 200 or history["board"]["entries"] < 3
                        or history["peer"]["status"] != 200
                        or (topology["nodes"], topology["edges"], topology["complete"]) != (4, 3, True)):
                    raise ValueError(f"The projection replay did not reach both readiness conditions: {edition}")
                verify_projection_witnesses(raw, files["native_fixture"])
                raw = normalize_lineage_pages(raw, files["identifiers"])
            if qualified_exploration_cases(raw, files["identifiers"], files["native_fixture"]) != cases:
                raise ValueError(f"Graph or Discovery wire results differ in {edition}")
    return {
        "paired_cases": len(cases), "newly_qualified_operations": len(operations),
        "remaining_contract_only_operations": sum(
            identity.startswith("api_routes:community:") and set(entry["evidence"]) == CONTRACT_REPORTS
            for identity, entry in entries.items()
        ),
        "installed_test_passes": sum(suite["passed"] for suite in report["installed_tests"].values()),
    }
