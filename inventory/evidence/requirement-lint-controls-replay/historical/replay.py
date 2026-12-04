"""Replay Board lint preference and Spec Validation admission in installed editions."""

from pathlib import Path
import sys

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent / "requirement-lint-f51ea825"))
from replay import qualified_packages
from stage_replay import Replay, serve, write_json


def probe(api, label, path):
    preflight = api.call(label + ".preflight", "GET", path + "/requirement-lint/preflight")
    alias = api.call(label + ".alias", "GET", path + "/quality-assessments/preflight?assessment_kind=requirement_lint")
    assert preflight == alias
    cycle = api.call(label + ".cycle", "GET", path + "/validation-cycle?include_planning=true")
    gate, = [item for item in cycle["planning_readiness"]["components"] if item["key"] == "requirement_lint"]
    return preflight, gate


def run(edition, label):
    folder = LAB / label
    folder.mkdir(exist_ok=False)
    packages = qualified_packages(edition)
    api = Replay(folder)
    home = folder / "home"
    try:
        with serve(edition, folder, home, 1, []) as api.origin:
            board = api.call("board_created", "POST", "/boards", 201, {
                "name": "Lint policy subject", "settings": {"require_spec_validation": True},
            })
            board_path = f"/boards/{board['id']}"
            initial = api.call("initial.settings", "GET", board_path)["settings"]
            assert initial["lint_languages"] == [] and initial["require_spec_validation"] is True
            control = api.call("control", "POST", "/boards", 201, {"name": "Lint policy control"})
            control_path = f"/boards/{control['id']}"
            control_initial = api.call("control.initial", "GET", control_path)["settings"]
            spec = api.call("spec_created", "POST", board_path + "/specs", 201, {
                "title": "Show the saved note", "delivery_context": "greenfield",
                "functional_requirements": [{"id": "fr_note", "text": "Display the saved note."}],
            })
            subject = f"/specs/{spec['id']}"
            for status in ("review", "approved"):
                assert api.call(status, "POST", subject + "/move", 200, {"status": status})["status"] == status
            stable = api.call("initial.spec", "GET", subject)
            preflight, gate = probe(api, "initial", subject)
            assert gate["state"] == "blocked" and gate["reason_codes"] == ["requirement_lint_required"]
            edited = api.call("languages_edit", "PATCH", board_path, 200, {
                "settings": {"lint_languages": ["pt-BR", "de-DE", "pt-BR"]},
            })["settings"]
            assert edited == {**initial, "lint_languages": ["pt-BR", "de-DE"]}
            assert probe(api, "edited", subject) == (preflight, gate)
            api.call("invalid_language", "PATCH", board_path, 422, {"settings": {"lint_languages": ["xx-XX"]}})
            assert api.call("after_invalid.settings", "GET", board_path)["settings"] == edited
        with serve(edition, folder, home, 2, []) as api.origin:
            assert api.call("reopened.settings", "GET", board_path)["settings"] == edited
            assert probe(api, "reopened", subject) == (preflight, gate)
            off_settings = api.call("disable", "PATCH", board_path, 200, {
                "settings": {"require_spec_validation": False},
            })["settings"]
            assert off_settings == {**edited, "require_spec_validation": False}
            off_preflight, off_gate = probe(api, "disabled", subject)
            assert off_preflight == preflight
            assert (off_gate["state"], off_gate["mode"], off_gate["native_result"]) == ("ready", "off", "off")
            assert api.call("restore", "PATCH", board_path, 200, {
                "settings": {"require_spec_validation": True},
            })["settings"] == edited
            assert probe(api, "restored", subject) == (preflight, gate)
            assert api.call("restored.spec", "GET", subject) == stable
            assert api.call("control.reopened", "GET", control_path)["settings"] == control_initial
        write_json(folder / "observed.json", {"packages": packages, "original_stores_used": False})
        print(f"{edition}: {len(api.cases)} checked HTTP responses")
    finally:
        write_json(folder / "http.json", api.cases)


if __name__ == "__main__":
    run(*sys.argv[1:])
