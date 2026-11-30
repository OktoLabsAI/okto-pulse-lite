"""Verify the paired source replay and controlled KG Health deadlines."""

from ast import literal_eval
import json
from pathlib import Path
from xml.etree import ElementTree

from lite_baseline_inventory import BASELINES, tree_files
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import junit_identity, observe_junit


ROUTE = "src/pulse_lite/adapters/routed_board_graph_composition.py"
TAGGED_ROUTE = "src/okto_pulse/community/adapters/routed_board_graph_composition.py"
COMPONENTS = (
    "src/core/services/kg_health_service.py",
    "src/core/kg/global_discovery/layer_parity.py",
    ROUTE,
)
DEADLINE = "graph_health_deadline_exceeded"
UNAVAILABLE = {"status": "unavailable", "reason": "global_discovery_read_failed"}


def verify_kg_deadline_replay(root: Path, report: dict, resolved: str) -> None:
    def read(proof: dict) -> dict:
        return json.loads(verify_file(root, proof).read_bytes())

    def run(proof, selectors, exit_code):
        junit = verify_file(root, proof["junit"])
        expected = {junit_identity(node): ["failure" if exit_code else "passed"] for node in selectors}
        require(observe_junit(junit) == expected and read(proof["terminal"]) == {"exit_code": exit_code},
                f"KG deadline run differs from its expected outcome: {junit}")
        log = verify_file(root, proof["log"]).read_text(encoding="utf-8")
        return ElementTree.parse(junit).findtext(".//failure", ""), log.splitlines()

    def blobs(commit, paths):
        files = tree_files(commit)
        return {path: files[path][1] for path in paths}

    release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
    replay = report["qualified_kg_deadline_replay"]
    history, qualified = report["candidate"], release["lite_source_commit"]
    require([item["node"] for item in report["open_standard_variants"]] == [resolved],
            "The KG deadline replay does not resolve the recorded changed test")
    source_paths = (resolved.partition("::")[0], *COMPONENTS)
    current = blobs(qualified, source_paths)
    require(blobs("HEAD", source_paths) == current, "The KG deadline replay is stale")
    historical_blobs = blobs(history, source_paths)
    versions = {"python": replay["python"], "pytest": "9.1.1", "pytest_asyncio": "1.4.0",
                "original_stores_used": False}

    retry = report["historical_isolated_retry"]
    require(read(retry["selection"]) == {
        **versions, "source_commit": history, "node": resolved, "blobs": historical_blobs,
    }, "The uninstrumented retry has incorrect historical inputs")
    run(retry, [resolved], 0)
    verify_file(root, retry["runner"])

    tags = {edition: pin[1] for edition, pin in BASELINES.items()}
    tagged_node = resolved.removeprefix("upstream/core/")
    route_test = "tests/test_health_graph_open_observation.py"
    qualified_nodes = [
        f"{route_test}::test_nested_deadline_cannot_extend_parent_and_expiry_prevents_open",
        f"{route_test}::test_managed_graph_worker_shares_one_deadline_across_steps",
        resolved,
    ]
    require(blobs("HEAD", (route_test,)) == blobs(qualified, (route_test,)),
            "The native routed deadline tests changed")
    for label, commit, selectors in (("tagged", tags["core"], [tagged_node]), ("qualified", qualified, qualified_nodes)):
        proof = replay["paired"][label]
        expected = {
            **versions, "source_commit": commit, "selectors": selectors,
            "source_blobs": blobs(commit, {node.partition("::")[0] for node in selectors}),
            "tagged_commits": None,
        }
        if label == "tagged":
            expected.update(tagged_commits=tags, community_composition_blobs=blobs(tags["community"], (TAGGED_ROUTE,)))
        require(read(proof["selection"]) == expected, f"KG deadline paired source differs for {label}")
        run(proof, selectors, 0)
    verify_file(root, replay["paired_runner"])

    cases = {
        "historical-graph": ("graph", history, historical_blobs, 1),
        "qualified-graph": ("graph", qualified, current, 0),
        "historical-parity": ("parity", history, historical_blobs, 1),
        "historical-parity-recovery": ("parity-recovery", history, historical_blobs, 0),
    }
    require(replay["controlled"].keys() == cases.keys(), "The KG deadline controls are incomplete")
    for label, (phase, commit, source_blobs, exit_code) in cases.items():
        proof = replay["controlled"][label]
        require(read(proof["selection"]) == {
            **versions, "source_commit": commit, "node": resolved, "phase": phase, "source_blobs": source_blobs,
        }, f"The KG deadline control input differs for {label}")
        failure, lines = run(proof, [resolved], exit_code)
        data = read(proof["observations"])
        traces, responses = data["route_exceptions"], data["health_responses"]
        require(traces == [literal_eval(line.removeprefix("KG_PROBE_EXCEPTION "))
                           for line in lines if line.startswith("KG_PROBE_EXCEPTION ")]
                and responses == [literal_eval(line.removeprefix("KG_HEALTH_RESPONSE "))
                                  for line in lines if line.startswith("KG_HEALTH_RESPONSE ")]
                and traces and len(traces) == data["forced_expirations"],
                f"KG deadline diagnostics disagree with the recorded log for {label}")
        require(all(trace["type"] == "GraphCapabilityUnavailable" and trace["reason"] == DEADLINE
                    and trace["probe"] == ("graph_metrics" if phase == "graph" else "digest_layer_parity")
                    and (trace["routed_graph"] == "global") == (phase != "graph") for trace in traces),
                f"The control did not expire its native routed deadline for {label}")
        evaluated = [row for row in responses if row["parity"]["status"] == "available"]
        if phase == "graph":
            require(evaluated and all(row["graph"]["status"] == "unavailable" for row in evaluated),
                    f"Evaluated parity did not coincide with an expired graph probe for {label}")
            if exit_code:
                require("assert len(issues) == 1" in failure and "assert 0 == 1" in failure
                        and evaluated[-1]["mismatch_counts"] == [],
                        "The historical graph expiry did not suppress its evaluated mismatch")
            else:
                require(evaluated[0]["mismatch_counts"] == [1] and evaluated[-1]["mismatch_counts"] == [],
                        "The corrected graph expiry did not report and reconcile the evaluated mismatch")
        elif phase == "parity":
            require("Did not observe fresh, evaluated digest parity" in failure and responses
                    and all(row["parity"] == UNAVAILABLE and row["mismatch_counts"] == [] for row in responses),
                    "The expired parity route did not keep parity unevaluated")
        else:
            require(len(traces) == 1 and responses and responses[0]["parity"] == UNAVAILABLE and evaluated
                    and evaluated[0]["mismatch_counts"] == [1] and evaluated[-1]["mismatch_counts"] == [],
                    "The historical parity case did not recover and reconcile after a single deadline")
        verify_file(root, proof["runner"])
