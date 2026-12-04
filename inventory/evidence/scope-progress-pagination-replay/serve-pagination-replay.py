from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic, sleep
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

repo = Path.cwd()
sys.path.insert(0, str(repo / "scripts"))
from verify_lite_board_settings_runtime import port, serve
from verify_lite_task_validation_policy import make_spec
from verify_lite_wheel import verify_installed_wheel

lab = Path(__file__).parent
from verify_lite_standard_followups import verify_file
proof = json.loads((repo / "inventory/r5-scope-progress-pagination-keyboard.json").read_bytes())["wheel"]
wheel = verify_file(repo, proof)
provenance = verify_installed_wheel(wheel, repo, Path(sys.executable))
assert proof["sha256"] == provenance["wheel_sha256"]
os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
home = lab / "served-wheel"
home.mkdir(exist_ok=True)
api_port, mcp_port = port(), port()
assert api_port != mcp_port
opener = build_opener(ProxyHandler({}))
origin = f"http://127.0.0.1:{api_port}"
prefix = "pulse_lite/frontend_dist/"
served = {}
with ZipFile(wheel) as archive:
    manifest = json.loads(archive.read(prefix + "pulse-frontend-contract.json"))
    with patch("verify_lite_board_settings_runtime.port", side_effect=[api_port, mcp_port]):
        with serve(Path(sys.executable), home, 1) as (api, _):
            for entry in manifest["files"]:
                path = entry["path"]
                expected = archive.read(prefix + path)
                assert sha256(expected).hexdigest() == entry["sha256"] and len(expected) == entry["size"]
                if path == "index.html":
                    expected = expected.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                        b"</head>", b'  <script src="/config.js"></script>\n</head>',
                    )
                with opener.open(origin + "/" + ("" if path == "index.html" else path), timeout=30) as response:
                    actual = response.read()
                    assert response.status == 200 and actual == expected, path
                    served[path] = {"status": response.status, "size": len(actual),
                                    "manifest_sha256": entry["sha256"], "served_sha256": sha256(actual).hexdigest()}
            board, = api("GET", "/boards")
            board_id = board["id"]
            path = f"/boards/{board_id}/scope-progress"
            existing = api("GET", path)["total_specs"]
            for number in range(existing, 26):
                make_spec(api, board_id, f"Pagination test Spec {number:02d}")
            first = api("GET", path)
            second = api("GET", path + "?cursor=" + first["next_cursor"])
            assert [len(first["specs"]), len(second["specs"])] == [25, 1]
            assert first["snapshot_id"] == second["snapshot_id"] and second["next_cursor"] is None
            ready = {"origin": origin, "board": board_id, "wheel": proof,
                     "page_sizes": [25, 1], "second_spec": second["specs"][0]["title"]}
            (lab / "ready.json").write_text(json.dumps(ready, indent=2) + "\n", encoding="utf-8")
            deadline = monotonic() + 600
            while not (lab / "stop").exists() and monotonic() < deadline:
                sleep(.2)
            assert (lab / "stop").exists()
result = {"wheel": proof, "served_files": served, "original_stores_used": False}
(lab / "served-assets.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(f"Compared all {len(served)} served frontend files with the installed wheel.")
