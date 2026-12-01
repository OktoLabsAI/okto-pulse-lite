"""Replay native Card collaboration, dependencies and Spec planning over installed REST."""
from datetime import datetime
from pathlib import Path
from time import monotonic, sleep
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, opener, write_json

directory = Path(__file__).resolve().parent / sys.argv[1]
phase = sys.argv[2]
attempt = sys.argv[3] if len(sys.argv) > 3 else "main"
missing = "00000000-0000-4000-a000-000000000002"
card_route = "/api/v1/cards/{card_id}"
spec_route = "/api/v1/specs/{spec_id}"
board_spec_route = "/api/v1/boards/{board_id}/specs/{spec_id}"

def ready(number):
    path = directory / f"ready-{number}.json"
    deadline = monotonic() + 160
    while monotonic() < deadline:
        if path.exists():
            try:
                return json.loads(path.read_bytes())["origin"]
            except json.JSONDecodeError:
                pass
        sleep(.3)
    raise TimeoutError(path)

class Session(Replay):
    def __init__(self, board, number):
        super().__init__(directory)
        self.origin = ready(number)
        self.board = board
        self.readbacks = {}
        self.specs = {}
        self.card_revisions = {}

    def request(self, case, method, uri, route=None, status=200, payload=None, persistent=False):
        name = self.board + "." + case
        req = Request(self.origin + "/api/v1" + uri, method=method)
        if payload is not None:
            req.data = json.dumps(payload).encode()
            req.add_header("Content-Type", "application/json")
        try:
            response = opener.open(req, timeout=75)
        except HTTPError as exc:
            response = exc
        with response:
            data = response.read()
            content_type = response.headers.get_content_type()
            content = json.loads(data) if data and content_type == "application/json" else data.decode() if data else None
            record = {"method": method, "route": route, "status": response.status, "body": content}
            if content_type == "text/markdown":
                record["download_headers"] = {"media_type": content_type, "disposition": response.headers["Content-Disposition"]}
        assert name not in self.cases
        self.cases[name] = record
        assert record["status"] == status, (case, status, str(record)[:1400])
        if persistent:
            self.readbacks[name] = (uri, route, status)
        return content

    def seed_board(self, label, settings=None):
        if attempt in {"retained", "complete", "structure", "authored"}:
            seed_group = "dependencies" if self.board == "structure" and label == "foreign" else self.board
            previous = json.loads((directory / (seed_group + "-main.json")).read_bytes())["cases"]
            known = previous.get(seed_group + "." + label)
            if known is not None and known["status"] == 201:
                return self.remember(self.board + ":" + label, known["body"]["id"])
        payload = {"name": f"REST {self.board} {label} {attempt}"}
        if settings is not None:
            payload["settings"] = settings
        row = self.request(label, "POST", "/boards", status=201, payload=payload)
        return self.remember(self.board + ":" + label, row["id"])

    def seed_card(self, board, label, **fields):
        if "spec_id" not in fields:
            if board not in self.specs:
                self.seed_spec(board, "spec-" + label)
            fields["spec_id"] = self.specs[board]
        result = self.request(label, "POST", f"/boards/{board}/cards", status=201,
                              payload={"title": f"Fixture {label}", **fields})
        identity = self.remember(self.board + ":" + label, result["card"]["id"])
        self.card_revisions[identity] = result["revision"]
        return identity

    def seed_spec(self, board, label="spec"):
        row = self.request(label, "POST", f"/boards/{board}/specs", status=201,
                           payload={"title": "Fixture Spec", "delivery_context": "greenfield"})
        self.remember(self.board + ":" + label, row["id"])
        self.specs[board] = row["id"]
        return row

def dependencies(r):
    board = r.seed_board("work")
    elsewhere = r.seed_board("foreign")
    current, upstream, extra = (r.seed_card(board, name) for name in ("current", "upstream", "extra"))
    foreign = r.seed_card(elsewhere, "foreign-card")
    mutation = card_route + "/dependencies/{depends_on_id}"
    listing = card_route + "/dependencies"

    def add(case, subject, source, status=201):
        return r.request(case, "POST", f"/cards/{subject}/dependencies/{source}", mutation, status)

    one = add("add.current", current, upstream)
    assert add("add.idempotent", current, upstream) == one
    two = add("add.extra", extra, upstream)
    for label, row in (("primary-edge", one), ("peer-edge", two)):
        r.remember(r.board + ":" + label, row["id"])
    assert one["card_id"] == current and one["depends_on_id"] == upstream
    add("add.reverse_cycle", upstream, current, 409)
    add("add.self", current, current, 409)
    add("add.cross_board", current, foreign, 404)
    add("add.missing", current, missing, 404)
    initial = r.request("list.before", "GET", f"/cards/{current}/dependencies", listing)
    assert len(initial) == 1 and initial[0]["id"] == upstream, initial
    r.request("delete.current", "DELETE", f"/cards/{current}/dependencies/{upstream}", mutation, 204)
    r.request("delete.absent", "DELETE", f"/cards/{current}/dependencies/{upstream}", mutation, 404)
    r.request("delete.cross", "DELETE", f"/cards/{current}/dependencies/{foreign}", mutation, 404)
    assert r.request("list.after", "GET", f"/cards/{current}/dependencies", listing, persistent=True) == []
    kept = r.request("list.peer", "GET", f"/cards/{extra}/dependencies", listing, persistent=True)
    assert kept[0]["id"] == upstream

