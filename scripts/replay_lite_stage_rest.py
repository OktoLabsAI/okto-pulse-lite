"""Replay installed Knowledge and Q&A routes before and after a process restart."""

from argparse import ArgumentParser
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sysconfig
from uuid import uuid4
from zipfile import ZipFile

from replay_lite_requirement_lint import RestCapture, create_spec, installed_server, store_integrity
from replay_lite_stage_creation import ROOT, read, write
from verify_lite_standard_followups import verify_file


STAGES = {"ideations": "ideation", "refinements": "refinement", "specs": "spec"}
ROLES = ("main", "peer")


def verify_packages(edition, report):
    if edition == "tagged":
        proofs = report["tagged_wheels"].values()
    else:
        digest = report["wheel_sha256"]
        proofs = [{"path": f"dist/historical/{digest}/okto_pulse_lite-0.4.3-py3-none-any.whl", "sha256": digest}]
    site = Path(sysconfig.get_path("purelib")).resolve(strict=True)
    installations = []
    for proof in proofs:
        wheel = verify_file(ROOT, proof)
        with ZipFile(wheel) as package:
            members = [entry for entry in package.infolist()
                       if not entry.is_dir() and not entry.filename.endswith(".dist-info/RECORD")]
            if not members or any((site / entry.filename).read_bytes() != package.read(entry) for entry in members):
                raise ValueError(f"Installed package bytes differ from {wheel}")
        installations.append({"wheel_sha256": proof["sha256"], "package_members": len(members)})
    return installations


def seed_draft_refinements(output, board_id, ideations):
    home = output / "home"
    path, = home.rglob("pulse.db")
    if not path.resolve().is_relative_to(home):
        raise ValueError("Refinement fixture resolved outside the disposable home")
    refinements = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as connection, connection:
        connection.execute("PRAGMA foreign_keys=ON")
        for role, ideation in ideations.items():
            refinement_id = str(uuid4())
            connection.execute(
                """INSERT INTO refinements (id, ideation_id, board_id, title, status, version, created_by)
                   VALUES (?, ?, ?, ?, 'draft', 1, ?)""",
                (refinement_id, ideation["id"], board_id, f"Refinement {role}", ideation["created_by"]),
            )
            refinements[role] = refinement_id
    return refinements


def replay(edition, output, report):
    capture = RestCapture(output)
    ids = {}

    def stage_call(label, path, payload=None, *, replayed=False):
        expected = report["cases"][label]
        method, _, route = expected["operation"].partition(":")
        body = capture(label, method, path, payload, expect=expected["status"])
        raw = capture.calls[label]
        raw["request_path"] = raw["route"]
        raw["route"] = route
        if replayed:
            assert raw == capture.calls[label.removesuffix(".restart")], label
        return body

    with installed_server(edition, output, 1) as origin:
        capture.origin = origin
        board = capture("fixture.board", "POST", "/boards", {"name": "Stage Knowledge and Q&A fixture"}, expect=201)["id"]
        ids[board] = "board_id"
        ideations = {
            role: capture(f"fixture.ideation.{role}", "POST", f"/boards/{board}/ideations",
                          {"title": f"Ideation {role}", "description": "Synthetic Stage fixture."}, expect=201)
            for role in ROLES
        }
        specs = {role: create_spec(capture, f"fixture.spec.{role}", board)["id"] for role in ROLES}
        parents = {"ideations": {role: row["id"] for role, row in ideations.items()},
                   "refinements": seed_draft_refinements(output, board, ideations), "specs": specs}
        missing = "00000000-0000-4000-8000-000000000099"
        ids[missing] = "missing_parent"
        readbacks = {}
        for stage, parent_type in STAGES.items():
            item_ids = {}
            for role in ROLES:
                parent = parents[stage][role]
                ids[parent] = f"{parent_type}_{role}"
                path = f"/{stage}/{parent}"
                for kind in ("knowledge", "qa"):
                    assert stage_call(f"{stage}.{role}.{kind}.empty", f"{path}/{kind}") == []
            for role in ROLES:
                path = f"/{stage}/{parents[stage][role]}"
                knowledge = stage_call(f"{stage}.{role}.knowledge.create", path + "/knowledge", {
                    "title": f"{parent_type} {role} knowledge",
                    "description": "Knowledge from the disposable Stage fixture.",
                    "content": f"Document for {parent_type} {role}.",
                    "mime_type": "text/plain",
                })
                question = stage_call(f"{stage}.{role}.qa.create", path + "/qa", {
                    "question": f"What should the {parent_type} {role} remember?",
                })
                item_ids[role] = knowledge["id"]
                ids[knowledge["id"]] = f"{parent_type}_{role}_knowledge"
                ids[question["id"]] = f"{parent_type}_{role}_question"
                for suffix, subpath in (("knowledge.list", "/knowledge"), ("knowledge.detail", f"/knowledge/{knowledge['id']}"),
                                        ("qa.list", "/qa")):
                    label, route = f"{stage}.{role}.{suffix}", path + subpath
                    stage_call(label, route)
                    readbacks[label] = route
            missing_path = f"/{stage}/{missing}"
            stage_call(f"{stage}.knowledge.missing_parent", missing_path + "/knowledge")
            stage_call(f"{stage}.qa.missing_parent", missing_path + "/qa")
            stage_call(f"{stage}.knowledge.wrong_parent", f"/{stage}/{parents[stage]['main']}/knowledge/{item_ids['peer']}")
            stage_call(f"{stage}.knowledge.missing_parent_detail", f"{missing_path}/knowledge/{item_ids['main']}")

    with installed_server(edition, output, 2) as origin:
        capture.origin = origin
        for label, path in readbacks.items():
            stage_call(label + ".restart", path, replayed=True)
    for name in list(capture.calls):
        if name.startswith("fixture."):
            capture.calls[name]["route"] = None
    assert {name for name, row in capture.calls.items() if row["route"]} == report["cases"].keys()
    write(output / "http.json", capture.calls)
    write(output / "ids.json", ids)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Run this installed replay in a disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-stage-rest-knowledge-qa-replay.json")
    installed = verify_packages(args.edition, report)
    replay(args.edition, output, report)
    write(output / "observed.json", {"edition": args.edition, "installed": installed, "original_stores_used": False,
                                     "sqlite_integrity": store_integrity(output)})
    print(f"{args.edition}: 72 Stage REST observations", flush=True)


if __name__ == "__main__":
    main()
