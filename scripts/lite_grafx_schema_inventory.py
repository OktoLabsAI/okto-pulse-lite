"""Bind preserved Grafx catalog objects to the tagged source and matrix."""

from collections import Counter
import csv
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from zipfile import ZipFile

from lite_baseline_inventory import BASELINES, git
from lite_sqlite_schema_inventory import read_storage_artifact
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit


OBJECTS = "inventory/grafx_schema_objects.csv"
REPORT = "inventory/r5-grafx-schema-object-inventory.json"
PREFIX = "grafx_schema:community:"
FIELDS = "id scope kind name definition"
SOURCES = {"board": "grafx_schema_manifest.py", "global_discovery": "grafx_global_discovery.py"}
TYPES = {"node": "node_tables", "rel": "relationship_tables", "embedding_space": "embedding_spaces"}
PINNED_ADAPTERS = "src/okto_pulse/community/adapters/"
INSTALLED_ADAPTERS = "src/pulse_lite/adapters/"
ENDPOINT_REPORT = "inventory/r5-current-graph-domain-contract.json"


def read_json(path):
    return json.loads(path.read_bytes())


def graph_identity(scope, kind, name):
    return f"{PREFIX}{scope}:{kind}:{name}"


def schema_rows(inventory):
    with (inventory / Path(OBJECTS).name).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == FIELDS.split(), "Unexpected Grafx object columns")
        rows = list(reader)
    indexed = {row["id"]: row for row in rows}
    require(len(rows) == len(indexed), "Duplicate Grafx schema inventory ID")
    for row in rows:
        require(row["scope"] in SOURCES and row["kind"] in TYPES
                and row["id"] == graph_identity(row["scope"], row["kind"], row["name"]),
                f"Invalid Grafx object identity: {row['id']}")
    return indexed


def grafx_matrix_rows(inventory):
    return [{"id": row["id"], "repository": "community", "path": PINNED_ADAPTERS + SOURCES[row["scope"]],
             "symbol": row["name"], "disposition": "KEEP", "authority": "DEFAULT KEEP",
             "justification": "Preserve the complete pinned Grafx catalog definition."}
            for row in schema_rows(inventory).values()]


def catalog_definitions(rows):
    definitions = {scope: {"tables": [], "embedding_spaces": []} for scope in SOURCES}
    for row in rows.values():
        definition = json.loads(row["definition"])
        kind = row["kind"]
        require(definition["name"] == row["name"], f"Grafx definition name differs for {row['id']}")
        if kind == "embedding_space":
            definitions[row["scope"]]["embedding_spaces"].append(definition)
        else:
            require(definition["kind"] == kind, f"Grafx definition kind differs for {row['id']}")
            definitions[row["scope"]]["tables"].append(definition)
    for objects in definitions.values():
        objects["tables"].sort(key=lambda table: (table["kind"], table["name"]))
        objects["embedding_spaces"].sort(key=lambda space: space["name"])
        nodes = {table["name"] for table in objects["tables"] if table["kind"] == "node"}
        require(all({table["from_table"], table["to_table"]} <= nodes
                    for table in objects["tables"] if table["kind"] == "rel"),
                "A Grafx relationship points outside its catalog")
    return definitions


def declared_graph_pairs(definitions):
    definitions_by_name = {}
    for group in definitions["declaration_groups"]:
        pairs = definitions_by_name.setdefault(group["name"], [])
        for pair in group.get("pairs", (group,)):
            endpoints = [pair["from"], pair["to"]]
            if endpoints not in pairs:
                pairs.append(endpoints)
    return definitions_by_name


