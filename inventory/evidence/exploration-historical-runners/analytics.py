"""Verify live graph diagnostics and capture the shared history-unavailable response."""
import atexit
import json
import sys

sys.argv.append("after")
import explore as e
root = e.root
e.state = json.loads((root/"state-before.json").read_bytes())
e.replay.ids = json.loads((root/"ids-before.json").read_bytes())
atexit.register(lambda: e.write_json(root/"raw-analytics-last-attempt.json",e.replay.cases))
board = e.state["board"]
path, route = f"/kg/boards/{board}/exploration", "/kg/boards/{board_id}/exploration"
scope = {"node_types":["Entity"],"relationship_types":["precedes"]}
def call(name, suffix, body=None, *, status=200):
    return e.call(name,path+suffix,route+suffix,method="POST" if body is not None else "GET",payload=body,status=status)

history = call("history.commits.projected", "/history/commits")
assert len(history["entries"]) >= 3
at, since = history["entries"][-1]["commit"], history["tracked_after"]
call("history.as_of.untracked","/history/as-of",{**scope,"at":at},status=500)
call("history.diff.untracked","/history/diff",{**scope,"at":at,"before":since},status=500)
options = {**scope,"graph_layer":"all"}
components = call("analytics.components","/analytics",{**options,"algorithm":"components"})
assert components["complete"] and (components["nodes"],components["edges"])==(4,3)
group, isolate = components["components"]
assert [node["title"] for node in isolate] == ["Board " + board]
names={vertex["title"]:vertex["id"] for vertex in group}
assert set(names)=={"Cedar source","Cedar intermediate","Cedar destination"}
cycles = call("analytics.cycles","/analytics",{**options,"algorithm":"cycles"})
assert cycles["acyclic"] and not cycles["cyclic_components"] and not cycles["blocked"]
assert [node["id"] for node in cycles["order"] if node["id"] in names.values()]==[names[f"Cedar {part}"] for part in ("source","intermediate","destination")]
impact = call("analytics.impact","/analytics",{**options,"algorithm":"dependency_impact","source_type":"Entity","source_id":names["Cedar source"]})
assert {node["id"] for node in impact["reachable"]}-{names["Cedar source"]}=={names["Cedar intermediate"],names["Cedar destination"]}
peer = e.state["peer"]
peer_result = e.call("analytics.peer",f"/kg/boards/{peer}/exploration/analytics",route+"/analytics",method="POST",payload={**options,"algorithm":"components"})
assert all(vertex["title"] in {"Cedar peer-only","Board " + peer} for group in peer_result["components"] for vertex in group)
e.write_json(root/"raw-analytics.json",e.replay.cases)
print(root.name, "projection analytics and untracked history status matched contract")
