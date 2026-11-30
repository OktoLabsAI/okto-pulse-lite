"""Create one durable canonical node in a separate disposable replay fixture."""

from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from shutil import copytree
import sys

from okto_grafx import connect

lab = Path(__file__).resolve().parent
edition = sys.argv[1]
assert edition in {"baseline", "lite"}
source = lab / "fixtures" / edition
target = lab / "fixtures-board-root" / edition
original = json.loads((source / "fixture.json").read_bytes())
board = original["board"]
home = target / "home"
copytree(source / "home", home)
graph = home / "boards" / board / "grafx" / "generation-1"
assert graph.resolve().is_relative_to(home.resolve()) and (graph / "grafx.meta").is_file()
database, = home.rglob("pulse.db")
before = sha256(database.read_bytes()).hexdigest()
core = "okto_pulse.core" if edition == "baseline" else "core"
ref = f"board:{board}"
identity = import_module(f"{core}.kg.node_identity").mint_node_id(board, "Entity", ref)
title = f"Board {board}"
if edition == "baseline":
    old = json.loads((lab / "baseline-populated/http.json").read_bytes())
    observed, = [node["id"] for node in old["copied_after_peer.graph"]["body"]["nodes"]
                 if node.get("source_artifact_ref") == ref]
    assert observed == identity
graphdb = connect(graph)
try:
    with graphdb.begin("write") as tx:
        assert not tx.execute("MATCH (n:Entity) RETURN n.id").rows
        tx.execute(
            "CREATE (n:Entity {id:$id, title:$title, source_artifact_ref:$ref, "
            "graph_layer:'canonical', maturity_status:'canonical_eligible', source_confidence:1.0, "
            "relevance_score:0.8, source_session_id:'lineage-runtime-replay', kind_of:'semantic'})",
            {"id": identity, "title": title, "ref": ref},
        )
    graphdb.checkpoint()
    with graphdb.begin("read") as tx:
        rows = list(tx.execute("MATCH (n:Entity) RETURN n.id, n.title").rows)
        assert [list(row) for row in rows] == [[identity, title]], rows
finally:
    graphdb.close()
assert sha256(database.read_bytes()).hexdigest() == before
(target / "fixture.json").write_text(json.dumps({
    **original, "node_id": identity, "node_title": title, "sqlite_input_unchanged": True,
}, indent=2) + "\n", encoding="utf-8")
print(edition, "durable graph node persisted", flush=True)
