"""Replay the exact pinned SDLC transition metadata and the approved Lite additions."""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import sys
from types import ModuleType

from lite_baseline_inventory import BASELINES, ROOT, git, write_json


CENSUS = "inventory/r5-sdlc-transition-census.json"
DOMAIN = "core/domain"
REGISTRY_SOURCE = f"{DOMAIN}/sdlc_registry.py"
ENUM_SOURCE = f"{DOMAIN}/enums.py"
AUTHORIZED_ADDITIONS = {
    "ideation:draft->evaluating": ("M03", "ideation:approved->evaluating"),
    "ideation:evaluating->draft": ("M03", "ideation:review->draft"),
    "refinement:review->done": ("M03/M04/R01", "refinement:approved->done"),
    "spec:review->validated": ("M03/M04/M08/R01", "spec:approved->validated"),
    "spec:review->in_progress": ("M03/M04/M08/R01", "spec:validated->in_progress"),
    "spec:done->in_progress": ("M03", "spec:validated->in_progress"),
}


def read_registry(registry_source: bytes, enum_source: bytes) -> tuple[dict, dict]:
    # Both input modules are stdlib-only domain leaves. Inject the enums from
    # the same edition so imports cannot accidentally use the other edition.
    enums = {}
    exec(compile(enum_source, ENUM_SOURCE, "exec"), enums)
    tree = ast.parse(registry_source, filename=REGISTRY_SOURCE)
    imports = [
        node for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module in {
            "core.domain.enums", "okto_pulse.core.domain.enums",
        }
    ]
    enum_import, = imports
    tree.body.remove(enum_import)
    namespace = ModuleType("_pulse_sdlc_transition_census")
    namespace.__dict__.update({
        name.asname or name.name: enums[name.name] for name in enum_import.names
    })
    sys.modules[namespace.__name__] = namespace
    try:
        exec(compile(tree, REGISTRY_SOURCE, "exec"), namespace.__dict__)
        registry = namespace.SDLC_REGISTRY
    finally:
        del sys.modules[namespace.__name__]

    states = {}
    edges = {}
    for entity, definition in registry.items():
        states[entity] = [state.value for state in definition.status_enum]
        for origin, transitions in definition.transitions.items():
            for edge in transitions:
                identity = f"{entity}:{origin}->{edge.to_status}"
                if edge.card_types:
                    identity += ":" + ",".join(edge.card_types)
                if identity in edges:
                    raise ValueError(f"Duplicate SDLC transition {identity}")
                edges[identity] = {
                    key: list(value) if isinstance(value, tuple) else value
                    for key, value in asdict(edge).items()
                }
    return states, edges


def compare_registries(baseline_states: dict, baseline_edges: dict, states: dict, edges: dict) -> dict:
    if states != baseline_states:
        raise ValueError("The SDLC state enums differ from the pinned registry")
    absent_or_changed = [key for key, edge in baseline_edges.items() if edges.get(key) != edge]
    if absent_or_changed:
        raise ValueError(f"Pinned SDLC transitions removed or changed: {absent_or_changed}")
    if [key for key in edges if key in baseline_edges] != list(baseline_edges):
        raise ValueError("The relative order of pinned SDLC transitions changed")
    if edges.keys() - baseline_edges.keys() != AUTHORIZED_ADDITIONS.keys():
        raise ValueError("SDLC transition additions differ from the authorized inventory")
    additions = {}
    for key, (authority, baseline_template) in AUTHORIZED_ADDITIONS.items():
        expected = dict(baseline_edges[baseline_template])
        if key == "spec:done->in_progress":
            expected["capabilities"] = ["start", "reopen"]
        if edges[key] != expected:
            raise ValueError(f"Unexpected contract for approved SDLC transition {key}")
        additions[key] = {"authority": authority, "baseline_template": baseline_template, "contract": edges[key]}
    return additions


def transition_census(root: Path, pinned: str) -> dict:
    baseline_sources = {
        path: git("show", f"{pinned}:src/okto_pulse/{path}")
        for path in (REGISTRY_SOURCE, ENUM_SOURCE)
    }
    sources = {path: (root / "src" / path).read_bytes() for path in baseline_sources}
    baseline_states, baseline_edges = read_registry(baseline_sources[REGISTRY_SOURCE], baseline_sources[ENUM_SOURCE])
    states, edges = read_registry(sources[REGISTRY_SOURCE], sources[ENUM_SOURCE])
    additions = compare_registries(baseline_states, baseline_edges, states, edges)
    return {
        "baseline_core": pinned,
        "baseline_source_sha256": {
            path: sha256(source).hexdigest() for path, source in baseline_sources.items()
        },
        "candidate_source_sha256": {
            path: sha256(source.replace(b"\r\n", b"\n")).hexdigest() for path, source in sources.items()
        },
        "states": states,
        "transition_counts": {
            "retained": len(baseline_edges), "added": len(additions), "total": len(edges),
        },
        "pinned_gate_counts": dict(sorted(Counter(edge["gate"] for edge in baseline_edges.values()).items())),
        "candidate_gate_counts": dict(sorted(Counter(edge["gate"] for edge in edges.values()).items())),
        "pinned_transitions": baseline_edges,
        "lite_additions": additions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / CENSUS)
    args = parser.parse_args()
    report = transition_census(ROOT, BASELINES["core"][1])
    write_json(args.output, report)
    counts = report["transition_counts"]
    print(f"Verified {counts['retained']} retained and {counts['added']} authorized SDLC transitions")


if __name__ == "__main__":
    main()