def verify_graph_endpoint_resolution(root, *, verify_artifacts):
    report = read_json(root / ENDPOINT_REPORT)
    replay = report["installed_endpoint_resolution"]
    current = read_json(root / "inventory/r5-current-generated-frontend-review.json")
    require(report["baseline_core"] == BASELINES["core"][1] and replay["lite_source_commit"] == current["source_commit"]
            and replay["runtimes"].keys() == {"tagged", "lite"}, "The endpoint comparison uses unexpected releases")
    definitions = report["complete_definitions"]
    nodes = definitions["query"]["node_types"]
    definitions_by_name = declared_graph_pairs(definitions)
    counts = {
        "node_types": len(nodes), "relationship_names": len(definitions_by_name),
        "directed_endpoint_pairs": sum(map(len, definitions_by_name.values())),
        "resolver_cases": (len(definitions_by_name) + 1) * (len(nodes) + 1) ** 2,
        "resolver_accepted": sum(len(pairs) + (len(pairs) == 1) for pairs in definitions_by_name.values()),
    }
    counts["resolver_denials"] = counts["resolver_cases"] - counts["resolver_accepted"]
    require(counts == report["measurements"], "Unexpected pinned graph vocabulary or resolution counts")
    verify_file(root, replay["runner"])
    raw = gzip.decompress(verify_file(root, replay["matrix"]).read_bytes())
    data = json.loads(raw)
    require(data["schema"] == definitions["schema_version"] and data["node_types"] == nodes
            and data["pairs"] == definitions_by_name, "Installed relationship declarations differ from the pinned inventory")
    inputs = product([*sorted(definitions_by_name), "__unknown_r5_relationship__"], [None, *nodes], [None, *nodes])
    for actual, (name, before, after) in zip(data["results"], inputs, strict=True):
        pairs = definitions_by_name.get(name, [])
        selected = [before, after]
        expected = pairs[0] if before is None and after is None and len(pairs) == 1 else selected
        resolved = expected in pairs
        require(actual[:4] == [name, before, after, "resolved" if resolved else "denied"]
                and (actual[4] == expected if resolved else isinstance(actual[4], str) and bool(actual[4])),
                f"Unexpected graph endpoint resolution for {name} {selected}")
    runtimes = {edition: read_json(verify_file(root, proof)) for edition, proof in replay["runtimes"].items()}
    result_digest = sha256(raw).hexdigest()
    for edition, recorded_sources in (("tagged", report["baseline_modules"]), ("lite", report["installed_modules"])):
        require(runtimes[edition] == {
            "edition": edition, "package_module_sha256": recorded_sources["kg.schema_contract"]["sha256"],
            "result_sha256": result_digest, "cases": counts["resolver_cases"],
            "resolved": counts["resolver_accepted"], "denied": counts["resolver_denials"],
        }, f"The {edition} resolver did not reproduce the pinned graph contract")
    if verify_artifacts:
        tagged_wheel = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")["tagged_wheels"]["core"]
        for edition, wheel, member in (
            ("tagged", tagged_wheel, "okto_pulse/core/kg/schema_contract.py"),
            ("lite", current["wheel"], "core/kg/schema_contract.py"),
        ):
            with ZipFile(verify_file(root, wheel)) as archive:
                module_digest = sha256(archive.read(member)).hexdigest()
            require(runtimes[edition]["package_module_sha256"] == module_digest,
                    f"The {edition} resolver module differs from the installed wheel")
    return counts


