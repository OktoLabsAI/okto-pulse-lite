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

baseline = root / "dist/historical/5fe092e0ac1775656cf937fb8ae93b44286597b8bfa71a5658bdb703e58a7993/okto_pulse_lite-0.4.3-py3-none-any.whl"
candidate = root / "dist/historical/7d4c9e8c23e75fce9a0227d0c944cde5af73513ebc1fd7db570b0812ea2aaab6/okto_pulse_lite-0.4.3-py3-none-any.whl"
prefix = "pulse_lite/frontend_dist/"
sha = lambda data: sha256(data).hexdigest()
origin = json.loads((lab / "candidate/ready-1.json").read_bytes())["origin"]

def load(path):
    with build_opener(ProxyHandler({})).open(origin + path, timeout=35) as response:
        assert response.status == 200
        return response.read()

def non_frontend(archive):
    return {name: sha(archive.read(name)) for name in archive.namelist()
            if not name.startswith(prefix) and not name.endswith(("/", ".dist-info/RECORD"))}

with ZipFile(baseline) as before, ZipFile(candidate) as after:
    old = non_frontend(before)
    new = non_frontend(after)
    assert old.keys() == new.keys()
    metadata_names = {"okto_pulse_lite-0.4.3.dist-info/METADATA", "okto_pulse_lite-0.4.3.dist-info/WHEEL"}
    assert {name for name, old_hash in old.items() if new[name] != old_hash} == metadata_names
    metadata, wheel = sorted(metadata_names)
    assert before.read(metadata).replace(b"Metadata-Version: 2.5\n", b"Metadata-Version: 2.4\n", 1) == after.read(metadata)
    assert before.read(wheel).replace(b"Generator: hatchling 1.33.0\n", b"Generator: hatchling 1.29.0\n", 1) == after.read(wheel)
    metadata_changes = {"metadata_version": ["2.5", "2.4"], "hatchling": ["1.33.0", "1.29.0"]}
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
installed = verify_installed_wheel(candidate, lab / "source", lab / "candidate-runtime/Scripts/python.exe")
report = {"candidate_installed": installed, "baseline_wheel_sha256": sha(baseline.read_bytes()),
          "unchanged_non_frontend_members": len(old) - len(metadata_names), "metadata_changes": metadata_changes, "assets": assets, "openapi_operations": operations,
          "openapi_sha256": contract}
(lab / "installed.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(f"{len(assets)} live assets, {len(old) - len(metadata_names)} identical non-frontend members, {operations} OpenAPI operations")
