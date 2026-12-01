"""Open native temporal and ranked-read fixtures in a stopped disposable Board."""
from importlib import import_module
import json
from pathlib import Path
import sys

import okto_grafx

sys.path.insert(0, "D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

edition = sys.argv[1]
root = Path(__file__).resolve().parent / edition
home = (root / "home").resolve(strict=True)
fixture = json.loads((root/"state-before.json").read_bytes())
board = fixture["board"]
namespace = "okto_pulse.community" if edition=="baseline" else "pulse_lite"

def adapter(module):
    lib = import_module(f"{namespace}.adapters.{module}")
    assert Path(lib.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    return lib

binding_path = home/"boards"/board/"graph_backend_binding.json"
binding = json.loads(binding_path.read_bytes())
route = (home/binding["physical_path"]).resolve(strict=True)
board_root = (home/"boards"/board).resolve(strict=True)
assert route.is_relative_to(board_root) and route != board_root
assert binding["scope_id"] == board and binding["backend"] == "grafx"
store_module = adapter("grafx_graph_store")
observations = adapter("grafx_observations")
ranked = adapter("grafx_ranked_search")
database = okto_grafx.connect(route,page_size=binding["page_size"])
try:
    tables,_ = observations.scope(("Decision",),("supersedes",))
    database.ensure_identity_indexes()
    database.enable_commit_history()
    database.enable_system_history(tables)
    store = store_module.CommunityGrafxGraphStore(lambda identity: database, lambda identity, step: None)
    observe = observations.CommunityGrafxHistory(lambda identity: database)
    def create(identity, title):
        store.create_node(board,"Decision",identity,{
            "title":title,"content":"Cedar native search fixture","context":"Planning",
            "justification":"Controlled reader verification","source_artifact_ref":"fixture:"+identity,
            "graph_layer":"canonical","maturity_status":"active","source_session_id":"r5-replay",
            "created_at":"2026-10-10T00:00:00Z","created_by_agent":"fixture",
            "source_confidence":0.9,"relevance_score":0.8,"query_hits":0,"priority_boost":0.0,
            "revocation_reason":"","human_curated":False,"generation":0,"attestation_count":1,
            "kind_of":"semantic",
        })
    create("cedar-witness","Cedar initial")
    create("cedar-peer","Cedar comparison")
    store.create_edge(board,"supersedes","cedar-witness","cedar-peer",{
        "confidence":0.91,"created_by_session_id":"r5-replay","created_at":"2026-10-10T00:00:00Z",
        "layer":"deterministic","rule_id":"r5-replay","created_by":"fixture","fallback_reason":"",
    },from_type="Decision",to_type="Decision")
    before = observe.commits(board,limit=1000)["entries"][-1]["commit"]
    store.update_node(board,"Decision","cedar-witness",{"title":"Cedar revised"})
    after = observe.commits(board,limit=1000)["entries"][-1]["commit"]
    assert before != after
    database.create_text_index(ranked.text_index_name("Decision"),"Decision",("title","content"),
        options=okto_grafx.TextIndexOptions(field_weights=(2.0,1.0),statistics_mode="durable"))
finally:
    database.close()

write_json(root/"native-fixture.json", {"before":before,"after":after,"board":board,
    "physical_binding_preserved":json.loads(binding_path.read_bytes())==binding})
r = Replay(root)
base, path = f"/kg/boards/{board}/exploration", "/api/v1/kg/boards/{board_id}/exploration"
def rest(label,suffix,body=None,*,query="",status=200):
    return r.call(label,"POST" if body is not None else "GET",base+suffix+query,status,body,path+suffix)
try:
    with serve(edition,root,home,3,[]) as origin:
        r.origin = origin
        commit = rest("native.commits","/history/commits",query="?after="+before+"&limit=1")
        assert [item["commit"] for item in commit["entries"]]==[after]
        assert commit["entries"][0]["metadata"]["attributes"]["board_id"]==board
        spec={"node_types":["Decision"],"relationship_types":["supersedes"]}
        for name, token, title in (("initial",before,"Cedar initial"),("revised",after,"Cedar revised")):
            snapshot=rest("native.as_of."+name,"/history/as-of",{**spec,"at":token})
            assert snapshot["complete"] and snapshot["omitted_properties"]==["embedding"]
            assert {node["id"]:node["properties"]["title"] for node in snapshot["nodes"]}=={
                "cedar-witness":title,"cedar-peer":"Cedar comparison",
            }
            edge,=snapshot["edges"]
            assert (edge["type"],edge["source"]["id"],edge["target"]["id"])==("supersedes","cedar-witness","cedar-peer")
        delta=rest("native.diff","/history/diff",{**spec,"before":before,"at":after})
        assert delta["complete"] and delta["omitted_properties"]==["embedding"]
        row,=delta["changes"]
        assert row["before_entity"]["id"]==row["after_entity"]["id"]=="cedar-witness"
        field,=(item for item in row["properties"] if item["name"]=="title")
        assert (field["before"],field["after"])==("Cedar initial","Cedar revised")
        readiness=rest("native.readiness","/search/readiness/Decision")
        assert readiness["supported"] and readiness["ready"] and "text" in readiness["modes"]
        hits=rest("native.search.cedar","/search",{"node_type":"Decision","query":"Cedar","limit":2})
        assert hits["complete"] and {hit["node_id"] for hit in hits["hits"]}=={"cedar-witness","cedar-peer"}
        only=rest("native.search.revised","/search",{"node_type":"Decision","query":"revised","limit":1})
        assert [(hit["node_id"],hit["title"]) for hit in only["hits"]]==[("cedar-witness","Cedar revised")]
        miss=rest("native.search.none","/search",{"node_type":"Decision","query":"absentterm","limit":2})
        assert miss["complete"] and not miss["hits"]
finally:
    write_json(root/"raw-native.json",r.cases)
print(edition,len(r.cases),"native fixture HTTP cases completed")
