"""Verify the installed keyboard replay across the five native Board views."""

import ast
from hashlib import sha256
import json
from pathlib import Path

from lite_baseline_inventory import BASELINES, git
from lite_relocate_sources import transform
from verify_lite_core_test_paths import ast_structure
from verify_lite_distribution_boundaries import distribution_wheels
from verify_lite_standard_followups import require


REPORT = "r5-board-stage-keyboard-verification.json"
EVIDENCE = "inventory/evidence/board-stage-keyboard"
SCREENSHOTS = "output/playwright/r5-board-stage-keyboard"
APP = "frontend/src/App.tsx"
VIEWPORTS = {"desktop": {"width": 1440, "height": 960}, "mobile": {"width": 390, "height": 844}}
VIEWS = ("Stories", "Ideations", "Refinements", "Specs", "Tasks")
ENDPOINTS = {"stories", "ideations", "refinements", "specs", "columns"}
FRAMES = ("desktop-tasks.png", "mobile-tasks.png", "mobile-specs-enter.png", "mobile-ideations-space.png")
REVISION_QUERY = (
    ("community", "src/okto_pulse/community/api/validation_cycles.py", "src/pulse_lite/api/validation_cycles.py"),
    ("core", "src/okto_pulse/core/application/use_cases/validation_cycle.py",
     "src/core/application/use_cases/validation_cycle.py"),
    ("community", "src/okto_pulse/community/adapters/sqlalchemy_validation_cycle.py",
     "src/pulse_lite/adapters/sqlalchemy_validation_cycle.py"),
)


def board_view_group(data):
    text = data.decode("utf-8")
    marker = text.index('data-tour-id="board.tabs"')
    return text[text.rindex("<div", 0, marker):text.index("</div>", marker) + len("</div>")]


def revision_query_declaration(source):
    declaration, = (
        node for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "get_workspace_revisions"
    )
    return repr(ast_structure(declaration))


def source_proof(candidate):
    baseline = BASELINES["community"][1]
    original_group = board_view_group(git("show", f"{baseline}:{APP}"))
    candidate_group = board_view_group(git("show", f"{candidate}:{APP}"))
    require(original_group == candidate_group, "The tagged Board view controls differ from the recorded source")
    queries = {}
    for edition, original, path in REVISION_QUERY:
        tagged_ref = f"{BASELINES[edition][1]}:{original}"
        candidate_ref = f"{candidate}:{path}"
        old = revision_query_declaration(transform(git("show", tagged_ref)))
        new = revision_query_declaration(git("show", candidate_ref))
        require(old == new, f"The native workspace revision read changed: {path}")
        queries[path] = {
            "origin": original,
            "tagged_blob": git("rev-parse", tagged_ref).decode().strip(),
            "lite_blob": git("rev-parse", candidate_ref).decode().strip(),
            "relocated_ast_sha256": sha256(old.encode()).hexdigest(),
        }
    return {"view_group_sha256": sha256(original_group.encode()).hexdigest(), "workspace_revision_read": queries}


def evidence(root, record, expected):
    require(record["path"] == expected, "Unexpected keyboard evidence path")
    text = (root / expected).read_text(encoding="utf-8")
    require(sha256(text.encode()).hexdigest() == record["sha256_lf"], f"Keyboard evidence changed: {expected}")
    return text


def verify_board_stage_keyboard(root: Path, report, screenshot_index):
    candidate = report["product_source"]
    release = json.loads((root / "inventory/r5-f16-readme-wheel-verification.json").read_bytes())
    require(candidate == release["product_source_commit"] and report["tagged_community"] == BASELINES["community"][1]
            and report["wheels"] == distribution_wheels(root), "Board keyboard report used another release")
    require(report["source_proof"] == source_proof(candidate) == source_proof("HEAD"),
            "The Board keyboard source witnesses differ from the checked-out controls")
    for runner in ("fixture.py", "browser.js"):
        evidence(root, report["runners"][runner], f"{EVIDENCE}/{runner}")

    expected_actions = [(view, "Enter") for view in VIEWS]
    expected_actions.extend((view, "Space") for view in reversed(VIEWS[:-1]))
    clipped = {}
    comparable = {}
    entries = report["editions"]
    require(entries.keys() == {"baseline", "lite"}, "Board keyboard replay requires both installed editions")
    for edition, proof in entries.items():
        browser = json.loads(evidence(root, proof["browser"], f"{EVIDENCE}/{edition}-browser.json"))
        storage = json.loads(evidence(root, proof["storage"], f"{EVIDENCE}/{edition}-storage.json"))
        require(storage["edition"] == edition and storage["original_stores_used"] is False
                and storage["sqlite_integrity"] == "ok" and storage["before"] == storage["after"] == storage["restart"]
                and storage["before"]["board"][1] == "Keyboard stage audit"
                and storage["before"]["stage_counts"] == dict.fromkeys(("stories", "ideations", "refinements", "specs", "cards"), 0),
                f"The {edition} keyboard fixture altered the board or stage records")
        require(browser.keys() == VIEWPORTS.keys() and proof["screenshots"].keys() == set(FRAMES),
                f"The {edition} keyboard replay omitted a viewport")
        for frame, record in proof["screenshots"].items():
            path = f"{SCREENSHOTS}/{edition}/{frame}"
            require(record["path"] == path and {key: record[key] for key in ("sha256", "width", "height")} == screenshot_index[path]
                    and {key: record[key] for key in ("width", "height")} == VIEWPORTS[frame.partition("-")[0]],
                    f"The {edition} keyboard screenshot differs from the indexed capture")
        clipped[edition] = {}
        comparable[edition] = {}
        for device, row in browser.items():
            actions = row["actions"]
            require(row["viewport"] == VIEWPORTS[device] and 0 <= row["tabsToStories"] < 60
                    and [(action["view"], action["key"]) for action in actions] == expected_actions
                    and all(action["focus_visible"] for action in actions)
                    and row["reads"].keys() == ENDPOINTS
                    and all(200 in statuses for statuses in row["reads"].values())
                    and row["revisionQueries"] and set(row["revisionQueries"]) == {200}
                    and set(row["runtimeActivations"]) <= {200} and not row["writes"],
                    f"The {edition} {device} navigation did not complete every keyboard action and read")
            for action in actions:
                left, right = action["visible_x"]
                require(0 <= left < right <= row["viewport"]["width"]
                        and action["center_in_frame"] == (left <= action["center_x"] <= right),
                        f"Invalid {edition} {device} keyboard clipping measurement")
            clipped[edition][device] = [
                [action["view"], action["key"]] for action in actions if not action["center_in_frame"]
            ]
            comparable[edition][device] = {"actions": actions, "reads": set(row["reads"])}
    require(comparable["baseline"] == comparable["lite"] and clipped["baseline"] == {
        "desktop": [], "mobile": [["Specs", "Enter"], ["Ideations", "Space"]],
    }, "The focus or clipping observations differ between editions")
    return {
        "installed_edition_viewports": len(entries) * len(VIEWPORTS),
        "activations": len(entries) * len(VIEWPORTS) * len(expected_actions),
        "mobile_clipped_actions_per_edition": len(clipped["baseline"]["mobile"]),
        "screenshots": len(entries) * len(FRAMES),
    }
