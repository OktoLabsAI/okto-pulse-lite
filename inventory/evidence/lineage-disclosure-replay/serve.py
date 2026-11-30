"""Replay three installed editions against copies of disposable Lineage fixtures."""

from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sys
from time import monotonic, sleep
from zipfile import ZipFile

edition = sys.argv[1]
repo, source = map(Path, sys.argv[2:4])
work = Path(__file__).resolve().parent / edition
assert edition in {"tagged", "previous", "corrected"}
assert source.name in {"baseline", "lite"}
sys.path.extend([str(repo / "scripts"), str(repo / "inventory/evidence/card-spec-historical-runners")])

from seed_lineage_fixture import snapshot
from stage_replay import opener, serve, write_json
from verify_lite_standard_followups import verify_file

report = json.loads((repo / "inventory/r5-lineage-keyboard-verification.json").read_bytes())
if edition == "tagged":
    package_receipt = json.loads((source / "fixture.json").read_bytes())
    references = [package["proof"] for package in package_receipt["packages"]]
else:
    references = [report["previous_wheel" if edition == "previous" else "wheel"]]

installed = Path(sys.prefix) / "Lib/site-packages"
packages = []
for reference in references:
    wheel = verify_file(repo, reference)
    with ZipFile(wheel) as archive:
        files = [item for item in archive.namelist() if item.startswith(("okto_pulse/", "core/", "pulse_lite/"))
                 and not item.endswith("/")]
        assert files and all((installed / item).read_bytes() == archive.read(item) for item in files)
    packages.append({"wheel_sha256": reference["sha256"], "package_members": len(files), "filename": wheel.name})

home = work / "work-home"
assert home.resolve().is_relative_to(work.resolve())
copytree(source / "home", home)
database, = home.rglob("pulse.db")
assert database.resolve().is_relative_to(home.resolve())
fixture = json.loads((source / "fixture.json").read_bytes())
assert fixture["original_stores_used"] is False

def digest(rows):
    return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

with serve("baseline" if edition == "tagged" else "lite", work, home, 2, []) as origin:
    before = snapshot(database)
    assert digest(before) == fixture["rows_sha256"]
    if edition == "corrected":
        with opener.open(origin + "/openapi.json", timeout=40) as response:
            write_json(work / "openapi.json", json.load(response))
        assets = {}
        with ZipFile(wheel) as archive:
            prefix = "pulse_lite/frontend_dist/"
            manifest = json.loads(archive.read(prefix + "pulse-frontend-contract.json"))
            for entry in manifest["files"]:
                path = entry["path"]
                expected = archive.read(prefix + path)
                assert sha256(expected).hexdigest() == entry["sha256"]
                if path == "index.html":
                    expected = expected.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                        b"</head>", b'  <script src="/config.js"></script>\n</head>')
                with opener.open(origin + "/" + ("" if path == "index.html" else path), timeout=30) as response:
                    data = response.read()
                    assert response.status == 200 and data == expected, path
                    assets[path] = {"status": response.status, "size": len(data), "manifest_sha256": entry["sha256"],
                                    "served_sha256": sha256(data).hexdigest()}
        write_json(work / "served-assets.json", {"served_files": assets})
    write_json(work / "ready.json", {"origin": origin, "board": fixture["board"], "edition": edition,
                                      "packages": packages, "original_stores_used": False})
    print(edition, "fixture ready", flush=True)
    stop = work / "stop"
    deadline = monotonic() + 900
    while not stop.exists() and monotonic() < deadline:
        sleep(0.25)
    assert stop.exists(), "Installed browser replay did not finish before its deadline"
    after = snapshot(database)
    assert after == before
    write_json(work / "read-only.json", {"tables": {table: len(rows) for table, rows in before.items()},
                                        "before_sha256": digest(before), "after_sha256": digest(after),
                                        "original_stores_used": False})
