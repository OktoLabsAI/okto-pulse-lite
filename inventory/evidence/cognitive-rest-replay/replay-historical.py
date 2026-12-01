"""Exercise the cognitive administration routes on two unmodified installed services."""
from datetime import datetime, timezone
from hashlib import sha256
import importlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

root = Path(__file__).resolve().parent
edition, phase = sys.argv[1:3]
stage = root / edition
home = (stage / "home").resolve(strict=True)
assert home.is_relative_to(root.resolve()) and edition in {"baseline", "lite"}
origin = json.loads((stage / f"ready-{2 if phase in ('restart', 'inventory') else 1}.json").read_bytes())["origin"]
assert re.fullmatch(r"http://127\.0\.0\.1:\d+", origin)
opener = build_opener(ProxyHandler({}))
cases = {}
ids = {}
generation = "00000000-0000-4000-a000-000000000101"
missing = "00000000-0000-4000-a000-000000000095"
badge_route = "/kg/cognitive-pending/badges"
list_route = "/kg/cognitive-pending/candidate-decisions"
command_route = list_route + "/{candidate_id}/command"
metrics_route = "/kg/{board_id}/cognitive-readiness/metrics"
inventory_route = "/kg/cognitive-effectiveness/inventory"

def save(name, value):
    (stage / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

def call(name, method, template, *, status=200, path=None, query=None, data=None):
    uri = origin + "/api/v1" + template.format(**(path or {}))
    if query:
        uri += "?" + urlencode(query, doseq=True)
    request = Request(uri, None if data is None else json.dumps(data).encode(),
                      {"Content-Type": "application/json"}, method=method)
    try:
        response = opener.open(request, timeout=45)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read()
        cases[name] = {"method": method, "route": "/api/v1" + template, "status": response.status,
                       "body": json.loads(raw) if raw else None}
    print(name, cases[name]["status"], flush=True)
    assert status is None or cases[name]["status"] == status, (name, status, cases[name])
    return cases[name]["body"]

def stores():
    host, core = ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")
    adapters = importlib.import_module(host + ".adapters.rebuild_audit_storage")
    knowledge = importlib.import_module(core + ".kg.rebuild_audit")
    decisions = importlib.import_module(core + ".kg.candidate_decision_store")
    for module in (adapters, knowledge, decisions):
        assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve() / "Lib/site-packages")
    artifacts = adapters.CommunityFileSystemRebuildAuditArtifactStore(home)
    return knowledge.CognitiveConsolidationItemStore(artifact_store=artifacts), decisions.CandidateDecisionStore(
        artifact_store=artifacts
    )

def initialize():
    boards = call("fixture.boards", "GET", "/boards")
    peer = boards[0]["id"]
    board = call("fixture.board", "POST", "/boards", status=201, data={"name": "Cognitive operations fixture"})["id"]
    call("fixture.activate", "POST", "/boards/{board_id}/runtime/activate", path={"board_id": board})
    spec_route = "/boards/{board_id}/specs"
    spec = call("fixture.spec.create", "POST", spec_route, path={"board_id": board}, status=201,
                data={"title": "Plan Notes", "delivery_context": "greenfield",
                      "decisions": [{"id": "dec_existing", "title": "Keep notes", "rationale": "Durable notes."}]})["id"]
    peer_spec = call("fixture.peer_spec.create", "POST", spec_route, path={"board_id": peer}, status=201,
                     data={"title": "Peer notes", "delivery_context": "greenfield"})["id"]
    done = call("fixture.done_spec.create", "POST", spec_route, path={"board_id": board}, status=201,
                data={"title": "Completed note inventory source", "delivery_context": "greenfield"})["id"]
    card = call("fixture.card.create", "POST", "/boards/{board_id}/cards", path={"board_id": board}, status=201,
                data={"title": "Follow up on notes", "spec_id": spec})
    card = card.get("card", card)["id"]
    ids.update(board=board, peer=peer, spec=spec, peer_spec=peer_spec, done=done, card=card)
    save("ids.json", ids)