def collaboration(r):
    board = r.seed_board("work", {"allow_agent_self_answering": True})
    card = r.seed_card(board, "discussion")
    parent = f"/cards/{card}"
    comments = "/api/v1/comments/card/{card_id}"
    replies = "/api/v1/comments/{comment_id}/respond"
    question_route = "/api/v1/qa/card/{card_id}"
    answers = "/api/v1/qa/{qa_id}/answer"
    comment = r.request("comment.choice", "POST", f"/comments/card/{card}", comments, 201,
                        {"content": "Select release plan", "comment_type": "choice",
                         "choices": [{"id": "A", "label": "First"}, {"id": "B", "label": "Second"}]})
    comment_id = r.remember(r.board + ":choice", comment["id"])
    assert [option["id"] for option in comment["choices"]] == ["A", "B"]
    response_path = f"/comments/{comment_id}/respond"
    r.request("reply.invalid", "POST", response_path, replies, 422, {"selected": ["Z"]})
    response = r.request("reply.first", "POST", response_path, replies, payload={"selected": ["A"]})
    assert response["responses"][0]["selected"] == ["A"]
    replaced = r.request("reply.replace", "POST", response_path, replies, payload={"selected": ["B"]})
    assert len(replaced["responses"]) == 1 and replaced["responses"][0]["selected"] == ["B"]
    r.request("reply.missing", "POST", f"/comments/{missing}/respond", replies, 404, {"selected": ["A"]})
    question = r.request("qa.ask", "POST", f"/qa/card/{card}", question_route, 201,
                         {"question": "Which environment should be used?"})
    question_id = r.remember(r.board + ":question", question["id"])
    assert question["answer"] is None
    answered = r.request("qa.answer", "POST", f"/qa/{question_id}/answer", answers,
                         payload={"answer": "Use the disposable environment."})
    assert answered["answer"] == "Use the disposable environment."
    r.request("qa.answer_missing", "POST", f"/qa/{missing}/answer", answers, 404, {"answer": "Missing"})
    r.request("comment.parent_missing", "POST", f"/comments/card/{missing}", comments, 404, {"content": "Missing"})
    r.request("qa.parent_missing", "POST", f"/qa/card/{missing}", question_route, 404, {"question": "Missing"})
    seen_route = card_route + "/seen"
    seen = r.request("seen.populated", "GET", parent + "/seen", seen_route, persistent=True)
    assert isinstance(seen, dict)
    r.request("seen.missing", "GET", f"/cards/{missing}/seen", seen_route, 404)
    current = r.request("readback", "GET", parent, card_route, persistent=True)
    assert current["comments"][0]["responses"][0]["selected"] == ["B"]
    assert answered["answer"] in {item["answer"] for item in current["qa_items"]}

def knowledge(r):
    board = r.seed_board("work")
    spec = r.seed_spec(board)["id"]
    title = "Release notes R5"
    content = "Use a disposable native fixture.\n"
    source = r.request("knowledge.source", "POST", f"/specs/{spec}/knowledge", status=201,
                       payload={"title": title, "description": "Deployment note", "content": content, "mime_type": "text/markdown"})
    kb = r.remember(r.board + ":source", source["id"])
    card = r.seed_card(board, "consumer", spec_id=spec)
    detached = r.seed_card(board, "sibling")
    listing = card_route + "/knowledge"
    detail = listing + "/{kb_id}"
    download = detail + "/download"
    assert r.request("knowledge.empty", "GET", f"/cards/{detached}/knowledge", listing)["knowledge"] == []
    assign = r.request("knowledge.assign", "PUT", f"/cards/{card}/knowledge-assignments",
                       payload={"mode": "reference", "knowledge_ids": [kb], "justification": "Read release constraints",
                                "idempotency_key": "release-notes-fixture", "expected_revision": r.card_revisions[card]})
    assert assign["assignments"][0]["source_knowledge_id"] == kb
    result = r.request("knowledge.list", "GET", f"/cards/{card}/knowledge", listing, persistent=True)
    record, = result["knowledge"]
    target = record["id"]
    if target != kb:
        r.remember(r.board + ":attached", target)
    assert result["card_id"] == card and record["title"] == title
    read = r.request("knowledge.detail", "GET", f"/cards/{card}/knowledge/{target}", detail, persistent=True)
    assert read["content"] == content
    attachment = r.request("knowledge.download", "GET", f"/cards/{card}/knowledge/{target}/download", download, persistent=True)
    assert attachment == "# Release notes R5\n\n> Deployment note\n\n" + content + "\n"
    r.request("knowledge.sibling", "GET", f"/cards/{detached}/knowledge/{target}", detail, 404)
    r.request("download.sibling", "GET", f"/cards/{detached}/knowledge/{target}/download", download, 404)
    r.request("knowledge.no_card", "GET", f"/cards/{missing}/knowledge", listing, 404)