def verify_physical_relationship_sources(root, replay, edition, outcome, *, verify_artifacts):
    current = read_json(root / "inventory/r5-current-generated-frontend-review.json")
    pins = read_json(root / "inventory/r5-spec-missing-link-policy-restart.json")["tagged_wheels"]
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    installation = writer["editions"][edition]["artifacts"]["installed.json"]
    require(replay["installation"] == installation and writer["source_commit"] == current["source_commit"],
            f"Unexpected installation for the {edition} physical relationship replay")
    verify_file(root, installation)
    commit = current["source_commit"]
    core_commit = community_commit = commit
    core_path, community_path = "core", "pulse_lite"
    core_wheel = community_wheel = current["wheel"]
    if edition == "tagged":
        core_commit, community_commit = (BASELINES[label][1] for label in ("core", "community"))
        core_path, community_path = "okto_pulse/core", "okto_pulse/community"
        core_wheel, community_wheel = pins["core"], pins["community"]
    modules = {
        "schema": (core_commit, f"{core_path}/kg/schema_contract.py", core_wheel),
        "layout": (community_commit, f"{community_path}/adapters/grafx_relationship_layout.py", community_wheel),
        "manifest": (community_commit, f"{community_path}/adapters/grafx_schema_manifest.py", community_wheel),
    }
    require(outcome["module_sha256"].keys() == outcome["module_sha256_lf"].keys() == modules.keys(),
            f"The {edition} relationship replay omitted a source module")
    for label, (revision, member, wheel) in modules.items():
        source = git("show", f"{revision}:src/{member}").replace(b"\r\n", b"\n")
        require(sha256(source).hexdigest() == outcome["module_sha256_lf"][label],
                f"The {edition} relationship module differs from Git: {member}")
        if verify_artifacts:
            with ZipFile(verify_file(root, wheel)) as archive:
                raw = archive.read(member)
            require(sha256(raw).hexdigest() == outcome["module_sha256"][label]
                    and raw.replace(b"\r\n", b"\n") == source,
                    f"The {edition} relationship module differs from the wheel: {member}")


def verify_installed_physical_relationships(root, board_catalog, *, verify_artifacts):
    report = read_json(root / ENDPOINT_REPORT)
    replay = report["installed_physical_relationship_layout"]
    definitions = report["complete_definitions"]
    pairs = declared_graph_pairs(definitions)
    nodes = definitions["query"]["node_types"]
    layout = {(name, origin, target): f"{name}__{origin}__{target}"
              for name, endpoints in pairs.items() for origin, target in endpoints}
    resolved = sorted([*pair, table] for pair, table in layout.items())
    physical = sorted((row["name"], row["from_table"], row["to_table"])
                      for row in board_catalog["tables"] if row["kind"] == "rel")
    require(len(layout) == len({row[3] for row in resolved}) == report["measurements"]["directed_endpoint_pairs"]
            and physical == sorted((table, origin, target) for _, origin, target, table in resolved),
            "The archived Grafx Board catalog differs from Core's ordered endpoint pairs")
    links = {name: sorted(graph_identity("board", "rel", layout[(name, origin, target)])
                          for origin, target in endpoints) for name, endpoints in pairs.items()}
    require(links == replay["catalog_links"] and replay["editions"].keys() == {"tagged", "lite"},
            "The physical relationship inventory omitted a catalog link or edition")
    verify_file(root, replay["runner"])
    queries = list(product([*sorted(pairs), "__unknown_r5_relationship__"], nodes, nodes))
    for edition, run in replay["editions"].items():
        outcome = json.loads(gzip.decompress(verify_file(root, run["observations"]).read_bytes()))
        require(outcome["edition"] == edition and outcome["original_stores_used"] is False
                and verify_file(root, run["terminal"]).read_text().strip() == "0" and outcome["node_types"] == nodes
                and outcome["physical_relationships"] == resolved,
                f"The {edition} adapter did not expose every declared physical relationship")
        for actual, triple in zip(outcome["decisions"], queries, strict=True):
            require(actual == [*triple, layout.get(triple)],
                    f"The {edition} physical resolver disagrees on {triple}")
        verify_physical_relationship_sources(root, run, edition, outcome, verify_artifacts=verify_artifacts)
    return {"catalog_links": len(layout), "relationships": len(pairs), "calls_per_edition": len(queries),
            "denials_per_edition": len(queries) - len(layout)}