def seed():
    items, candidates = stores()
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home)
    with sqlite3.connect(db, timeout=30) as conn:
        written = conn.execute("UPDATE specs SET status = 'done' WHERE id = ? AND board_id = ?",
                               (ids["done"], ids["board"]))
        assert written.rowcount == 1
    pending = [
        {"artifact_type": "spec", "source_ref": f"spec:{ids['done']}", "content_hash": "b" * 64},
        {"artifact_type": "spec", "source_ref": f"spec:{ids['spec']}", "content_hash": "c" * 64},
        {"artifact_type": "card", "source_ref": f"card:{ids['card']}", "content_hash": "d" * 64},
    ]
    created = items.materialize_from_marker(
        board_id=ids["board"], kg_generation_id=generation, event_ref="evt-r5-cognition-replay",
        source_set=tuple(pending), recorded_at=datetime(2026, 10, 1, tzinfo=timezone.utc).isoformat(),
    )
    assert created.item_count == 2
    for key in ("dismiss", "no_action", "link", "promote", "untouched"):
        created = candidates.record(board_id=ids["board"], source_ref=f"spec:{ids['done' if key != 'untouched' else 'spec']}",
                                    source_generation_id=generation, consolidation_session_id="fixture-consolidation",
                                    title=f"Compare decision {key}", rationale="Keep durable notes with the original workflow.",
                                    created_by_agent_id="fixture-attestor", candidate_id=f"candidate-{key}")
        assert created.candidate_id == f"candidate-{key}"
        assert created.status == "proposed"
    store_state("seed_state.json")

def store_state(name):
    def digest_tree(folder):
        return {
            file.relative_to(home).as_posix(): sha256(file.read_bytes()).hexdigest()
            for file in sorted(folder.glob("*.json"))
        }
    state = {
        "pending": digest_tree(home / "rebuild/audit/cognitive_pending" / ids["board"]),
        "candidates": digest_tree(home / "candidate_decisions" / ids["board"]),
    }
    assert state["pending"] and len(state["candidates"]) == 5
    save(name, state)
    return state

def no_writes(before, after):
    left, right = (json.loads((stage / name).read_bytes()) for name in (before, after))
    assert left == right, (before, after)

def observations(board, peer):
    path = {"board_id": board}
    own = {"board_id": board}
    refs = [f"spec:{ids['done']}", f"task:{ids['card']}", f"spec:{missing}"]
    call("badges.latest", "GET", badge_route, query={**own, "source_refs": refs})
    call("badges.explicit", "GET", badge_route, query={**own, "source_refs": refs, "kg_generation_id": generation})
    call("badges.invalid_batch", "GET", badge_route, query=own, status=400)
    call("badges.missing_board", "GET", badge_route, query={"board_id": missing, "source_refs": refs}, status=404)
    call("metrics.latest", "GET", metrics_route, path=path)
    call("metrics.explicit", "GET", metrics_route, path=path, query={"kg_generation_id": generation})
    call("metrics.missing_generation", "GET", metrics_route, path=path, query={"kg_generation_id": "absent"}, status=200)
    call("metrics.missing_board", "GET", metrics_route, path={"board_id": missing}, status=404)
    call("inventory.baseline", "GET", inventory_route, query=own, status=None)
    call("inventory.filter", "GET", inventory_route,
         query={**own, "artifact_id": f"spec:{ids['done']}", "include_candidate_logs": "true"}, status=None)
    call("inventory.working", "GET", inventory_route, query={**own, "graph_layer": "working"}, status=None)
    call("inventory.invalid_filter", "GET", inventory_route, query={**own, "artifact_id": "invalid"}, status=400)
    call("inventory.invalid_layer", "GET", inventory_route, query={**own, "graph_layer": "invalid"}, status=400)
    call("inventory.missing_board", "GET", inventory_route, query={"board_id": missing}, status=404)
    call("candidates.all", "GET", list_route, query=own)
    call("candidates.first", "GET", list_route, query={**own, "limit": 2})
    call("candidates.second", "GET", list_route, query={**own, "limit": 2, "offset": 2})
    call("candidates.source", "GET", list_route, query={**own, "source_ref": f"spec:{ids['spec']}"})
    call("candidates.invalid_status", "GET", list_route, query={**own, "status": "invalid"}, status=400)
    call("candidates.other_board", "GET", list_route, query={"board_id": peer})

def command(case, key, action, status=200, **extra):
    return call("command." + case, "POST", command_route, status=status, path={"candidate_id": f"candidate-{key}"},
                data={"board_id": ids["board"], "action": action, **extra})

def exercise():
    board, peer = ids["board"], ids["peer"]
    observations(board, peer)
    store_state("read_state.json")
    no_writes("seed_state.json", "read_state.json")
    command("missing_candidate", "absent", "dismiss", 404, reason_code="out_of_scope")
    command("missing_reason", "dismiss", "dismiss", 400)
    command("different_spec_board", "promote", "promote_to_spec_decision", 400, spec_id=ids["peer_spec"])
    command("unknown_decision", "link", "link_existing_decision", 404, spec_id=ids["spec"], formal_decision_id="absent")
    command("dismiss", "dismiss", "dismiss", reason_code="out_of_scope")
    command("repeat", "dismiss", "dismiss", 409, reason_code="out_of_scope")
    command("no_action", "no_action", "no_action_required", reason_code="already_documented")
    command("link", "link", "link_existing_decision", spec_id=ids["spec"], formal_decision_id="dec_existing")
    result = command("promote", "promote", "promote_to_spec_decision", spec_id=ids["spec"],
                     title="Use durable notes", rationale="This selection preserves the fixture behavior.")
    ids["decision"] = result["formal_decision_ref"]
    save("ids.json", ids)
    final_reads(board, peer)
    before = json.loads((stage / "seed_state.json").read_bytes())
    end = store_state("final_state.json")
    assert before["pending"] != end["pending"]
    changed = {Path(name).stem for name, digest in end["candidates"].items() if digest != before["candidates"][name]}
    assert changed == {"candidate-dismiss", "candidate-no_action", "candidate-link", "candidate-promote"}

