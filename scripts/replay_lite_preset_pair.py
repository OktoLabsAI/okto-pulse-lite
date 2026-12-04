"""Capture the installed preset lifecycle on isolated historical stores."""

from argparse import ArgumentParser
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

from finish_lite_story_intake import shutdown_kind
from replay_lite_requirement_lint import installed_server, store_integrity
from replay_lite_stage_creation import OPENER, ROOT, read, write
from replay_lite_stage_rest import verify_packages
from verify_lite_rest_regressions import IMPORTED_FIXTURE


MISSING = "00000000-0000-4000-8000-000000000078"
REJECTED_ID = "r5-fixture-rejected-preset"


@contextmanager
def server(edition, output, phase):
    log = output / f"serve-{phase}.log"
    try:
        with installed_server(edition, output, phase) as origin:
            yield origin
    except RuntimeError as exc:
        if str(exc) != f"The server stopped with 1: {log}" or shutdown_kind(log) != "settled_after_deadline":
            raise


def false_flags(value):
    return {key: false_flags(child) if isinstance(child, dict) else False for key, child in value.items()}


def envelope(*items):
    return {"schema_version": "1", "kind": "presets", "items": list(items)}


def replay(edition, output, cases):
    observations = {}
    identifiers = {MISSING: "missing-preset"}
    readbacks = {}

    def capture(label, path, payload=None):
        case = cases[label]
        method, route = case["operation"].split(":", 1)
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(origin + "/api/v1" + path, data, method=method, headers={"Content-Type": "application/json"})
        try:
            response = OPENER.open(request, timeout=100)
        except HTTPError as exc:
            response = exc
        with response:
            status = response.code
            content = response.read()
        body = json.loads(content) if content and response.headers.get_content_type() == "application/json" else (
            content.decode() if content else None
        )
        observations[label] = {"method": method, "route": route, "request_path": path, "status": status, "body": body}
        write(output / "http.json", observations)
        if status != case["status"]:
            raise ValueError(f"{label}: expected {case['status']}, received {status}: {body}")
        if label + ".restart" in cases:
            readbacks[label] = path
        return body

    with server(edition, output, 1) as origin:
        initial = capture("list.initial", "/presets")
        for preset in initial:
            assert preset["is_builtin"]
            identifiers[preset["id"]] = f"preset-{preset['name']}"
        spec, = (preset for preset in initial if preset["name"] == "Spec")
        flags = false_flags(spec["flags"])
        invalid_flags = {"board": {"read": "not-a-boolean"}}
        capture("create.nonboolean", "/presets", {"name": "Invalid fixture", "flags": invalid_flags})
        created = capture("create.custom", "/presets", {"name": "Replay Parent", "flags": flags})
        parent = created["id"]
        identifiers[parent] = "custom-parent"
        capture("clone.missing", f"/presets/{MISSING}/clone", {"name": "Missing parent fixture"})
        clone = capture("clone.custom", f"/presets/{parent}/clone", {"name": "Replay Child"})
        child = clone["id"]
        identifiers[child] = "custom-child"
        assert clone["base_preset_id"] == parent and clone["flags"] == created["flags"]
        capture("delete.inherited_parent", f"/presets/{parent}")
        capture("update.builtin", f"/presets/{spec['id']}", {"name": "Renamed Spec fixture"})
        capture("delete.builtin", f"/presets/{spec['id']}")
        changed = deepcopy(flags)
        changed["board"]["read"] = True
        revised = capture("update.custom", f"/presets/{parent}", {"description": "Updated fixture", "flags": changed})
        inherited = capture("list.inherited", "/presets")
        child_row, = (row for row in inherited if row["id"] == child)
        assert child_row["flags"] == revised["flags"] and child_row["base_preset_id"] == parent
        custom_export = capture("export.custom", f"/presets/{parent}/export")
        capture("export.missing", f"/presets/{MISSING}/export")

        import_path = "/presets/import"
        capture("import.malformed", import_path, {"schema_version": "1", "kind": "presets", "items": {}})
        rejected = {"id": REJECTED_ID, "name": "Rejected batch fixture", "flags": flags}
        capture("import.invalid_leaf_tagged_defect", import_path, envelope(
            rejected, {"name": "Invalid typed member", "flags": invalid_flags},
        ))
        capture("export.absent_after_invalid_leaf", f"/presets/{REJECTED_ID}/export")
        capture("import.reject_unknown_field", import_path, envelope({**rejected, "unknown_fixture_field": True}))
        item = {"id": IMPORTED_FIXTURE, "name": "Replay Imported", "description": "New fixture",
                "flags": {"board": {"read": True}}}
        preview = capture("import.preview", import_path + "?dry_run=true", envelope(item))
        assert preview["created"] == 1 and preview["dry_run"] is True
        imported_path = f"/presets/{IMPORTED_FIXTURE}/export"
        capture("export.absent_after_preview", imported_path)
        imported = capture("import.commit", import_path, envelope(item))
        assert imported["created"] == 1 and imported["dry_run"] is False
        replacement = {**custom_export["items"][0], "description": "Confirmed replacement", "flags": flags}
        refused = capture("import.refuse_unconfirmed_replace", import_path, envelope(replacement))
        assert refused["created"] == 0 and refused["skipped"][0]["reason"] == "replacement_requires_confirmation"
        confirmed = capture("import.confirm_replace", import_path + "?replace_existing=true", envelope(replacement))
        assert confirmed["replaced"] == 1
        exported = capture("export.replaced", f"/presets/{parent}/export")
        assert exported["items"][0]["description"] == replacement["description"]
        assert capture("delete.child", f"/presets/{child}") is None
        capture("delete.child_already_absent", f"/presets/{child}")
        capture("export.child_absent", f"/presets/{child}/export")
        capture("list.final", "/presets")
        capture("export.catalog", "/presets/export")
        capture("export.imported", imported_path)

    store_integrity(output)
    with server(edition, output, 2) as origin:
        for label, path in readbacks.items():
            capture(label + ".restart", path)
    assert observations.keys() == cases.keys()
    write(output / "ids.json", identifiers)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Use a disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-rest-regression-and-preset-evidence.json")
    runtime = verify_packages(args.edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    replay(args.edition, output, report["preset_replay"]["cases"])
    write(output / "observed.json", {"edition": args.edition, "installed": runtime,
                                     "original_stores_used": False, "sqlite_integrity": store_integrity(output)})
    print(f"{args.edition}: verified all 33 preset responses", flush=True)


if __name__ == "__main__":
    main()
