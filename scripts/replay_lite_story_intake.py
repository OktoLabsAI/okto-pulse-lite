"""Replay native Topic and Story operations through installed releases."""

from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path
import sqlite3
from time import sleep
from urllib.parse import urlencode

from replay_lite_requirement_lint import RestCapture, installed_server, store_integrity
from replay_lite_stage_creation import ROOT, read, write
from replay_lite_stage_rest import verify_packages
from verify_lite_inventory import verify_story_page_order


MISSING = "00000000-0000-4000-8000-000000000079"
TIE_TIME = "2026-01-01 12:00:00"


def set_fixture_story_tie(output, board, story_ids):
    home = output / "home"
    path, = home.rglob("pulse.db")
    if not path.resolve().is_relative_to(home):
        raise ValueError("The Story fixture database resolved outside its disposable home")
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as database, database:
        changed = database.executemany(
            "UPDATE stories SET updated_at = ? WHERE board_id = ? AND id = ?",
            [(TIE_TIME, board, identifier) for identifier in story_ids],
        ).rowcount
        assert changed == len(story_ids)


def replay(edition, output, report, *, ties):
    api = RestCapture(output)
    cases = report["cases"]
    identifiers = {MISSING: "missing"}
    readbacks = {}

    def record(label, payload):
        identifier = payload["id"]
        identifiers[identifier] = label
        return identifier

    def call(label, path, payload=None):
        expected = cases[label]
        method, route = expected["operation"].split(":", 1)
        if not ties and method != "GET" and expected["status"] < 300:
            sleep(1.1)
        response = api(label, method, path, payload, expect=expected["status"])
        api.calls[label].update(route=route, request_path=path)
        if label.endswith(".restart"):
            assert api.calls[label] == api.calls[label.removesuffix(".restart")], label
        elif label + ".restart" in cases:
            readbacks[label] = path
        return response

    def list_stories(label, owner, **params):
        query = "?" + urlencode(params) if params else ""
        return call(label, f"/boards/{owner}/stories" + query)

    with installed_server(edition, output, 1) as origin:
        api.origin = origin
        board, control = (record(role, api(f"fixture.{role}", "POST", "/boards", {"name": role}, expect=201))
                          for role in ("story-intake", "story-control"))
        main_topic, side_topic, empty_topic, foreign_topic = (
            record(label, call(label, f"/boards/{owner}/topics", {"name": label.replace("-", " ").title()}))
            for label, owner in (("main-topic", board), ("side-topic", board),
                                 ("empty-topic", board), ("foreign-topic", control))
        )
        call("topic.rename", f"/topics/{main_topic}", {"name": "Renamed Main Topic"})
        call("topic.delete.empty", f"/topics/{empty_topic}")
        call("topic.list.missing_board", f"/boards/{MISSING}/topics")

        stories = {}
        for role, topic in (("forward", main_topic), ("reverse", main_topic), ("convert", side_topic),
                            ("reuse", main_topic), ("archive", side_topic), ("foreign", foreign_topic)):
            label = f"{role}-story"
            owner = control if role == "foreign" else board
            story = call(label, f"/boards/{owner}/stories", {
                "title": f"{role.title()} Story", "description": f"Intake fixture for {role}", "topic_id": topic,
                "actor": "Operator", "goal": "Record the request", "benefit": "Preserve the Story history",
            })
            stories[role] = record(label, story)
        if ties:
            set_fixture_story_tie(output, board, [identifier for role, identifier in stories.items() if role != "foreign"])
        call("story.create.foreign_topic", f"/boards/{board}/stories", {
            "title": "Wrong Topic", "description": "Boundary control", "topic_id": foreign_topic,
        })
        list_stories("story.list.missing_board", MISSING)
        call("story.get.missing", f"/stories/{MISSING}")
        call("topic.list.initial", f"/boards/{board}/topics")
        call("topic.delete.nonempty", f"/topics/{main_topic}")
        default = list_stories("story.list.default", board)
        assert len(default["items"]) == 5
        list_stories("story.list.offset", board, offset=1)
        assert {row["id"] for row in list_stories("story.list.side_topic", board, topic_id=side_topic)["items"]} == {
            stories["convert"], stories["archive"],
        }
        assert [row["id"] for row in list_stories("story.list.control", control)["items"]] == [stories["foreign"]]
        assert [row["id"] for row in list_stories("story.list.search", board, search="Forward")["items"]] == [stories["forward"]]
        list_stories("story.list.invalid_limit", board, limit=0)

        story_paths = {role: f"/stories/{identifier}" for role, identifier in stories.items()}
        ideations = {}
        for role, owner in (("forward", board), ("reverse", board), ("reuse", board), ("foreign", control)):
            label = f"{role}-ideation"
            ideations[role] = record(label, api(f"fixture.{label}", "POST", f"/boards/{owner}/ideations", {
                "title": f"{role.title()} Ideation", "description": "Story linkage fixture",
            }, expect=201))
        patched = call("story.patch", story_paths["forward"], {"title": "Forward Story revised", "labels": ["intake"]})
        assert patched["title"] == "Forward Story revised" and patched["labels"] == ["intake"]
        call("story.move.invalid", story_paths["forward"] + "/move", {"status": "converted"})
        call("story.link.not_ready", story_paths["forward"] + "/ideations", {"ideation_id": ideations["forward"]})
        conversion_path = f"/boards/{board}/stories/convert-to-ideation"
        call("story.convert.not_ready", conversion_path, {"story_ids": [stories["convert"]]})
        for role in ("forward", "reverse", "convert", "reuse"):
            for status in ("triage", "ready"):
                moved = call(f"story.move.{role}.{status}", story_paths[role] + "/move", {"status": status})
                assert moved["status"] == status
        call("story.link.foreign_ideation", story_paths["forward"] + "/ideations", {"ideation_id": ideations["foreign"]})
        linked = call("story.link.forward", story_paths["forward"] + "/ideations", {"ideation_id": ideations["forward"]})
        assert linked["ideation_links"][0]["ideation_id"] == ideations["forward"]
        record("forward-link", linked["ideation_links"][0])
        call("story.link.duplicate", story_paths["forward"] + "/ideations", {"ideation_id": ideations["forward"]})
        reverse_path = f"/ideations/{ideations['reverse']}/stories"
        call("story.link.batch_scope", reverse_path, {"story_ids": [stories["reverse"], stories["foreign"]]})
        rolled_back = call("story.link.batch_rollback", story_paths["reverse"])
        assert rolled_back["status"] == "ready" and rolled_back["ideation_links"] == []
        call("story.link.reverse", reverse_path, {"story_ids": [stories["reverse"]]})
        linked = call("story.get.reverse", story_paths["reverse"])
        assert linked["ideation_links"][0]["ideation_id"] == ideations["reverse"]
        record("reverse-link", linked["ideation_links"][0])
        converted = call("story.convert.create", conversion_path, {"story_ids": [stories["convert"]]})
        record("converted-ideation", converted["ideation"])
        record("created-conversion-link", converted["links"][0])
        reused = call("story.convert.reuse", conversion_path, {
            "story_ids": [stories["reuse"]], "ideation_id": ideations["reuse"],
        })
        assert reused["ideation"]["id"] == ideations["reuse"]
        record("reused-conversion-link", reused["links"][0])
        assert call("story.get.reuse", story_paths["reuse"])["status"] == "converted"

        assert call("story.archive", story_paths["archive"])["archived"] is True
        hidden = list_stories("story.list.archive_hidden", board)
        visible = list_stories("story.list.archive_visible", board, include_archived="true")
        assert stories["archive"] not in {row["id"] for row in hidden["items"]}
        assert stories["archive"] in {row["id"] for row in visible["items"]}
        call("story.move.archived", story_paths["archive"] + "/move", {"status": "triage"})
        assert call("story.restore", story_paths["archive"] + "/restore")["archived"] is False
        assert stories["archive"] in {row["id"] for row in list_stories("story.list.restored", board)["items"]}
        call("story.archive.again", story_paths["archive"])
        merged = call("topic.merge", f"/topics/{side_topic}/merge", {"target_topic_id": main_topic})
        assert merged["moved_count"] == 2 and merged["source"]["archived"] is True
        converted = call("story.get.convert", story_paths["convert"])
        assert converted["status"] == "converted" and converted["topic_id"] == main_topic
        archived = call("story.get.archived", story_paths["archive"])
        assert archived["archived"] is True and archived["topic_id"] == main_topic
        call("story.get.forward", story_paths["forward"])
        assert len(list_stories("story.list.linked", board, linked="true")["items"]) == 4
        list_stories("story.list.final", board, include_archived="true")
        call("topic.list.final", f"/boards/{board}/topics")
        list_stories("story.list.control.final", control)
        if edition == "tagged":
            # Let the pinned dispatcher finish the fixture's writes before a clean shutdown.
            sleep(12)

    with installed_server(edition, output, 2) as origin:
        api.origin = origin
        for label, path in readbacks.items():
            call(label + ".restart", path)
    for name, row in api.calls.items():
        if name not in cases:
            row["route"] = None
    assert {name for name, row in api.calls.items() if row["route"]} == cases.keys()
    verify_story_page_order(api.calls, expect_ties=ties)
    write(output / "http.json", api.calls)
    write(output / "ids.json", identifiers)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ties", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Run the replay in a fresh disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-story-intake-rest-replay.json")
    runtime = verify_packages(args.edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    replay(args.edition, output, report, ties=args.ties)
    write(output / "observed.json", {"edition": args.edition, "ties": args.ties, "installed": runtime,
                                     "original_stores_used": False, "sqlite_integrity": store_integrity(output)})
    print(f"{args.edition}: {len(report['cases'])} Story and Topic responses, including nine after restart", flush=True)


if __name__ == "__main__":
    main()
