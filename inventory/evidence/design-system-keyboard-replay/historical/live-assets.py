from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

lab, baseline_wheel, candidate_wheel = (Path(item) for item in sys.argv[1:])
prefix = "pulse_lite/frontend_dist/"
contract_path = prefix + "pulse-frontend-contract.json"

def digest(data):
    return sha256(data).hexdigest()

def read_http(origin, path):
    opener = build_opener(ProxyHandler({}))
    with opener.open(origin + path, timeout=20) as response:
        content = response.read()
        assert response.status == 200, path
        return content

def measure(label, wheel):
    origin = json.loads((lab / label / "ready.json").read_bytes())["url"]
    with ZipFile(wheel) as archive:
        non_frontend = {name: digest(archive.read(name)) for name in archive.namelist()
                        if not name.startswith(prefix) and not name.endswith(("/", ".dist-info/RECORD"))}
        manifest = json.loads(archive.read(contract_path))
        entries = {entry["path"]: entry for entry in manifest["files"]}
        assert len(entries) == len(manifest["files"])
        assets = {name: archive.read(prefix + name) for name in entries}
        def probe(item):
            path, content = item
            entry = entries[path]
            assert digest(content) == entry["sha256"] and len(content) == entry["size"]
            actual = read_http(origin, "/" if path == "index.html" else "/" + path)
            expected = content
            if path == "index.html":
                expected = content.replace(b"\r\n", b"\n").replace(
                    b"</head>", b'  <script src="/config.js"></script>\n</head>'
                )
            assert actual == expected, path
            return path, {"served_sha256": digest(actual), "archive_sha256": digest(content)}
        with ThreadPoolExecutor(max_workers=6) as executor:
            verified = dict(executor.map(probe, assets.items()))
    openapi = json.loads(read_http(origin, "/openapi.json"))
    operation_count = sum(
        key in {"get", "head", "put", "post", "delete", "options", "patch", "trace"}
        for operations in openapi["paths"].values() for key in operations
    )
    result = {"wheel_sha256": digest(wheel.read_bytes()), "assets": verified,
              "openapi_sha256": digest(json.dumps(openapi, sort_keys=True).encode()), "openapi_operations": operation_count}
    return result, non_frontend

old, before = measure("baseline", baseline_wheel)
new, after = measure("candidate", candidate_wheel)
assert before == after and old["openapi_sha256"] == new["openapi_sha256"]
assert len(old["assets"]) == len(new["assets"]) == 79
result = {"baseline": old, "candidate": new, "unchanged_non_frontend_members": len(after)}
(lab / "live-assets.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(f"Verified both wheels' 79 served assets, {len(after)} unchanged non-frontend members and {new['openapi_operations']} identical OpenAPI operations.")

