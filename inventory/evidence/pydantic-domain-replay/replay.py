from hashlib import sha256
from importlib import metadata, util
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

root=Path.cwd()
work=Path(__file__).resolve().parent
sys.path.insert(0,str(root/"scripts"))
from verify_lite_analytics_transport import isolated_environment

record=json.loads((root/"inventory/r5-pydantic-domain-verification.json").read_bytes())
digest=record["wheel"]["wheel_sha256"]
wheel=root/"dist/historical"/digest/Path(record["wheel"]["path"]).name
assert sha256(wheel.read_bytes()).hexdigest() == digest
assert sys.prefix != sys.base_prefix
site=Path(sys.prefix)/"Lib/site-packages"
assert metadata.distribution("okto-pulse-lite").locate_file("").resolve() == site
for package in ("core","pulse_lite"):
    assert Path(util.find_spec(package).origin).is_relative_to(site)
with ZipFile(wheel) as archive:
    members=[n for n in archive.namelist() if not n.endswith("/") and not n.endswith(".dist-info/RECORD")]
    assert len(members) == record["wheel"]["installed_member_count"]
    for n in members:
        assert (site/n).read_bytes()==archive.read(n), n
settings=isolated_environment()
os.environ.clear()
os.environ.update(settings)
os.environ.update(DATA_DIR=str(work/"package-data"),KG_BASE_DIR=str(work/"package-data"/"kg"))
from pulse_lite.main import create_community_app
document=create_community_app().openapi()
assert sha256(json.dumps(document,sort_keys=True).encode()).hexdigest() == record["installed_openapi_canonical_sha256"]
(work/"installed-openapi.json").write_text(json.dumps(document,indent=2)+"\n",encoding="utf-8")
print(len(document["components"]["schemas"]), "installed OpenAPI schemas")
from pydantic import ValidationError
from pulse_lite.api.policy_governance import GuidelineRevisionPatchRequest, PreviewGuidelineImpactRequest
cases=(
    (GuidelineRevisionPatchRequest, {"title":"A retained title","content":"Guideline content","tags":["sample"]}, "metrics", []),
    (PreviewGuidelineImpactRequest, {"proposed_priority":10,"proposed_enforcement":"advisory","proposed_minimum_confidence":65,"idempotency_key":"test-current-policy"},
     "proposed_metric_threshold_overrides", {"existing":70}),
)
observations={}
for model,payload,key,attempt in cases:
    assert model.model_validate(payload).model_dump(mode="json",exclude_none=True)==payload
    try:
        model.model_validate({**payload,key:attempt})
    except ValidationError as exc:
        rejected=[{"path":list(row["loc"]),"type":row["type"]} for row in exc.errors(include_url=False,include_input=False)]
        assert rejected == [{"path":[key],"type":"extra_forbidden"}],rejected
    else:
        raise AssertionError(f"{model.__name__} accepted a removed metrics field")
    observations[model.__name__]={"retained_payload_accepted":True,"removed_field_errors":rejected}
(work/"installed-guideline-inputs.json").write_text(json.dumps(observations,indent=2)+"\n",encoding="utf-8")
assert observations==record["installed_guideline_inputs"]
print("Both installed Guideline inputs retained validation and refused removed metric fields")
