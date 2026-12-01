"""Serve the installed Lineage correction using a copy of its predecessor's fixture."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sys
from time import monotonic, sleep
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
PREVIOUS = Path("C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/lineage-runtime-fresh/fixtures")
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "inventory/evidence/card-spec-historical-runners")]
from seed_lineage_fixture import snapshot
from stage_replay import opener, serve, write_json
from verify_lite_wheel import verify_installed_wheel

work = LAB / "installed"
home = work / "home"
copytree(PREVIOUS / "lite/home", home)
wheel = Path(sys.argv[1])
provenance = verify_installed_wheel(wheel, Path(sys.argv[2]), Path(sys.executable))
with serve("lite", work, home, 2, []) as origin:
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home.resolve())
    before = snapshot(database)
    previous = json.loads((PREVIOUS / "lite/fixture.json").read_bytes())
    before_digest = sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
    assert before_digest == previous["rows_sha256"]
    with opener.open(origin + "/openapi.json", timeout=30) as response:
        openapi = json.load(response)
    write_json(work / "openapi.json", openapi)

    assets = {}
    with ZipFile(wheel) as package:
        prefix = "pulse_lite/frontend_dist/"
        manifest = json.loads(package.read(prefix + "pulse-frontend-contract.json"))
        for item in manifest["files"]:
            path = item["path"]
            expected = package.read(prefix + path)
            assert sha256(expected).hexdigest() == item["sha256"]
            if path == "index.html":
                expected = expected.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                    b"</head>", b'  <script src="/config.js"></script>\n</head>',
                )
            with opener.open(origin + "/" + ("" if path == "index.html" else path), timeout=30) as response:
                served = response.read()
                assert response.status == 200 and served == expected, path
                assets[path] = {"status": response.status, "size": len(served), "manifest_sha256": item["sha256"],
                                "served_sha256": sha256(served).hexdigest()}
    write_json(work / "served-assets.json", {"served_files": assets})
    write_json(work / "ready.json", {"origin": origin, "wheel": provenance})
    stop = work / "stop"
    deadline = monotonic() + 660
    while not stop.exists() and monotonic() < deadline:
        sleep(.2)
    assert stop.exists(), "Installed browser replay timed out"
    after = snapshot(database)
    assert before == after
    write_json(work / "read-only.json", {
        "tables": {key: len(value) for key, value in before.items()},
        "before_sha256": before_digest,
        "after_sha256": sha256(json.dumps(after, sort_keys=True).encode()).hexdigest(),
        "original_stores_used": False,
    })