def verify_graph_projection_suite(root, replay):
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    require(replay["editions"].keys() == {"tagged", "lite"} and replay["source_commit"] == writer["source_commit"],
            "The projection suite did not use the current installed pair")
    selected = replay["selectors"]
    expected_modules = {path.removesuffix(".py").replace("/", ".") for path in selected}
    require(len(selected) == len(expected_modules) == 5 and set(replay["cases_by_module"]) == expected_modules,
            "The projection suite omitted a test module")
    observed = {}
    for role, run in replay["editions"].items():
        expected_source = BASELINES["community"][1] if role == "tagged" else replay["source_commit"]
        expected_installation = writer["editions"][role]["artifacts"]["installed.json"]
        require(run["source_commit"] == expected_source and run["installation"] == expected_installation
                and run["test_inputs"].keys() == {*selected, "tests/conftest.py"},
                f"The {role} projection suite lacks source or installation evidence")
        verify_file(root, run["installation"])
        for path, blob in run["test_inputs"].items():
            require(git("rev-parse", f"{expected_source}:{path}").decode().strip() == blob,
                    f"The {role} projection test source changed for {path}")
        artifacts = {label: verify_file(root, proof) for label, proof in run["artifacts"].items()}
        results = observe_junit(artifacts["junit"])
        require(artifacts["terminal"].read_text().strip() == "0"
                and Counter(module for module, _ in results) == replay["cases_by_module"]
                and len(results) == 60 and all(result == ["passed"] for result in results.values()),
                f"The {role} projection suite did not pass all 60 selected cases")
        observed[role] = results
    require(observed["tagged"] == observed["lite"], "The two projections did not execute the same cases")
    return {"modules": len(selected), "passed_in_both": len(observed["lite"])}


