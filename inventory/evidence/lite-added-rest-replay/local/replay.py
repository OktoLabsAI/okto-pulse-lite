"""Exercise eight current Lite REST destinations with native isolated state."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent / "helper"))
from stage_replay import opener, serve, write_json

lab = Path(__file__).resolve().parent
repo = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
package = json.loads((repo / "inventory/r5-excalidraw-import-keyboard.json").read_bytes())
package["wheel"] = {"path": "dist/excalidraw-import/okto_pulse_lite-0.4.3-py3-none-any.whl",
                    "sha256": "c64ba34a260da3c9049276458d3a295d6c7001c4df5faccd4be188902f7b4bc5"}
wheel = package["wheel"]
artifact = Path(os.environ["REPLAY_LITE_WHEEL"])
assert sha256(artifact.read_bytes()).hexdigest() == wheel["sha256"]
installed = Path(sys.prefix) / "Lib/site-packages"
with ZipFile(artifact) as archive:
    members = [name for name in archive.namelist() if name.startswith(("core/", "pulse_lite/"))]
    assert members and all(archive.read(name) == (installed / name).read_bytes() for name in members)
sources = [installed.as_posix()] * 2
work = lab / (sys.argv[1] if len(sys.argv) == 2 else "replay")
assert work.resolve().is_relative_to(lab)
work.mkdir()
home = work / "home"
cases = {}


def call(method, path, status, payload=None, *, secret=None, query=None, label=None):
    url = origin + "/api/v1" + path + ("?" + urlencode(query) if query else "")
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    request = Request(url, None if payload is None else json.dumps(payload).encode(), headers, method=method)
    try:
        response = opener.open(request, timeout=40)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        data = json.loads(raw) if raw else None
        if label:
            assert label not in cases
            cases[label] = response.status
        assert response.status == status, (label, method, path, response.status, data)
        return data


def create_card(board, spec, title):
    return call("POST", f"/boards/{board}/cards", 201, {"title": title, "spec_id": spec})["card"]["id"]


def mention_summary(secret, path, label):
    data = call("GET", path + "/summary", 200, secret=secret, label=label)
    return {key: data[key] for key in ("total_mentions", "unseen_mentions", "seen_count")}


def read_snapshot(label):
    history = call("GET", mentions, 200, secret=secret, query={"include_seen": "true"},
                   label=f"{label}.mention_history")
    summary = mention_summary(secret, mentions, f"{label}.mention_summary")
    feed = call("GET", activity, 200, secret=secret, query={"action": "card_created"},
                label=f"{label}.activity")
    schema = call("GET", architecture, 200, label=f"{label}.architecture_schema")
    state = call("GET", f"/cards/{card}", 200)
    source = call("GET", f"/specs/{spec}", 200)
    source_screen, = [row for row in source["screen_mockups"] if row["id"] == screen]
    snapshot, = state["screen_mockups"]
    copied, = [row for row in state["comments"] if response_text in row["content"]]
    assert source_screen["annotations"] == [annotation]
    assert snapshot["id"] == screen and snapshot["html_content"] == source_html
    assert question_text in copied["content"] and response_text in copied["content"]
    assert {row["card_id"] for row in feed} == {card, second}
    assert schema["success"] is True and {"mermaid", "excalidraw_json"} <= set(schema["schema"]["allowed_values"]["diagram.format"])
    assert {row["item_id"]: row["seen"] for row in history["mentions"]} == {mention: True, question: False}
    assert summary == {"total_mentions": 2, "unseen_mentions": 1, "seen_count": 1}
    return {"history": history, "summary": summary, "activity": feed, "schema": schema,
            "source_annotation": annotation, "card_mockup": snapshot, "copied_comment": copied}


with serve("lite", work, home, 1, sources) as origin:
    board = call("POST", "/boards", 201, {"name": "REST additions fixture"})["id"]
    foreign = call("POST", "/boards", 201, {"name": "Unassigned REST fixture"})["id"]
    call("POST", f"/boards/{board}/runtime/activate", 200)
    call("PATCH", f"/boards/{board}", 200, {"settings": {"allow_agent_self_answering": True}})
    actor = call("POST", "/agents", 201, {"name": "R5Probe"})
    secret = actor["reveal_once_secret"]
    call("POST", f"/agents/{actor['agent']['id']}/boards/{board}", 201)
    spec = call("POST", f"/boards/{board}/specs", 201, {
        "title": "Mockup and mention source", "delivery_context": "greenfield",
    })["id"]
    card = create_card(board, spec, "Context destination")
    second = create_card(board, spec, "Activity page control")
    activity = f"/boards/{board}/activity"
    mentions = f"/boards/{board}/me/mentions"
    architecture = f"/boards/{board}/architecture/schema"
    mention = call("POST", f"/comments/card/{card}", 201, {"content": "@R5Probe check the local import."})["id"]
    question = call("POST", f"/specs/{spec}/qa", 201, {"question": "@R5Probe confirm visibility?"})["id"]
    question_text = "Where is the preview rendered?"
    response_text = "In the disposable Board preview."
    answered = call("POST", f"/specs/{spec}/qa", 201, {"question": question_text})["id"]
    call("POST", f"/specs/{spec}/qa/{answered}/answer", 200, {"answer": response_text})
    source_html = "<main><p>Import preview</p></main>"
    screen = call("POST", f"/spec/{spec}/screen-mockups", 201,
                  {"title": "Import preview", "html_content": source_html})["screen"]["id"]
    note = "Keep the preview summary visible."
    annotation_path = f"/boards/{board}/spec/{spec}/screen-mockups/{screen}/annotations"
    annotation = call("POST", annotation_path, 201, {"text": note}, label="annotation.create")["annotation"]
    assert annotation["text"] == note and annotation["author_id"] == "local-user"
    prefix = f"/boards/{board}/specs/{spec}/cards/{card}"
    first_copy = call("POST", prefix + "/copy-mockups", 200, {"screen_ids": [screen]}, label="mockups.copy")
    second_copy = call("POST", prefix + "/copy-mockups", 200, {"screen_ids": [screen]}, label="mockups.replay")
    assert first_copy["copied"] == 1 and second_copy["copied"] == 0
    call("POST", prefix + "/copy-mockups", 422, {"screen_ids": ["missing-screen"]}, label="mockups.invalid_selection")
    call("POST", f"/boards/{board}/card/{card}/screen-mockups/{screen}/annotations", 409,
         {"text": "Cannot write to the snapshot"}, label="annotation.read_only_snapshot")
    qa_copy = call("POST", prefix + "/copy-answered-qa", 200, label="qa.copy")
    assert qa_copy["copied"] == 1
    before_list = call("GET", mentions, 200, secret=secret, label="mentions.list")
    assert before_list["unseen_count"] == 2
    assert {row["item_id"]: row["type"] for row in before_list["mentions"]} == {mention: "comment", question: "spec_qa"}
    initial = mention_summary(secret, mentions, "mentions.summary")
    assert initial == {"total_mentions": 2, "unseen_mentions": 2, "seen_count": 0}
    mark = call("POST", mentions + "/seen", 200, {"item_ids": [mention, mention]}, secret=secret, label="mentions.mark_seen")
    repeat = call("POST", mentions + "/seen", 200, {"item_ids": [mention]}, secret=secret, label="mentions.repeat_seen")
    assert mark["marked_count"] == 1 and repeat["marked_count"] == 0
    call("GET", mentions, 401, label="mentions.missing_key")
    call("GET", f"/boards/{foreign}/me/mentions", 404, secret=secret, label="mentions.unassigned")
    paging = {"action": "card_created", "limit": 1, "envelope": "true"}
    page = call("GET", activity, 200, secret=secret, query=paging, label="activity.first_page")
    assert page["next_cursor"]
    following = call("GET", activity, 200, secret=secret,
                     query={**paging, "cursor": page["next_cursor"]}, label="activity.next_page")
    assert len(page["items"]) == len(following["items"]) == 1
    assert {page["items"][0]["card_id"], following["items"][0]["card_id"]} == {card, second}
    call("GET", activity, 400, secret=secret,
         query={**paging, "action": "comment_added", "cursor": page["next_cursor"]}, label="activity.cursor_scope")
    call("GET", f"/boards/{foreign}/activity", 404, secret=secret, label="activity.unassigned")
    call("GET", "/boards/00000000-0000-4000-8000-000000000031/architecture/schema", 404, label="architecture.missing_board")
    before = read_snapshot("before")
    write_json(work / "before.json", before)
    print("Eight installed REST destinations exercised; restarting", flush=True)

with serve("lite", work, home, 2, sources) as origin:
    after = read_snapshot("restart")
    assert after == before
    mark_restart = call("POST", mentions + "/seen", 200, {"item_ids": [mention]}, secret=secret,
                        label="restart.mentions.repeat_seen")
    assert mark_restart["marked_count"] == 0
    write_json(work / "restart.json", after)

write_json(work / "results.json", {
    "wheel": wheel, "source_commit": package["source_commit"], "installed_package_members": len(members),
    "original_stores_used": False, "phases": cases,
    "outcomes": {"annotation_author": annotation["author_id"], "mockup_copies": [first_copy["copied"], second_copy["copied"]],
                 "answered_qa_copied": qa_copy["copied"], "marked_seen": [mark["marked_count"], repeat["marked_count"],
                                                                        mark_restart["marked_count"]],
                 "initial_summary": initial, "activity_pages": [len(page["items"]), len(following["items"])]},
    "stable_readbacks": sorted(before),
})
print("Verified native persistence and seven stable reads across the restart", flush=True)
