from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import sys
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

lab = Path(__file__).resolve().parent
root = Path.cwd()
sys.path.insert(0, str(root / "scripts"))
from verify_lite_wheel import verify_installed_wheel

baseline = Path("D:/tmp/r5qa-5ff971bc/kg-health-reliability-4c38d10d/wheel/okto_pulse_lite-0.4.3-py3-none-any.whl")
candidate = lab / "final-wheel/okto_pulse_lite-0.4.3-py3-none-any.whl"
prefix = "pulse_lite/frontend_dist/"
sha = lambda data: sha256(data).hexdigest()
origin = json.loads((lab / "final/ready.json").read_bytes())["url"]

def load(path):
    with build_opener(ProxyHandler({})).open(origin + path, timeout=35) as response:
        assert response.status == 200
        return response.read()

def non_frontend(archive):
    return {name: sha(archive.read(name)) for name in archive.namelist()
            if not name.startswith(prefix) and not name.endswith(("/", ".dist-info/RECORD"))}

with ZipFile(baseline) as before, ZipFile(candidate) as after:
    old = non_frontend(before)
    assert old == non_frontend(after)
    manifest = json.loads(after.read(prefix + "pulse-frontend-contract.json"))
    entries = {entry["path"]: entry for entry in manifest["files"]}
    assert len(entries) == len(manifest["files"]) == 79
    archive = {name: after.read(prefix + name) for name in entries}

def measure(name):
    packaged = archive[name]
    assert sha(packaged) == entries[name]["sha256"] and len(packaged) == entries[name]["size"]
    served = load("/" if name == "index.html" else "/" + name)
    expected = packaged
    if name == "index.html":
        expected = expected.replace(b"\r\n", b"\n").replace(b"</head>", b'  <script src="/config.js"></script>\n</head>')
    assert served == expected, name
    return name, {"archive_sha256": sha(packaged), "served_sha256": sha(served)}

with ThreadPoolExecutor(max_workers=6) as pool:
    assets = dict(pool.map(measure, archive))
openapi = json.loads(load("/openapi.json"))
operations = sum(key in {"get","head","put","post","delete","options","patch","trace"}
                 for methods in openapi["paths"].values() for key in methods)
assert operations == 463
contract = sha(json.dumps(openapi, sort_keys=True).encode())
previous = json.loads((root / "inventory/r5-design-system-keyboard-verification.json").read_bytes())["live"]
assert contract == previous["openapi_sha256"]
installed = verify_installed_wheel(candidate, root, lab / "final-runtime/Scripts/python.exe")
report = {"candidate_installed": installed, "baseline_wheel_sha256": sha(baseline.read_bytes()),
          "unchanged_non_frontend_members": len(old), "assets": assets, "openapi_operations": operations,
          "openapi_sha256": contract}
(lab / "installed.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(f"{len(assets)} live assets, {len(old)} identical non-frontend members, {operations} OpenAPI operations")