def verify_grafx_schema_inventory(root, rows, matrix, entries, *, verify_artifacts):
    report = read_json(root / REPORT)
    locked = read_json(root / "inventory/r5-installed-grafx-preservation.json")
    current = read_json(root / "inventory/r5-task-threshold-labels-verification.json")
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    creation = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    sqlite = read_json(root / "inventory/r5-sqlite-schema-object-inventory.json")
    replay = report["replay"]
    pinned = BASELINES["community"][1]
    require(report["baseline_community_commit"] == locked["baseline_community_commit"] == pinned
            and report["wheel"] == current["wheel"] and report["wheel_source_commit"] == current["source_commit"]
            and report["original_stores_used"] is False, "Grafx inventory used another tag, wheel or store")
    require(replay["wheel_source_commit"] == release["source_commit"]
            and replay["wheel"]["sha256"] == release["wheel"]["sha256"]
            and replay["baseline_fixture"] == creation["raw_observations"]["baseline"]
            and creation["baseline"]["community"] == pinned and replay["storage_fixture"] == sqlite["artifact_bundle"],
            "Grafx replay is not bound to the tagged fixture and qualified backup run")
    expected = {row["id"]: row for row in grafx_matrix_rows(root / "inventory")}
    linked = {identity for identity, entry in entries.items() if REPORT in entry["evidence"]}
    require(linked == rows.keys() and all(matrix[key] == expected[key] and OBJECTS in entries[key]["evidence"] for key in linked),
            "Grafx object classifications or inventory links differ")
    for scope, name in SOURCES.items():
        path = PINNED_ADAPTERS + name
        installed = INSTALLED_ADAPTERS + name
        require(report["schema_sources"][scope] == {
            "pinned_path": path, "pinned_blob": git("rev-parse", f"{pinned}:{path}").decode().strip(),
            "installed_path": installed, "installed_blob": git("rev-parse", f"{current['source_commit']}:{installed}").decode().strip(),
        }, f"Grafx catalog source differs for {scope}")
        require(git("rev-parse", f"{release['source_commit']}:{installed}").decode().strip() ==
                report["schema_sources"][scope]["installed_blob"], f"Grafx replay uses another {scope} schema source")

    catalogs = catalog_definitions(rows)
    objects_by_scope = {scope: dict(sorted(Counter(row["kind"] for row in rows.values() if row["scope"] == scope).items()))
                        for scope in SOURCES}
    require(report["objects_by_scope"] == objects_by_scope, "The Grafx inventory counts disagree")
    for scope, catalog in catalogs.items():
        qualified = locked["homes"]["baseline"][scope]
        require(sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest() == qualified["catalog_sha256"]
                and all(objects_by_scope[scope][kind] == qualified[key] for kind, key in TYPES.items()),
                f"Grafx census differs from the locked {scope} catalog")
    homes = report["homes"]
    require(homes.keys() == {"baseline", "initialized", "installed", "restored"}, "Missing Grafx replay home")
    tagged = read_json(root / "inventory/r5-scenario-board-policies-restart.json")
    smoke = current["release_qualification"]["installation_smoke"]
    smoke_home = Path(smoke["manifest"]["path"]).parents[2]
    require(report["inputs"] == {
        "baseline": (Path(tagged["editions"]["tagged"]["logs"][0]["path"]).parent / "home").as_posix(),
        "installed": (smoke_home / "serve-home").as_posix(),
        "initialized": (smoke_home / "init-home").as_posix(),
        "restored": (smoke_home / "recovered-home").as_posix(),
    }, "Original Grafx home references differ from the earlier qualification")
    require(replay["inputs"].keys() == homes.keys(), "Missing Grafx replay input directory")
    for home, reports in homes.items():
        require(reports.keys() == SOURCES.keys(), f"Missing Grafx scope in {home}")
        for scope, info in reports.items():
            measured = locked["homes"]["baseline"][scope]
            require(info["catalogs_checked"] > 0 and all(info[key] == measured[key] for key in (
                "tables", "node_tables", "relationship_tables", "embedding_spaces", "catalog_sha256", "logical_schema_sha256",
            )), f"Grafx {scope} schema changed in {home}")
    if verify_artifacts:
        verify_file(root, replay["wheel"])
        verify_file(root, replay["baseline_fixture"])
        for wheel in creation["tagged_wheels"].values():
            verify_file(root, wheel)
        with ZipFile(verify_file(root, replay["storage_fixture"])) as archive:
            smoke_result = json.loads(read_storage_artifact(archive, sqlite["backup_smoke"]["result"]))
            require(smoke_result["full_backup_restored"]
                    and smoke_result["provenance"]["wheel_sha256"] == replay["wheel"]["sha256"],
                    "The Grafx restore fixture comes from a different backup run")
        artifacts = report["artifacts"]
        runner = (root / artifacts["runner"]["path"]).read_text(encoding="utf-8")
        require(sha256(runner.encode()).hexdigest() == artifacts["runner"]["sha256_lf"], "The Grafx replay runner changed")
        measured = read_json(verify_file(root, artifacts["measurement"]))
        require(measured["homes"] == homes and measured["baseline_community_commit"] == pinned
                and measured["inputs"] == replay["inputs"] and measured["wheel_sha256"] == replay["wheel"]["sha256"]
                and measured["wheel_source_commit"] == replay["wheel_source_commit"]
                and measured["grafx_version"] == locked["grafx_version"],
                "Grafx measurement provenance differs from the installed release")
        definitions = json.loads(gzip.decompress(verify_file(root, artifacts["catalogs"]).read_bytes()))
        require(definitions == {name: catalogs for name in homes},
                "Physical Grafx definitions differ between the measured homes")
    return {"rows": len(rows), "by_scope": objects_by_scope,
            "catalogs_checked": sum(info["catalogs_checked"] for home in homes.values() for info in home.values()),
            "installed_endpoint_resolution": verify_graph_endpoint_resolution(root, verify_artifacts=verify_artifacts),
            "installed_physical_relationships": verify_installed_physical_relationships(
                root, catalogs["board"], verify_artifacts=verify_artifacts,
            ),
            "installed_projection_suite": verify_graph_projection_suite(root, read_json(root / ENDPOINT_REPORT)["installed_projection_suite"])}
