"""Finish Story Intake readbacks when an isolated server settled after its stop deadline."""

from argparse import ArgumentParser
import json
from pathlib import Path

from replay_lite_requirement_lint import RestCapture, installed_server, store_integrity
from replay_lite_stage_creation import ROOT, read, write
from replay_lite_stage_rest import verify_packages
from replay_lite_story_intake import MISSING
from verify_lite_inventory import verify_story_page_order


SETTLED = "community.shutdown.settled_after_failed_deadline families=event_dispatcher errors=0"
DEADLINE = "Shutdown deadline failed; retained work subsequently settled."


def shutdown_kind(path):
    log = path.read_text(encoding="utf-8", errors="replace")
    if SETTLED in log and DEADLINE in log:
        return "settled_after_deadline"
    if "Application shutdown complete." in log and "kg.shutdown.graphs_closed" in log and "stop_failed" not in log:
        return "clean"
    raise ValueError(f"Missing evidence of server shutdown in {path}")


def recover_ids(rows):
    labels = ("main-topic", "side-topic", "empty-topic", "foreign-topic", "forward-story", "reverse-story",
              "convert-story", "reuse-story", "archive-story", "foreign-story", "fixture.story-intake",
              "fixture.story-control", "fixture.forward-ideation", "fixture.reverse-ideation",
              "fixture.reuse-ideation", "fixture.foreign-ideation")
    generated = {MISSING: "missing"}
    generated.update({rows[label]["body"]["id"]: label.removeprefix("fixture.") for label in labels})
    for name, label in (("story.link.forward", "forward-link"), ("story.get.reverse", "reverse-link")):
        generated[rows[name]["body"]["ideation_links"][0]["id"]] = label
    created = rows["story.convert.create"]["body"]
    generated[created["ideation"]["id"]] = "converted-ideation"
    generated[created["links"][0]["id"]] = "created-conversion-link"
    generated[rows["story.convert.reuse"]["body"]["links"][0]["id"]] = "reused-conversion-link"
    return generated


def complete(edition, output, report, *, ties):
    original = output / "http.json"
    raw = json.loads(original.read_bytes())
    cases = report["cases"]
    captured = raw.keys() & cases.keys()
    initial = {name for name in cases if not name.endswith(".restart")}
    if captured not in (initial, cases.keys()):
        raise ValueError("Use a fixture with all initial requests and either all or none of the restart reads")
    phase1 = shutdown_kind(output / "serve-1.log")
    store_integrity(output)
    ids = recover_ids(raw)
    if captured == initial:
        if phase1 != "settled_after_deadline":
            raise ValueError("A prior deadline must have settled before resuming the fixture")
        raw.update(read_back(edition, output, raw, cases))
    phase2 = shutdown_kind(output / "serve-2.log")
    if "settled_after_deadline" not in (phase1, phase2):
        raise ValueError("The original fixture already completed without a shutdown deadline")
    for name, row in raw.items():
        if name not in cases:
            row["route"] = None
        elif name.endswith(".restart"):
            before = raw[name.removesuffix(".restart")]
            row.update(route=before["route"], request_path=before["request_path"])
            if row != before:
                raise ValueError(f"Native response changed after restart: {name}")
    verify_story_page_order(raw, expect_ties=ties)
    write(original, raw)
    write(output / "ids.json", ids)
    return {"initial": phase1, "restart": phase2}


def read_back(edition, output, raw, cases):
    capture = RestCapture(output)
    capture.path = output / "restart-http.json"
    try:
        with installed_server(edition, output, 2) as origin:
            capture.origin = origin
            for name, expected in cases.items():
                if not name.endswith(".restart"):
                    continue
                before = raw[name.removesuffix(".restart")]
                path = before.get("request_path", before["route"])
                capture(name, "GET", path, expect=expected["status"])
                result = capture.calls[name]
                if result["body"] != before["body"]:
                    raise ValueError(f"Native response changed after restart: {name}")
                before.update(route=expected["operation"].split(":", 1)[1], request_path=path)
                result.update(route=before["route"], request_path=path)
    except RuntimeError as exc:
        if str(exc) != f"The server stopped with 1: {output / 'serve-2.log'}":
            raise
        if shutdown_kind(output / "serve-2.log") != "settled_after_deadline":
            raise
    return capture.calls


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ties", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve(strict=True)
    if output.is_relative_to(ROOT) or not output.is_relative_to(Path.home() / "AppData/Local/Temp"):
        raise ValueError("Reopen only a completed Story Intake fixture in the Windows temporary directory")
    report = read("r5-story-intake-rest-replay.json")
    runtime = verify_packages(args.edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    shutdowns = complete(args.edition, output, report, ties=args.ties)
    write(output / "observed.json", {"edition": args.edition, "ties": args.ties, "installed": runtime,
                                     "original_stores_used": False, "sqlite_integrity": store_integrity(output),
                                     "shutdowns": shutdowns})
    print(f"{args.edition}: verified nine Story Intake readbacks from the existing fixture", flush=True)


if __name__ == "__main__":
    main()
