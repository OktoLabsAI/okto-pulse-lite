"""Resume native authoring in the same installed board without changing the original fixtures."""
import json
import sys
import traceback
sys.argv.append("completed")
import authoring as a
root=a.root
for key in ("state","reads","ids"):
    data=json.loads((root/f"{key}-before.json").read_bytes())
    if key=="ids":
        a.r.ids=data
    else:
        setattr(a,key,data)

def agree_on_authored_scope():
    sid=a.state["spec"]
    current=a.call("fixture.spec.for_approval",f"/specs/{sid}","/specs/{spec_id}")
    # Publish explicit empty collections so they are not interpreted as unknown.
    if current["status"]=="draft":
        data={field:[] for field in ("technical_requirements","business_rules","api_contracts",
              "integration_requirements","observability_requirements") if current.get(field) is None}
        if data:
            a.call("fixture.spec.explicit_collections",f"/specs/{sid}","/specs/{spec_id}",method="PATCH",data=data)
    for stage in ("review","approved"):
        updated=a.call("fixture.spec.move_"+stage,f"/specs/{sid}/move","/specs/{spec_id}/move",
                       method="POST",data={"status":stage})
        assert updated["status"]==stage

errors={}
for work in (a.architecture,agree_on_authored_scope,a.bugs,a.requirements,a.analytics):
    try:
        work()
    except Exception:
        errors[work.__name__]=traceback.format_exc()
        print(errors[work.__name__],flush=True)
    for name,value in (("raw",a.r.cases),("state",a.state),("ids",a.r.ids),("reads",a.reads),("errors",errors)):
        a.write_json(root/f"{name}-completed.json",value)
print(a.edition,len(a.r.cases),"REST observations",len(errors),"group errors",flush=True)
