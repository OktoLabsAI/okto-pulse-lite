from pathlib import Path
import json
import sys

from stage_replay import Replay, serve, write_json

root = Path(__file__).resolve().parent
edition = sys.argv[1]
assert edition in {"baseline", "candidate"}
directory = root / edition
state = json.loads((directory / "state-2.json").read_bytes())
home = directory / "home"
replay = Replay(directory)
board = state["gate_board"]
spec = state["gate_spec"]
binding = f"/boards/{board}/checklist-bindings/spec/spec_validation"
with serve(edition, directory, home, 5, []) as replay.origin:
    write_json(directory / "ready-2.json", {"origin": replay.origin})
    current = replay.call("fixture.binding.initial", "GET", binding)
    if current["mode"] == "blocking":
        initial_revision = current["expected_revision"]
        for step, mode in enumerate(("advisory", "blocking", "advisory", "blocking", "advisory"), 1):
            saved = replay.call(f"fixture.binding.preparation.{step}", "PUT", binding, payload={
                "mode": mode,
                "expected_revision": current["expected_revision"],
                "template_version_id": "/specify/v1",
            })
            current = saved["effective"]
            assert (current["mode"], current["expected_revision"]) == (mode, initial_revision + step)
        replay.call("fixture.mockup.setup", "POST", f"/spec/{spec}/screen-mockups", 201, {
            "title": "Fixture without task coverage", "html_content": "<main>Checklist fixture</main>",
        })
    first = json.loads((directory / "raw-1.json").read_bytes())["checklist.binding.set"]["body"]["effective"]
    assert (current["mode"], current["expected_revision"]) == ("advisory", first["expected_revision"] + 5), current
    spec_data = replay.call("fixture.mockup.initial", "GET", f"/specs/{spec}")
    screen, = (item for item in spec_data["screen_mockups"] if item["title"] == "Fixture without task coverage")
    assert screen["id"].startswith("sm_")
    assert screen["html_content"] == "<main>Checklist fixture</main>"
    write_json(directory / "gate-fixture.json", replay.cases)
    source = root / "gate_effects.py"
    sys.argv = [str(source), edition]
    exec(compile(source.read_bytes(), str(source), "exec"), {"__name__": "__main__", "__file__": str(source)})
