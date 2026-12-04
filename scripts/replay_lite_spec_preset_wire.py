"""Replay Spec permission declarations and installed wire behavior before and after correction."""

from argparse import ArgumentParser
import json
from pathlib import Path

from replay_lite_preset_pair import server
from replay_lite_requirement_lint import RestCapture, store_integrity
from replay_lite_stage_creation import OPENER, ROOT, read, write
from replay_lite_stage_rest import verify_packages


def manifest_observations(catalog):
    from core.domain.permissions import (
        LITE_SPEC_REOPEN_PERMISSION_INTRODUCTION_V1,
        LITE_SPEC_START_PERMISSION_INTRODUCTION_V1,
        PermissionSet,
    )

    output = {}
    for manifest in (LITE_SPEC_REOPEN_PERMISSION_INTRODUCTION_V1, LITE_SPEC_START_PERMISSION_INTRODUCTION_V1):
        leaf, = manifest.leaves
        authority = manifest.historical_authority_for(leaf)
        assert authority
        roles = {}
        for preset in catalog:
            assert preset["is_builtin"]
            name = preset["name"]
            flags = PermissionSet(preset["flags"])
            roles[name] = {"declared": leaf in manifest.grants_for(name), "effective": flags.has(leaf),
                           "historical": flags.has(authority)}
        output[manifest.version] = {"leaf": leaf, "historical_authority": authority, "roles": roles}
    return output


def replay(output):
    capture = RestCapture(output)
    with server("lite", output, 1) as origin:
        capture.origin = origin
        board = capture("fixture.board", "POST", "/boards", {"name": "Spec permission wire fixture"}, expect=201)
        catalog = capture("list", "GET", "/presets")
        exported = capture("export", "GET", "/presets/export")
        projection = capture("board_permissions", "GET", f"/me/permissions?board_id={board['id']}")
        assert projection["board_id"] == board["id"]
        assert [preset["id"] for preset in catalog] == [preset["id"] for preset in exported["items"]]
        with OPENER.open(origin + "/openapi.json", timeout=100) as response:
            document = json.load(response)
    paths = {"list": "/presets", "export": "/presets/export", "board_permissions": "/me/permissions"}
    for name, route in paths.items():
        row = capture.calls[name]
        row.update(request_path=row["route"], route="/api/v1" + route)
    capture.calls["fixture.board"]["route"] = None
    ids = {preset["id"]: f"preset-{preset['name']}" for preset in catalog}
    ids[board["id"]] = "fixture-board"
    write(output / "rest.json", capture.calls)
    write(output / "ids.json", ids)
    write(output / "permissions.json", manifest_observations(catalog))
    write(output / "openapi.json", document)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("before", "after"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Use a disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-spec-preset-manifest-verification.json")
    runtime = verify_packages("lite", {"wheel_sha256": report["wheels"][args.stage]["sha256"]})
    replay(output)
    write(output / "observed.json", {"stage": args.stage, "installed": runtime, "original_stores_used": False,
                                     "sqlite_integrity": store_integrity(output)})
    print(f"{args.stage}: captured installed Spec permission wire and declarations", flush=True)


if __name__ == "__main__":
    main()