def structure(r):
    board = r.seed_board("work")
    other = r.seed_board("foreign")
    spec = r.seed_spec(board)
    spec_id = spec["id"]
    card = r.seed_card(board, "structure-card", spec_id=spec_id)
    uri = f"/boards/{board}/specs/{spec_id}/project-structure"
    route = board_spec_route + "/project-structure"
    card_uri = f"/boards/{board}/cards/{card}/project-structure"
    card_view = "/api/v1/boards/{board_id}/cards/{card_id}/project-structure"
    before = r.request("structure.empty", "GET", uri, route)
    assert before["nodes"] == [] and before["state"] == "not_authored" and before["authored"] is False
    batch = {"expected_spec_version": before["spec_version"], "expected_structure_revision": before["structure_revision"],
             "idempotency_key": "fixture-structure", "operations": [
                 {"operation": "create", "entity_id": "psn_source", "payload": {
                     "name": "src", "kind": "folder", "classification": "as_is", "state": "existing"}},
                 {"operation": "create", "entity_id": "psn_entry", "payload": {
                     "name": "app.py", "kind": "file", "parent_id": "psn_source", "classification": "as_is",
                     "state": "existing", "task_references": [{"task_id": card, "role": "read"}]}}]}
    applied = r.request("structure.batch", "PATCH", uri, route, payload=batch)
    assert applied["structure_revision"] == before["structure_revision"] + 1
    assert applied["affected_node_ids"] == ["psn_source", "psn_entry"]
    repeat = r.request("structure.replay", "PATCH", uri, route, payload=batch)
    assert repeat == {**applied, "replayed": True}
    stale = {**batch, "idempotency_key": "fixture-stale"}
    r.request("structure.stale", "PATCH", uri, route, 409, stale)
    result = r.request("structure.spec", "GET", uri, route, persistent=True)
    assert [node["id"] for node in result["nodes"]] == ["psn_source", "psn_entry"]
    projection = r.request("structure.card", "GET", card_uri, card_view, persistent=True)
    assert [(row["node"]["id"], row["context_only"], row["direct"]) for row in projection["nodes"]] == [
        ("psn_source", True, False), ("psn_entry", False, True)]
    assert projection["reference_id"] == card and projection["nodes"][1]["reference_role"] == "read"
    r.request("structure.card_foreign", "GET", f"/boards/{other}/cards/{card}/project-structure", card_view, 404)
    validate = spec_route + "/validations"
    validation_uri = f"/specs/{spec_id}/validations"
    history = r.request("validation.history_empty", "GET", validation_uri, validate, persistent=True)
    assert not history["validations"]
    current = r.request("validation.current_pending", "GET", validation_uri + "/current", validate + "/current", persistent=True)
    assert current["lifecycle_state"] == "pending"
    r.request("validation.bad_filter", "GET", validation_uri + "?lifecycle_state=unsupported", validate, 422)
    r.request("validation.missing_current", "GET", f"/specs/{missing}/validations/current", validate + "/current", 404)

groups = {"dependencies": dependencies, "collaboration": collaboration, "knowledge": knowledge, "structure": structure}
selected = sys.argv[4:] or list(groups)
failures = []
for group in selected:
    replay = Session(group, 1 if phase == "exercise" else 2)
    capture = directory / f"{group}-{attempt}.json"
    try:
        if phase == "exercise":
            groups[group](replay)
        else:
            before = json.loads(capture.read_bytes())
            replay.ids.update(before["ids"])
            for name, (uri, route, status) in before["readbacks"].items():
                replay.request(name.removeprefix(group+".") + ".restart", "GET", uri, route, status)
                expected = before["cases"][name]
                actual = replay.cases[name + ".restart"]
                assert expected == actual, (name, str(expected)[:350], str(actual)[:350])
    except Exception as exc:
        failures.append(group)
        import traceback
        traceback.print_exc()
    finally:
        target = capture if phase == "exercise" else directory / f"{group}-{attempt}-restart.json"
        write_json(target, {"cases": replay.cases, "ids": replay.ids, "readbacks": replay.readbacks,
                            "outcome": "failed" if group in failures else "passed"})
        print(sys.argv[1], group, len(replay.cases), "cases", "failed" if group in failures else "passed", flush=True)
if failures:
    raise SystemExit(1)