def final_reads(board, peer):
    own = {"board_id": board}
    call("final.candidates", "GET", list_route, query=own)
    call("final.proposed", "GET", list_route, query={**own, "status": "proposed"})
    call("final.peer", "GET", list_route, query={"board_id": peer})
    call("final.spec", "GET", "/specs/{spec_id}", path={"spec_id": ids["spec"]})
    call("final.peer_spec", "GET", "/specs/{spec_id}", path={"spec_id": ids["peer_spec"]})
    call("final.badges", "GET", badge_route, query={**own, "source_refs": [f"spec:{ids['done']}"]})
    call("final.metrics", "GET", metrics_route, path={"board_id": board}, query={"kg_generation_id": generation})

def healthy_inventory():
    from time import sleep
    import asyncio
    existing = stage / "inventory.json"
    if existing.exists():
        prior = json.loads(existing.read_bytes())
        board = prior["ids"]["inventory_board"]
        cases.update({name: row for name,row in prior["cases"].items() if name.startswith("fixture.inventory_")})
    else:
        board = call("fixture.inventory_board", "POST", "/boards", status=201,
                     data={"name": "Cognitive effectiveness isolated fixture"})["id"]
        call("fixture.inventory_activate", "POST", "/boards/{board_id}/runtime/activate", path={"board_id": board})
    ids["inventory_board"] = board
    ids["inventory_spec"] = "00000000-0000-4000-a000-000000000103"
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home)
    async def store_done_source():
        host, core = ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")
        database = importlib.import_module(host + ".adapters.sqlalchemy_database")
        models = importlib.import_module(host + ".adapters.sqlalchemy_models")
        enums = importlib.import_module(core + ".domain.enums")
        url = "sqlite+aiosqlite:///" + db.as_posix()
        engine = database.build_community_engine(url)
        database.install_community_sqlite_pragmas(engine)
        try:
            factory = database.build_community_session_factory(engine)
            async with factory() as session, session.begin():
                if await session.get(models.Spec, ids["inventory_spec"]) is None:
                    source = await session.get(models.Spec, ids["done"])
                    session.add(models.Spec(id=ids["inventory_spec"], board_id=board,
                                            title="Persisted note without a discovery digest",
                                            status=enums.SpecStatus.DONE, created_by=source.created_by,
                                            delivery_context=None, architecture_adoption={**source.architecture_adoption, "board_id": board, "spec_id": ids["inventory_spec"]}))
        finally:
            await engine.dispose()

    asyncio.run(store_done_source())
    query = {"board_id": board}
    for attempt in range(9):
        response = call(f"inventory.ready.{attempt}", "GET", inventory_route, query=query, status=None)
        if "artifacts" in response:
            break
        sleep(1)
    call("inventory.health", "GET", "/kg/health", query=query)
    if "artifacts" not in response:
        return
    reference = "spec:" + ids["inventory_spec"]
    call("inventory.available", "GET", inventory_route, query=query)
    call("inventory.filtered", "GET", inventory_route, query={**query, "artifact_id": reference,
                                                          "include_candidate_logs": "true"})
    call("inventory.other_layer", "GET", inventory_route, query={**query, "graph_layer": "working"})
    call("inventory.missing_artifact", "GET", inventory_route,
         query={**query, "artifact_id": "spec:" + missing})


try:
    if phase == "prepare":
        initialize()
        seed()
    else:
        ids.update(json.loads((stage / "ids.json").read_bytes()))
        if phase == "seed":
            seed()
        elif phase == "inventory":
            healthy_inventory()
        elif phase == "health":
            call("fixture.health", "GET", "/kg/health", query={"board_id": ids["board"]})
        elif phase == "restart":
            final_reads(ids["board"], ids["peer"])
            store_state("restart_state.json")
            no_writes("final_state.json", "restart_state.json")
        else:
            exercise()
finally:
    save(phase + ".json", {"cases": cases, "ids": ids})

