"""Read every manifest asset over HTTP from a disposable installed Lite fixture."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from replay_lite_stage_creation import OPENER, ROOT, write
from verify_lite_current_release_delta import DIST, PROGRESS_PAGINATION, verify_served_assets


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    args = parser.parse_args()
    fixture = args.fixture.resolve()
    server = json.loads((fixture / "ready.json").read_bytes())
    origin = server["url"]
    if (server["edition"] != "lite" or server["original_stores_used"] is not False
            or urlsplit(origin).hostname != "127.0.0.1"):
        raise ValueError("A disposable Lite loopback fixture is required")
    release = json.loads((ROOT / PROGRESS_PAGINATION).read_bytes())
    wheel = server["wheels"]["lite"]
    if wheel["sha256"] != release["wheel"]["sha256"]:
        raise ValueError("The fixture uses a different Lite wheel")
    served = {}
    with ZipFile(ROOT / wheel["path"]) as archive:
        manifest = json.loads(archive.read(DIST + "pulse-frontend-contract.json"))
        for entry in manifest["files"]:
            name = entry["path"]
            path = "/" if name == "index.html" else "/" + name
            with OPENER.open(origin + path, timeout=30) as response:
                content = response.read()
                served[name] = {"status": response.status, "size": len(content),
                                "manifest_sha256": entry["sha256"], "served_sha256": sha256(content).hexdigest()}
        verify_served_assets(archive, served, len(manifest["files"]))
    write(fixture / "served-assets.json", {"wheel": release["wheel"], "original_stores_used": False,
                                          "server": server, "served_files": served})
    print(f"Verified {len(served)} assets over HTTP from the installed Lite wheel")


if __name__ == "__main__":
    main()
