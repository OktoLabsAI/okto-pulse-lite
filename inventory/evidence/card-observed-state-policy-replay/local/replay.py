"""Compare saved observed-source policies across installed Community and Lite restarts."""

import json
from hashlib import sha256
from pathlib import Path
import sqlite3
from contextlib import closing
import sys
from zipfile import ZipFile

LAB = Path(__file__).resolve().parent
ROOT = Path.cwd()
BASE_REPLAY = LAB / "helper/receipt-replay.py"
source = BASE_REPLAY.read_text(encoding="utf-8")
old = '"declared_dirty": False,\n                                "reproducibility_claim": "committed"'
new = '"declared_dirty": not name.startswith("committed-"),\n                                "reproducibility_claim": "committed" if name.startswith("committed-") else "worktree_snapshot"'
assert source.count(old) == 1
namespace = {"__file__": __file__, "__name__": "receipt_fixture"}
exec(compile(source.replace(old, new), str(BASE_REPLAY), "exec"), namespace)
Replay, serve, write_json, BASE, state = (namespace[name] for name in ("Replay", "serve", "write_json", "BASE", "state"))
EDITION = sys.argv[1]
assert EDITION in {"baseline", "lite"}
FIELD = "observed_state_policy"
STRICT = "require_committed_attestation"
PERMISSIVE = "allow_dirty_attestation"
BLOCKER = "code_investigation_unavailable"

def verify_installation():
    inventory = ROOT / "inventory"
    baseline = json.loads((inventory / "r5-card-target-receipt-policy-restart.json").read_bytes())
    lite = json.loads((inventory / "r5-scope-progress-pagination-keyboard.json").read_bytes())
    wheels = baseline["tagged_wheels"] if EDITION == "baseline" else {"lite": lite["wheel"]}
    site = Path(sys.prefix) / "Lib/site-packages"
    counts = {}
    for edition, proof in wheels.items():
        folder = ROOT / ("dist/baseline" if EDITION == "baseline" else "dist")
        file = folder / Path(proof["path"]).name
        assert sha256(file.read_bytes()).hexdigest() == proof["sha256"]
        with ZipFile(file) as wheel:
            members = [name for name in wheel.namelist()
                       if name.startswith(("core/", "pulse_lite/", "okto_pulse/")) and not name.endswith("/")]
            assert members and all((site / name).read_bytes() == wheel.read(name) for name in members)
        counts[edition] = {**proof, "members": len(members)}
    return counts

def observed_receipt(database, fixture):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        receipt, = db.execute("SELECT * FROM code_investigation_receipts WHERE id = ?", (fixture["receipt"],)).fetchall()
        return {"receipt_id": fixture["receipt"], "resolution_id": fixture["resolution"],
                "row_sha256": sha256(json.dumps(receipt, default=str).encode()).hexdigest()}

def run():
    directory = LAB / (EDITION + (sys.argv[2] if len(sys.argv) > 2 else ""))
    directory.mkdir()
    home = directory / "home"
    client = Replay(directory)
    results = {"wheels": verify_installation(), "original_stores_used": False}
    try:
        with serve(EDITION, directory, home, 1, []) as client.origin:
            database, = home.rglob("pulse.db")
            assert database.resolve().is_relative_to(home.resolve())
            agent = client.call("fixture.agent", "POST", "/agents", 201,
                                body={"name": "Isolated observed workspace verifier"}, keep=False)
            key = agent["reveal_once_secret"]
            fixtures = {label: client.prepare(label, agent["agent"]["id"], key, database)
                        for label in ("edited", "control", "committed")}
            results["fixtures"] = fixtures
            before = {label: observed_receipt(database, fixture) for label, fixture in fixtures.items()}
            initial = {label: client.patch(f"{label}.initial", fixture["board"], BASE)
                       for label, fixture in fixtures.items()}
            for label, fixture in fixtures.items():
                client.evaluate(f"{label}.before_patch", fixture, database, expected=None, advance=False, phase=1, key=key)
                assert initial[label]["code_traceability"][FIELD] == PERMISSIVE
            results["stored_initial"] = initial
            for label in ("edited", "committed"):
                settings = client.patch(f"{label}.strict", fixtures[label]["board"], {FIELD: STRICT})
                assert settings == initial[label] | {"code_traceability": initial[label]["code_traceability"] | {FIELD: STRICT}}
            results["initial_receipts"] = before
        with serve(EDITION, directory, home, 2, []) as client.origin:
            results["strict_after_restart"] = {}
            for label, fixture in fixtures.items():
                expected_policy = PERMISSIVE if label == "control" else STRICT
                settings = client.patch(f"{label}.reopened", fixture["board"])
                assert settings == initial[label] | {"code_traceability": initial[label]["code_traceability"] | {FIELD: expected_policy}}
                assert observed_receipt(database, fixture) == before[label]
                case = client.evaluate(f"{label}.reopened", fixture, database, expected=BLOCKER if label == "edited" else None,
                                       advance=True, phase=2, key=key)
                results["strict_after_restart"][label] = {"policy": expected_policy, **case}
            edited = fixtures["edited"]
            assert client.patch("edited.restored", edited["board"], {FIELD: PERMISSIVE}) == initial["edited"]
        with serve(EDITION, directory, home, 3, []) as client.origin:
            assert client.patch("edited.reopened_restored", edited["board"]) == initial["edited"]
            assert observed_receipt(database, edited) == before["edited"]
            results["after_restoration_and_restart"] = {
                "policy": PERMISSIVE, **client.evaluate("edited.recovered", edited, database, expected=None, advance=True,
                                                       phase=3, key=key),
            }
            results["final"] = {label: state(database, fixture) for label, fixture in fixtures.items()}
            results["receipt_storage_unchanged"] = all(observed_receipt(database, fixture) == before[label]
                                                          for label, fixture in fixtures.items())
            assert results["receipt_storage_unchanged"]
        write_json(directory / "result.json", results)
    finally:
        write_json(directory / "http.json", client.http)

if __name__ == "__main__":
    run()
