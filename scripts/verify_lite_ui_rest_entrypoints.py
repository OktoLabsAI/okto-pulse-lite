"""Verify the REST dependency paths rooted in the tagged application UI."""

from collections import defaultdict
import re

from lite_baseline_inventory import git


REPORT = "r5-tagged-ui-rest-entrypoints.json"
RENDERERS = "r5-tagged-ui-renderers.json"
DIRECT_CONSUMERS = "r5-frontend-rest-consumer-bindings.json"


def reachable(entrypoint, entrypoints, edges):
    seen = {entrypoint}
    pending = [entrypoint]
    while pending:
        targets = edges.get(pending.pop(), set()) - entrypoints - seen
        pending.extend(targets)
        seen.update(targets)
    return seen


def verify_ui_rest_entrypoints(report, renderers, tagged_consumers, ui, routes):
    baseline = renderers["baseline_commit"]
    if (
        report["baseline_commit"] != baseline
        or tagged_consumers["source_commit"] != baseline
        or report["typescript"] != renderers["typescript"]
        or report["inputs"] != {"renderers": RENDERERS, "direct_consumers": DIRECT_CONSUMERS}
    ):
        raise ValueError("Tagged UI REST dependency inputs differ from the pinned inventories")

    bindings = tagged_consumers["ui_route_dependencies"]
    entrypoints = set(renderers["entrypoints"])
    if report["entrypoints"].keys() != entrypoints:
        raise ValueError("Tagged UI REST dependency entrypoints differ from the renderer inventory")
    jsx_edges = defaultdict(set, {
        identity: set(row["children"]) for identity, row in renderers["declarations"].items()
    })
    for site in [
        *renderers["react_flow_node_bindings"], renderers["graph_help_registry"], *renderers["jsx_value_bindings"],
    ]:
        jsx_edges[site["owner"]].add(site["renderer"])
    edges = defaultdict(set, {owner: targets.copy() for owner, targets in jsx_edges.items()})

    call_pairs = set()
    source_lines = {}
    for call in report["call_witnesses"]:
        owner, target = call["owner"], call["target"]
        pair = (owner, target)
        if owner not in ui or target not in ui or owner == target or pair in call_pairs:
            raise ValueError(f"Invalid tagged UI REST call witness: {owner} → {target}")
        row = ui[owner]
        path, line, column = call["path"], call["line"], call["column"]
        if path != row["path"] or call["git_blob"] != row["git_blob"]:
            raise ValueError(f"Invalid tagged UI REST call witness source: {owner}")
        if path not in source_lines:
            source_lines[path] = git("show", f"{baseline}:{path}").decode("utf-8").splitlines()
        lines = source_lines[path]
        if not (int(row["line"]) <= line <= len(lines) and column >= 1):
            raise ValueError(f"Invalid tagged UI REST call location: {path}:{line}:{column}")
        source = lines[line - 1].encode("utf-16-le")[2 * (column - 1):].decode("utf-16-le")
        if not re.match(rf'{re.escape(call["callee"])}\s*(?:<|\(|\?\.)', source):
            raise ValueError(f"Tagged UI REST call differs from its source: {path}:{line}:{column}")
        call_pairs.add(pair)
        edges[owner].add(target)

    consumers = set()
    operations = set()
    count_with_rest = 0
    delegation_bindings = 0
    for entrypoint, recorded in report["entrypoints"].items():
        jsx = reachable(entrypoint, entrypoints, jsx_edges) & bindings.keys()
        all_consumers = reachable(entrypoint, entrypoints, edges) & bindings.keys()
        delegated = all_consumers - jsx
        related = {operation for identity in all_consumers for operation in bindings[identity]["operations"]}
        if recorded != {
            "jsx_consumers": sorted(jsx),
            "additional_call_consumers": sorted(delegated),
            "operations": sorted(related),
        }:
            raise ValueError(f"Tagged UI REST dependency paths differ for {entrypoint}")
        count_with_rest += bool(related)
        delegation_bindings += len(delegated)
        consumers.update(all_consumers)
        operations.update(related)
    if not all(f"api_routes:community:{operation}" in routes for operation in operations):
        raise ValueError("Tagged UI REST dependency references an unknown operation")

    counts = {
        "entrypoints": len(entrypoints),
        "entrypoints_with_rest_dependencies": count_with_rest,
        "connected_direct_consumers": len(consumers),
        "distinct_rest_operations": len(operations),
        "additional_call_consumer_bindings": delegation_bindings,
        "call_witnesses": len(call_pairs),
    }
    if counts != report["counts"]:
        raise ValueError("Tagged UI REST entrypoint counts differ from their dependency paths")
    return counts
