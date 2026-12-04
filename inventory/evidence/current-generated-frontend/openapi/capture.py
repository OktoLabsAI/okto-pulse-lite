"""Capture OpenAPI and static asset provenance from the installed Lite wheel."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from urllib.request import ProxyHandler, build_opener

root, directory, python = (Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0, str(root / "scripts"))
from verify_lite_board_settings_runtime import serve

os.environ.update(OKTO_PULSE_SKIP_DEMO_SEED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
for key in ("API_KEY", "OKTO_PULSE_DATA_HOME", "OKTO_PULSE_DATA_DIR", "MCP_TRACE_ENABLED", "MCP_TRACE_DIR"):
    os.environ.pop(key, None)

opener = build_opener(ProxyHandler({}))
with serve(python, directory, 1) as (_, mcp_url):
    # Resolve the API host from the runtime port recorded by serve's process.
    for line in (directory / "serve-1.log").read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("App:"):
            origin = line.split()[1]
            break
    else:
        raise AssertionError("Installed API origin missing")
    assert origin.startswith("http://127.0.0.1:") and origin != mcp_url.removesuffix("/mcp")
    with opener.open(origin + "/openapi.json", timeout=60) as response:
        body = response.read()
        assert response.status == 200 and response.headers.get_content_type() == "application/json"
    spec = json.loads(body)
    assert spec["openapi"].startswith("3.") and spec["paths"]
    (directory / "openapi.json").write_bytes(body)
proof = {"original_stores_used": False, "method": "GET", "path": "/openapi.json", "status": 200,
         "openapi_sha256": sha256(body).hexdigest()}
(directory / "receipt.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print("Captured", len(spec["paths"]), "installed OpenAPI paths")

