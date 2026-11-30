"""Replay the retained legacy diagram editing path alongside the Lite Mermaid delta."""
import json
import sys
import traceback
sys.argv.append("legacy")
import authoring as a
root=a.root
for key in ("state","ids","reads"):
    data=json.loads((root/f"{key}-completed.json").read_bytes())
    if key=="ids":
        a.r.ids=data
    else:
        setattr(a,key,data)
path="arch.payload.legacy_update"
owner=a.spec("legacy_spec",{})["id"]
original_scene={"elements":[],"appState":{"viewBackgroundColor":"#ffffff"}}
revised_scene={"elements":[],"appState":{"viewBackgroundColor":"#eeeeee"}}
first=a.call("fixture.arch.legacy_design",f"/specs/{owner}/architecture","/specs/{spec_id}/architecture",method="POST",
 status=201,data={"title":"Stored legacy canvas","global_description":"An editable legacy fixture.",
                  "diagrams":[{"id":"legacy-scene","title":"Retained canvas","format":"excalidraw_json",
                               "adapter_payload":original_scene}]})
identity=a.bind("legacy_design",first["id"])
diagram,=first["diagrams"]
if diagram["id"]!="legacy-scene":
    a.bind("generated_legacy_diagram",diagram["id"])
uri=f"/architecture/{identity}/diagrams/{diagram['id']}/payload"
route="/architecture/{design_id}/diagrams/{diagram_id}/payload"
initial=a.call("fixture.arch.legacy_original",uri,route)
assert initial["payload"]==original_scene
updated=a.call(path,uri,route,method="PUT",data={"format":"excalidraw_json","expected_version":first["version"],
                                              "payload":revised_scene,"change_summary":"Change the canvas background"})
assert updated["version"]==first["version"]+1
final=a.call("fixture.arch.legacy_latest",uri,route,remember=True)
assert final["payload"]==revised_scene
failure=a.call("arch.payload.legacy_stale",uri,route,method="PUT",status=409,
               data={"format":"excalidraw_json","expected_version":first["version"],"payload":original_scene})
diff=a.call("arch.diff.legacy",f"/architecture/{identity}/diff","/architecture/{design_id}/diff",
            query={"from_version":first["version"],"to_version":updated["version"]},remember=True)
assert diff["from_version"]==first["version"] and diff["to_version"]==updated["version"]
a.call("arch.diff.legacy_missing",f"/architecture/{identity}/diff","/architecture/{design_id}/diff",
       query={"from_version":first["version"],"to_version":400},status=404)
card=a.state["peer_task"]
rows=a.call("fixture.arch.readonly_card",f"/cards/{card}/architecture","/cards/{card_id}/architecture",remember=True)
assert rows==[]
sid=a.state["spec"]
read=a.call("fixture.structure.final",f"/specs/{sid}","/specs/{spec_id}",remember=True)
assert any(node["id"]=="psn_authoring" for node in read["project_structure"])
for name,data in (("raw",a.r.cases),("state",a.state),("ids",a.r.ids),("reads",a.reads)):
    a.write_json(root/f"{name}-legacy.json",data)
print(a.edition,len(a.r.cases),"legacy diagram and retained source observations",flush=True)
