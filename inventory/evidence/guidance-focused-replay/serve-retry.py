"""Serve a verified installed wheel and prepare synthetic guidance fixtures."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
REPO = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
sys.path.insert(0, str(REPO / "inventory/evidence/card-spec-historical-runners"))
import stage_replay
from stage_replay import Replay, opener, serve, write_json
native_open = stage_replay.opener.open


def open_with_cold_start_budget(request, data=None, timeout=30):
    if getattr(request, "method", None) == "POST":
        timeout = max(150, timeout)
    return native_open(request, data=data, timeout=timeout)


stage_replay.opener.open = open_with_cold_start_budget
from verify_lite_wheel import verify_installed_wheel

work = LAB / "server-retry"
work.mkdir()
home = work / "store"
wheel, pinned_source = map(Path, sys.argv[1:])
provenance = verify_installed_wheel(wheel, pinned_source, Path(sys.executable))
published = json.loads((REPO / "src/pulse_lite/resources/lite/manifest.json").read_bytes())
registry = json.loads((REPO / "inventory/r5-current-release-delta-audit.json").read_bytes())

with serve("lite", work, home, 1, []) as base:
    replay = Replay(work)
    replay.origin = base
    board = replay.call("fixture.board", "POST", "/boards", 201, {"name": "Guide QA Board"})
    board_path = "/boards/" + board["id"]
    ideation = replay.call("fixture.ideation", "POST", board_path + "/ideations", 201, {"title": "Guide QA parent"})
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home.resolve())
    with sqlite3.connect(db, timeout=30) as connection:
        connection.execute("UPDATE ideations SET status = 'done' WHERE id = ?", (ideation["id"],))
        assert connection.execute("SELECT changes()").fetchone() == (1,)
    refinement = replay.call("fixture.refinement", "POST", f"/ideations/{ideation['id']}/refinements", 201, {
        "ideation_id": ideation["id"], "title": "Guide QA Refinement", "in_scope": ["Retain scoped guidance."],
        "delivery_context": "greenfield",
    })
    spec = replay.call("fixture.spec", "POST", board_path + "/specs", 201, {
        "title": "Guide QA Spec", "delivery_context": "greenfield",
    })
    card = replay.call("fixture.card", "POST", board_path + "/cards", 201, {
        "title": "Guide QA Task", "card_type": "normal", "spec_id": spec["id"],
    })
    with opener.open(base + "/openapi.json", timeout=30) as response:
        openapi = json.load(response)
    assert sha256(json.dumps(openapi, sort_keys=True).encode()).hexdigest() == registry["rest"]["canonical_openapi_sha256"]
    with ZipFile(wheel) as package:
        prefix = "pulse_lite/frontend_dist/"
        manifest = json.loads(package.read(prefix + "pulse-frontend-contract.json"))
        assets = {}
        for item in manifest["files"]:
            path = item["path"]
            expected = package.read(prefix + path)
            assert sha256(expected).hexdigest() == item["sha256"]
            if path == "index.html":
                expected = expected.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(
                    b"</head>", b'  <script src="/config.js"></script>\n</head>',
                )
            with opener.open(base + "/" + ("" if path == "index.html" else path), timeout=30) as served:
                data = served.read()
                assert served.status == 200 and data == expected, path
                assets[path] = {"status": served.status, "size": len(data), "manifest_sha256": item["sha256"],
                                "served_sha256": sha256(data).hexdigest()}
    assert len(assets) == 79
    write_json(LAB / "served-assets.json", {"served_files": assets})
    write_json(LAB / "openapi.json", openapi)
    write_json(LAB / "ready.json", {
        "origin": base, "board": board["id"], "refinement": refinement["id"], "card": (card.get("card") or card)["id"],
        "original_stores_used": False, "wheel": provenance,
        "published_guides": [item["uri"] for item in published["resources"]],
    })
    print("Installed wheel and disposable browser fixture ready", flush=True)
    deadline = monotonic() + 900
    while not (LAB / "stop").exists():
        if monotonic() > deadline:
            raise TimeoutError("Browser observation did not finish")
        sleep(1)
