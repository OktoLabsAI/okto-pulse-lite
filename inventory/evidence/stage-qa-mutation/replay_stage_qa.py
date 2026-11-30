"""Replay stage questions, Knowledge deletion and native title history."""

from argparse import ArgumentParser
import os
from pathlib import Path
import sys
from urllib.request import Request

sys.path.insert(0, os.environ["R5_REPLAY_SCRIPTS"])
from replay_lite_stage_rest import (
    ROLES, STAGES, ROOT, RestCapture, create_spec, installed_server, read,
    seed_draft_refinements, store_integrity, verify_packages, write,
)
from replay_lite_stage_creation import OPENER


class MutationCapture(RestCapture):
    def __call__(self, label, method, path, payload=None, *, expect=200):
        if expect != 204:
            return super().__call__(label, method, path, payload, expect=expect)
        assert label not in self.calls and payload is None
        with OPENER.open(Request(self.origin + "/api/v1" + path, method=method), timeout=100) as response:
            assert response.code == 204 and response.read() == b"", label
        self.calls[label] = {"method": method, "route": path, "status": 204, "body": None}
        write(self.path, self.calls)
        return None


def replay(edition, output, report):
    api = MutationCapture(output)
    cases = report["common_cases"]
    ids = {}
    readbacks = {}

    def call(label, path, payload=None):
        expected = cases[label]
        method, route = expected["operation"].split(":", 1)
        body = api(label, method, path, payload, expect=expected["status"])
        api.calls[label].update(request_path=path, route=route)
        if label.endswith(".restart"):
            assert api.calls[label] == api.calls[label.removesuffix(".restart")], label
        elif label + ".restart" in cases:
            readbacks[label] = path
        return body

    with installed_server(edition, output, 1) as origin:
        api.origin = origin
        board = api("fixture.board", "POST", "/boards", {
            "name": "Stage Q&A fixture", "settings": {"allow_agent_self_answering": True},
        }, expect=201)["id"]
        ids[board] = "board_id"
        ideations = {role: api(f"fixture.ideation.{role}", "POST", f"/boards/{board}/ideations",
                               {"title": f"Ideation {role}"}, expect=201) for role in ROLES}
        parents = {
            "ideations": {role: row["id"] for role, row in ideations.items()},
            "refinements": seed_draft_refinements(output, board, ideations),
            "specs": {role: create_spec(api, f"fixture.spec.{role}", board)["id"] for role in ROLES},
        }
        missing = "00000000-0000-4000-8000-000000000089"
        ids[missing] = "missing_parent"
        for stage, entity in STAGES.items():
            main, peer = (f"/{stage}/{parents[stage][role]}" for role in ROLES)
            ids.update({identifier: f"{entity}_{role}" for role, identifier in parents[stage].items()})
            if stage != "specs":
                title = f"Revised {entity} title"
                edited = call(f"{stage}.title.patch", main, {"title": title})
                assert edited["title"] == title
                history = call(f"{stage}.title.history", main + "/history")
                assert any(change["field"] == "title" and change["new"] == title
                           for event in history for change in event.get("changes") or []), history
                for index, event in enumerate(history):
                    ids[event["id"]] = f"{entity}_history_{index}"
                call(f"{stage}.title.history_missing", f"/{stage}/{missing}/history")
            choice = api(f"fixture.{stage}.choice", "POST", main + "/qa", {
                "question": "Which option should be selected?", "question_type": "choice",
                "choices": [{"id": "a", "label": "First"}, {"id": "b", "label": "Second"}],
            }, expect=201)["id"]
            free = api(f"fixture.{stage}.text", "POST", main + "/qa",
                       {"question": "What should be done?"}, expect=201)["id"]
            peer_question = api(f"fixture.{stage}.peer_question", "POST", peer + "/qa",
                                {"question": "Which sibling should survive?"}, expect=201)["id"]
            ids.update({choice: f"{entity}_choice", free: f"{entity}_text", peer_question: f"{entity}_peer_question"})
            call(f"{stage}.answer.wrong_parent", f"{peer}/qa/{choice}/answer", {"selected": ["a"]})
            call(f"{stage}.answer.invalid_option", f"{main}/qa/{choice}/answer", {"selected": ["missing"]})
            unanswered = call(f"{stage}.question.after_invalid", main + "/qa")
            assert all(row["answer"] is None and row["selected"] is None for row in unanswered)
            assert call(f"{stage}.answer.choice", f"{main}/qa/{choice}/answer", {"selected": ["a"]})["selected"] == ["a"]
            answer = "This text answer is recorded."
            assert call(f"{stage}.answer.text", f"{main}/qa/{free}/answer", {"answer": answer})["answer"] == answer
            call(f"{stage}.question.delete_wrong_parent", f"{peer}/qa/{choice}")
            call(f"{stage}.question.delete", f"{main}/qa/{choice}")
            call(f"{stage}.question.delete_again", f"{main}/qa/{choice}")
            api(f"fixture.{stage}.delete_text", "DELETE", f"{main}/qa/{free}", expect=204)
            assert call(f"{stage}.question.empty", main + "/qa") == []
            assert [row["id"] for row in call(f"{stage}.question.peer_survives", peer + "/qa")] == [peer_question]
            knowledge = {}
            for role, path in zip(ROLES, (main, peer), strict=True):
                knowledge[role] = api(f"fixture.{stage}.{role}_knowledge", "POST", path + "/knowledge", {
                    "title": f"{entity} {role} Knowledge", "content": f"Synthetic note for {entity} {role}.",
                    "mime_type": "text/plain",
                }, expect=201)["id"]
                ids[knowledge[role]] = f"{entity}_{role}_knowledge"
            main_kb, peer_kb = knowledge["main"], knowledge["peer"]
            call(f"{stage}.knowledge.delete_wrong_parent", f"{peer}/knowledge/{main_kb}")
            call(f"{stage}.knowledge.delete", f"{main}/knowledge/{main_kb}")
            call(f"{stage}.knowledge.delete_again", f"{main}/knowledge/{main_kb}")
            assert call(f"{stage}.knowledge.empty", main + "/knowledge") == []
            call(f"{stage}.knowledge.absent", f"{main}/knowledge/{main_kb}")
            assert call(f"{stage}.knowledge.peer_detail", f"{peer}/knowledge/{peer_kb}")["id"] == peer_kb

    with installed_server(edition, output, 2) as origin:
        api.origin = origin
        for label, path in readbacks.items():
            call(label + ".restart", path)
        flag = api("disable_self_answering", "PATCH", f"/boards/{board}",
                   {"settings": {"allow_agent_self_answering": False}})
        assert flag["settings"]["allow_agent_self_answering"] is False
        for stage, entity in STAGES.items():
            path = f"/{stage}/{parents[stage]['main']}/qa"
            question = api(f"{stage}.policy_question", "POST", path,
                           {"question": "Can the original author answer this?"}, expect=201)
            ids[question["id"]] = f"{entity}_policy_question"
            action = api(f"{stage}.policy_answer", "POST", f"{path}/{question['id']}/answer",
                         {"answer": "Same author and responder."}, expect=403 if edition == "tagged" else 200)
            stored, = api(f"{stage}.policy_read", "GET", path)
            if edition == "tagged":
                assert action["detail"]["reason"] == "self_answering_not_allowed" and stored["answer"] is None
            else:
                assert stored["answer"] == "Same author and responder." and stored["answered_by"] == question["asked_by"]
    for name, row in api.calls.items():
        if name not in cases:
            row["request_path"] = row["route"]
            row["route"] = None
    assert {name for name, row in api.calls.items() if row["route"]} == cases.keys()
    write(output / "http.json", api.calls)
    write(output / "ids.json", ids)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("tagged", "lite"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("Run this replay in a disposable directory outside the checkout")
    output.mkdir(parents=True)
    report = read("r5-stage-qa-mutation-history-replay.json")
    installed = verify_packages(args.edition, {**report, "wheel_sha256": report["lite_wheel"]["sha256"]})
    replay(args.edition, output, report)
    write(output / "observed.json", {"edition": args.edition, "installed": installed,
                                     "original_stores_used": False, "sqlite_integrity": store_integrity(output)})
    print(f"{args.edition}: 71 common mutation and history observations plus three R02 cases", flush=True)


if __name__ == "__main__":
    main()
