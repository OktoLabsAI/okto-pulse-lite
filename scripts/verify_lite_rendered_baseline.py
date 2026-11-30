"""Verify the declaration bindings for reviewed tagged UI captures."""

from hashlib import sha256
import json
from pathlib import PurePosixPath
from struct import unpack

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require, verify_file
from verify_lite_standard_qualification import observe_junit, read_json


REPORT = "inventory/r5-rendered-capture-coverage.json"
OVERVIEW_REPORT = "inventory/r5-overview-capture-coverage.json"
VISUAL_COMPARISON = "inventory/r5-installed-visual-comparison.json"
CODE_EVIDENCE = "inventory/r5-code-evidence-verification.json"
KG_ROUTE_COMPARISON = "inventory/r5-kg-route-comparison.json"
DIALOG_ANALYTICS_CAPTURES = "inventory/r5-retained-dialog-analytics-captures.json"
STANDALONE_EDITOR_CAPTURES = "inventory/r5-standalone-editor-comparison.json"
SPEC_DIALOG_CAPTURES = "inventory/r5-installed-spec-dialogs.json"
TERMS_GUIDELINE_CAPTURES = "inventory/r5-terms-guideline-configuration.json"
NODE_DETAIL_CAPTURES = "inventory/r5-installed-node-detail-modal.json"
SPEC_EDITOR_CAPTURES = "inventory/r5-spec-verification-editors.json"
METRICS_PANEL_CAPTURES = "inventory/r5-metrics-panel-visual-pair.json"
COMPONENTS = "frontend/src/components/"
CARD_MODAL = "kanban/CardModal.tsx"
TASK_LIST = "tasks-list"
PAGINATOR = ("shared/AccessiblePaginator.tsx", "AccessiblePaginator")
POPULATED_VIEWS = {
    "stories-list": ("stories/StoriesPanel.tsx", "StoriesPanel"),
    "stories-detail": ("stories/StoryModal.tsx", "StoryModal"),
    "ideations-list": ("ideations/IdeationsPanel.tsx", "IdeationsPanel"),
    "ideations-detail": ("ideations/IdeationModal.tsx", "IdeationModal"),
    "refinements-list": ("refinements/RefinementsPanel.tsx", "RefinementsPanel"),
    "refinements-detail": ("refinements/RefinementModal.tsx", "RefinementModal"),
    "specs-list": ("specs/SpecsPanel.tsx", "SpecsPanel"),
    "specs-detail": ("specs/SpecModal.tsx", "SpecModal"),
    TASK_LIST: ("kanban/KanbanBoard.tsx", "KanbanBoard"),
    "tasks-detail": (CARD_MODAL, "CardModal"),
    "tasks-comments": (CARD_MODAL, "CommentsTab"),
    "tasks-qa": (CARD_MODAL, "QATab"),
}
CODE_VIEWS = {
    ("CodeEvidencePanel.tsx", "CodeEvidencePanel"): "refinement-code-evidence.png",
    ("ReceiptDetailModal.tsx", "ReceiptDetailModal"): "investigation-receipt.png",
    ("TraceabilityDisclosure.tsx", "TraceabilityDisclosure"): "investigation-receipt.png",
    ("TraceabilityDisclosure.tsx", "TraceabilityBadge"): "investigation-receipt.png",
}
APP = ("frontend/src/App.tsx", "App")
HEADER = ("layout/Header.tsx", "Header")
AGENTS = ("layout/AgentsModal.tsx", "AgentsModal")
SETTINGS = (HEADER, ("board/BoardSettingsForm.tsx", "BoardSettingsForm"))
HELP = ("help/HelpPanel.tsx", "HelpPanel")
OVERVIEW_VIEWS = {
    "about": (HEADER,),
    "agents-board-access": (AGENTS,),
    "agents-key-setup": (AGENTS,),
    "analytics": (("analytics/AnalyticsPage.tsx", "AnalyticsPage"), ("analytics/OverviewDashboard.tsx", "OverviewDashboard")),
    "board-settings": SETTINGS,
    "board-tabs": (HEADER,),
    "dark-board": (APP, HEADER, ("layout/Sidebar.tsx", "Sidebar"), ("layout/Sidebar.tsx", "BoardList"),
                   ("stories/StoriesPanel.tsx", "StoriesPanel")),
    "dark-header-menu": (HEADER,),
    "design-system": (("board/DesignSystemPanel.tsx", "DesignSystemPanel"),
                      ("shared/ImportExportButtons.tsx", "ImportExportButtons")),
    "guidelines": (("guidelines/GuidelinesPanel.tsx", "GuidelinesPanel"),),
    "header-menu": (HEADER,),
    "help": (HELP,),
    "help-bug": (HELP,),
    "help-governance": (HELP,),
    "ideations": (APP, ("ideations/IdeationsPanel.tsx", "IdeationsPanel"), PAGINATOR),
    "knowledge-graph": (("knowledge/KnowledgeGraphPage.tsx", "KnowledgeGraphPage"),
                        ("knowledge/GraphControlsPanel.tsx", "GraphControlsPanel"), ("knowledge/EmptyState.tsx", "EmptyState")),
    "refinements": (APP, ("refinements/RefinementsPanel.tsx", "RefinementsPanel"), PAGINATOR),
    "reviewer-policy": SETTINGS,
    "specs": (APP, ("specs/SpecsPanel.tsx", "SpecsPanel"), PAGINATOR),
    "stories": (APP, ("stories/StoriesPanel.tsx", "StoriesPanel")),
    "tasks": (APP, ("kanban/KanbanBoard.tsx", "KanbanBoard"), ("kanban/KanbanColumn.tsx", "KanbanColumn")),
}


def declaration_id(ui, component):
    path, symbol = component
    if not path.startswith("frontend/"):
        path = COMPONENTS + path
    matches = [identity for identity, row in ui.items()
               if row["path"] == path and row["symbol"] == symbol and row["exported_as"] != "default"]
    require(len(matches) == 1, f"Could not identify the pinned renderer for {component}")
    return matches[0]


def populated_components(view):
    direct = POPULATED_VIEWS[view]
    if view == TASK_LIST:
        return direct, ("kanban/KanbanColumn.tsx", "KanbanColumn"), ("kanban/KanbanCard.tsx", "KanbanCard")
    if view.endswith("-list"):
        return direct, PAGINATOR
    return (direct,)


def verify_metrics_panel_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / METRICS_PANEL_CAPTURES)
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    panel_path = "frontend/src/components/layout/MetricsSettingsPanel.tsx"
    renderer = declaration_id(ui, (panel_path, "MetricsSettingsPanel"))
    require(report["baseline"] == {edition: baseline[1] for edition, baseline in BASELINES.items()}
            and report["lite_source_commit"] == stage["lite_source_commit"]
            and report["source_blobs"] == {
                edition: git("rev-parse", f"{commit}:{panel_path}").decode().strip()
                for edition, commit in (("baseline", report["baseline"]["community"]),
                                        ("lite", report["lite_source_commit"]))
            }
            and git("rev-parse", f"HEAD:{panel_path}").decode().strip() == report["source_blobs"]["lite"],
            "The Metrics panel replay has stale product sources")
    require({identity for identity, row in entries.items() if METRICS_PANEL_CAPTURES in row["evidence"]} == {renderer},
            "Metrics capture evidence has a missing or unrelated declaration link")
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    views = {"startup": ("opt-in", "Metrics opt-in"), "settings": ("settings", "Metrics")}
    expected_cases = {f"{size}-{capture}" for size in sizes for capture, _ in views.values()}
    require(report["pairs"].keys() == expected_cases and set(report["editions"]) == {"baseline", "lite"},
            "The Metrics panel capture pairs are incomplete")
    expected_wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    for edition, replay in report["editions"].items():
        server, browser = replay["server"], replay["browser"]
        require(server["edition"] == edition and server["original_stores_used"] is False
                and expected_wheels[edition] == {role: {key: item[key] for key in ("path", "sha256")}
                                                 for role, item in server["wheels"].items()}
                and all(item["members"] > 0 for item in server["wheels"].values())
                and browser["before"] == browser["after"]
                and browser["before"]["mode"] == "off" and browser["before"]["source"] == "default"
                and browser["metric_writes"] == browser["metric_errors"] == []
                and [case["size"] for case in browser["cases"]] == list(sizes),
                f"The {edition} Metrics replay changed consent, installation or viewport count")
        for case in browser["cases"]:
            size, viewport = case["size"], case["viewport"]
            for key, (capture, title) in views.items():
                item = case[key]
                name = f"{size}-{capture}"
                proof = report["pairs"][name][edition]
                require(viewport == sizes[size] and screenshots[proof["path"]] == {
                    "sha256": proof["sha256"], "width": viewport[0], "height": viewport[1],
                } and item["screenshot"] == f"{name}.png" and item["title"] == title and item["mode"] == "off"
                    and item["dismissed"] and item["dialog"] == item["switch_named"] == (edition == "lite")
                    and (edition == "baseline" or item["initial_focus_on_close"])
                    and (item["dismissal_survives_reload"] if key == "startup" else item["refreshed_status"] == 200),
                    f"Invalid {edition} Metrics evidence for {name}")
        if verify_artifacts:
            require(read_json(verify_file(root, replay["fixture_terminal"])) == server,
                    f"The {edition} Metrics fixture terminal record differs")
            command = (root / report["runner"]).read_text(encoding="utf-8").rstrip()
            transcript = verify_file(root, replay["browser_log"]).read_text(encoding="utf-8-sig")
            heading, result, code = transcript.split("\n", 2)
            require(heading == "### Result" and json.loads(result) == browser
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({command}\n)(page);\n```\n"),
                    f"The {edition} Metrics browser replay differs from the recorded observations")
            for item in server["wheels"].values():
                verify_file(root, item)
    captures = [catalog["entries"][renderer], *catalog["additional_captures"][renderer]]
    require({item["path"] for item in captures} == {pair["baseline"]["path"] for pair in report["pairs"].values()},
            "The Metrics renderer does not link all four tagged captures")
    return {"pairs": len(expected_cases), "identical_pairs": sum(pair["changed_pixels"] == 0
                                                                for pair in report["pairs"].values()),
            "rendered_declarations": 1}


def verify_kg_route_comparison(root, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / KG_ROUTE_COMPARISON)
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    server = report["server"]
    require(report["baseline"] == server["baseline"] == pinned
            and server["original_stores_used"] is False and set(server["editions"]) == {"baseline", "lite"},
            "The KG route comparison used a different baseline or fixture")
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    require(report["lite_source_commit"] == release["source_commit"]
            and stage["lite_source_commit"] == release["source_commit"]
            and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and not git("diff", "--name-only", release["source_commit"], "--", "src", "frontend", "pyproject.toml", "uv.lock").strip(),
            "The KG route comparison does not use the current installed Lite source")
    views = {"kg-health": "KG Health Dashboard", "kg-diagnostics": "Diagnostics",
             "cognitive-action-center": "Resolve knowledge gaps"}
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    expected = {f"{size}-{view}" for size in sizes for view in views}
    require(report["pairs"].keys() == expected and report["rendered_declarations"].keys() == views.keys(),
            "The KG comparison is missing a view or viewport")
    bound = {identity for group in report["rendered_declarations"].values() for identity in group}
    require(bound == {identity for identity, row in entries.items() if KG_ROUTE_COMPARISON in row["evidence"]},
            "The KG comparison has missing or unrelated declaration links")
    routes = {"/kg-health", "/cognitive-action-center"}
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    for edition, fixture in server["editions"].items():
        terminal = fixture["terminal"]
        observed_wheels = terminal["wheels"]
        require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                and observed_wheels.keys() == wheels[edition].keys()
                and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                        for name, item in observed_wheels.items())
                and fixture["routes"].keys() == routes
                and all(item["status"] == 200 and item["type"] == "text/html" for item in fixture["routes"].values())
                and fixture["storage"]["sqlite_quick_check"] == "ok"
                and any(board["name"] == "My Board" for board in fixture["storage"]["boards"]),
                f"The {edition} KG fixture used an unexpected installation or missing native route")
    for label, pair in report["pairs"].items():
        size, view = label.split("-", 1)
        require(pair["viewport"] == sizes[size], f"KG comparison viewport mismatch: {label}")
        headings = []
        for edition in ("baseline", "lite"):
            item = pair[edition]
            expected_image = screenshots[item["path"]]
            require(expected_image == {"sha256": item["sha256"], "width": sizes[size][0], "height": sizes[size][1]},
                    f"Unexpected {edition} image in KG comparison: {label}")
            case, = [case for case in report["browser"][edition]["observations"]["cases"] if case["label"] == label]
            route = "/cognitive-action-center" if view == "cognitive-action-center" else "/kg-health"
            expected_hash = "#kg-health-diagnostics" if view == "kg-diagnostics" else ""
            require(case["viewport"] == sizes[size] and case["route"] == route and case["board"] == "My Board"
                    and case["heading"] == views[view] and case["hash"] == expected_hash
                    and case["heading"] in case["headings"] and case["screenshot"] == PurePosixPath(item["path"]).name,
                    f"Unexpected {edition} browser observation: {label}")
            headings.append(case["headings"])
        require(headings[0] == headings[1], f"KG headings differ for {label}")
        for identity in report["rendered_declarations"][view]:
            bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
            require(any(binding.get("source") == "installed_kg_routes"
                        and binding.get("path_pointer") == f"/pairs/{label}/baseline/path" for binding in bindings),
                    f"Missing tagged KG capture for {identity}: {label}")
    require(set(report["browser"]) == {"baseline", "lite"}, "The KG browser comparison needs both editions")
    runner = "scripts/replay_lite_kg_routes.js"
    if verify_artifacts:
        script = (root / runner).read_text(encoding="utf-8").rstrip()
        require(report["runner"] == runner, "KG browser replay cites an unexpected runner")
    for edition, run in report["browser"].items():
        observations = run["observations"]
        require(len(observations["cases"]) == len(expected) and observations["writes"] == observations["errors"] == []
                and all(error["status"] == 503 for error in observations["activation_errors"]),
                f"The {edition} KG browser recorded an unexpected write or server response")
        if verify_artifacts:
            fixture = server["editions"][edition]
            before = read_json(verify_file(root, fixture["before"]))
            after = read_json(verify_file(root, fixture["after"]))
            require(read_json(verify_file(root, fixture["terminal_record"])) == fixture["terminal"]
                    and before["storage"] == after["storage"] == fixture["storage"]
                    and {route: before["documents"][route] for route in routes} == fixture["routes"],
                    f"The {edition} KG fixture evidence changed during the replay")
            log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, result, code = log.split("\n", 2)
            require(heading == "### Result" and json.loads(result) == observations
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                    and verify_file(root, run["exit"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} KG browser replay changed or failed")
            for wheel in wheels[edition].values():
                verify_file(root, wheel)
    return {"pairs": len(expected), "identical_pairs": sum(pair["changed_pixels"] == 0 for pair in report["pairs"].values()),
            "rendered_declarations": len(bound)}


def verify_dialog_analytics_captures(root, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / DIALOG_ANALYTICS_CAPTURES)
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    server = report["server"]
    require(report["baseline"] == server["baseline"] == pinned and server["original_stores_used"] is False
            and report["lite_source_commit"] == stage["lite_source_commit"] == release["source_commit"]
            and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and server["editions"].keys() == report["browser"].keys() == {"baseline", "lite"},
            "Dialog and Analytics captures used different source or storage")
    views = {"onboarding": "Welcome to Okto Pulse", "create-board": "New Board",
             "canonical-coverage": "Coverage & Traceability", "delivery-intelligence": "Delivery Intelligence",
             "flow-health": "Flow Health & Governed Rework", "kg-effectiveness": "KG Health & Cognitive Effectiveness",
             "bug-clusters": "Bug clusters"}
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    pairs = report["pairs"]
    require(pairs.keys() == {f"{size}-{view}" for size in sizes for view in views},
            "Dialog and Analytics visual coverage is incomplete")
    bound = {pair["declaration"] for pair in pairs.values()}
    require(len(bound) == len(views)
            and bound == {identity for identity, row in entries.items() if DIALOG_ANALYTICS_CAPTURES in row["evidence"]},
            "Dialog and Analytics evidence does not match the inventory links")
    observed = {edition: {case["label"]: case for case in run["observations"]["cases"]}
                for edition, run in report["browser"].items()}
    for label, pair in pairs.items():
        size, view = label.split("-", 1)
        group = "dialogs" if view in {"onboarding", "create-board"} else "analytics"
        require(pair["viewport"] == sizes[size], f"Unexpected capture viewport: {label}")
        identity = pair["declaration"]
        bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
        require(any(item.get("source") == "paired_retained_dialog_analytics"
                    and item.get("path_pointer") == f"/pairs/{label}/baseline/path" for item in bindings),
                f"Missing tagged declaration capture: {label}")
        for edition in ("baseline", "lite"):
            image = pair[edition]
            width, height = image["size"]
            require(screenshots[image["path"]] == {"sha256": image["sha256"], "width": width, "height": height},
                    f"Screenshot index differs for {edition} {label}")
            case = observed[edition][label]
            require(case["passed"] is True and case["viewport"] == sizes[size] and case["theme"] == "light"
                    and case["document_status"] == 200 and views[view] in case["headings"],
                    f"Browser capture did not settle for {edition} {label}")
            if group == "analytics":
                require(case["path"] == f"/analytics/boards/{{id}}/{view}"
                        and case["board"] == "My Board" and case["stage"] == "page" and case["alerts"] == [],
                        f"Native Analytics view failed for {edition} {label}")
            else:
                require(case["path"] == "/" and case["stage"] == "modal",
                        f"Native modal failed for {edition} {label}")
                if view == "create-board":
                    require(case["submitted"] is False and case["fields"] == report["fixture"]["form_fields"],
                            f"Create Board used different input or submitted the form: {edition} {label}")
    runner = "scripts/replay_lite_dialog_analytics.js"
    if verify_artifacts:
        require(report["runner"] == runner, "Dialog and Analytics evidence cites a different browser runner")
        script = (root / runner).read_text(encoding="utf-8").rstrip()
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    for edition, run in report["browser"].items():
        fixture = server["editions"][edition]
        terminal, observations = fixture["terminal"], run["observations"]
        require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                and terminal["wheels"].keys() == wheels[edition].keys()
                and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                        for name, item in terminal["wheels"].items())
                and fixture["storage"]["sqlite_quick_check"] == "ok"
                and any(board["name"] == "My Board" for board in fixture["storage"]["boards"]),
                f"Unexpected {edition} Analytics installation or storage")
        require(len(observations["cases"]) == len(pairs) and observed[edition].keys() == pairs.keys()
                and observations["writes"] == observations["server_errors"] == []
                and set(observations["activation_errors"]) <= {"503 /api/v1/boards/{id}/runtime/activate"},
                f"The {edition} dialog and Analytics replay recorded unexpected traffic")
        if verify_artifacts:
            before = read_json(verify_file(root, fixture["before"]))
            after = read_json(verify_file(root, fixture["after"]))
            require(read_json(verify_file(root, fixture["terminal_record"])) == terminal
                    and before["storage"] == after["storage"] == fixture["storage"],
                    f"The {edition} Analytics fixture evidence changed")
            log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, result, code = log.split("\n", 2)
            require(heading == "### Result" and json.loads(result) == observations
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                    and verify_file(root, run["exit"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} dialog and Analytics browser replay changed or failed")
            for wheel in wheels[edition].values():
                verify_file(root, wheel)
    return {"pairs": len(pairs), "identical_pairs": sum(pair["changed_pixels"] == 0 for pair in pairs.values()),
            "rendered_declarations": len(bound), "archived_bindings": len(report["archives"])}


def verify_standalone_editor_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / STANDALONE_EDITOR_CAPTURES)
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    server = report["server"]
    require(report["baseline"] == server["baseline"] == pinned
            and server["original_stores_used"] is False
            and report["lite_source_commit"] == stage["lite_source_commit"] == release["source_commit"]
            and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and server["editions"].keys() == report["browser"].keys() == {"baseline", "lite"},
            "The standalone editor comparison used different source or storage")
    share = declaration_id(ui, ("layout/ShareBoardModal.tsx", "ShareBoardModal"))
    adapter = "frontend/src/adapters/portal/standalone.ts"
    require(report["share"] == {"declaration": share, "adapter": adapter, "value": None}
            and ui[share]["disposition"] == "KEEP", "The standalone Share declaration was changed")
    for commit, has_presets in ((pinned["community"], True), (release["source_commit"], False)):
        exports = git("show", f"{commit}:frontend/src/adapters/portal/index.ts")
        implementation = git("show", f"{commit}:{adapter}")
        header = git("show", f"{commit}:frontend/src/components/layout/Header.tsx")
        app = git("show", f"{commit}:frontend/src/App.tsx")
        require(b"standaloneAdapter as portalAdapter" in exports and b"ShareBoardModal: null" in implementation
                and b"{portalAdapter.ShareBoardModal && (" in header
                and b"currentBoard && portalAdapter.ShareBoardModal && (" in app
                and (b"<PresetListModal " in header) == has_presets,
                f"Standalone Share or Presets wiring changed at {commit}")
        board = git("show", f"{commit}:{COMPONENTS}kanban/KanbanBoard.tsx")
        expanded_column = git("show", f"{commit}:{COMPONENTS}kanban/KanbanColumnPage.tsx")
        require(b"if (activeViewAllStatus === status) {\n                return (\n                  <KanbanColumnPage" in board
                and b"<KanbanColumn\n" in expanded_column and b"onClick={onCollapse}" in expanded_column,
                f"Expanded Kanban no longer renders the witnessed column at {commit}")

    renderers = {
        "guideline-editor": (("guidelines/GuidelineRevisionEditor.tsx", "GuidelineRevisionEditor"),),
        "kanban-expanded": (("kanban/KanbanColumn.tsx", "KanbanColumn"),
                            ("kanban/KanbanColumnPage.tsx", "KanbanColumnPage")),
        "presets": (("permissions/PresetListModal.tsx", "PresetListModal"),),
        "preset-editor": (("permissions/PresetEditorModal.tsx", "PresetEditorModal"),
                          ("permissions/PermissionFlagsEditor.tsx", "PermissionFlagsEditor")),
    }
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    captures = report["captures"]
    require(captures.keys() == {f"{size}-{view}" for size in sizes for view in renderers},
            "A standalone editor capture is missing")
    observed = {edition: {case["label"]: case for case in run["observations"]["cases"]}
                for edition, run in report["browser"].items()}
    linked = {share}
    for label, capture in captures.items():
        size, view = label.split("-", 1)
        viewport = sizes[size]
        declarations = [declaration_id(ui, renderer) for renderer in renderers[view]]
        require(capture["viewport"] == viewport and capture["declarations"] == declarations,
                f"Unexpected standalone viewport or declarations: {label}")
        linked.update(declarations)
        for identity in declarations:
            bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
            require(any(binding.get("source") == "paired_standalone_editors"
                        and binding.get("path_pointer") == f"/captures/{label}/baseline/path" for binding in bindings),
                    f"Missing tagged standalone capture for {identity}: {label}")
        paired = view in {"guideline-editor", "kanban-expanded"}
        require(("lite" in capture) == paired, f"Unexpected Lite capture: {label}")
        for edition in ("baseline", "lite") if paired else ("baseline",):
            image = capture[edition]
            width, height = image["size"]
            case = observed[edition][label]
            require(case["passed"] is True and case["viewport"] == viewport
                    and screenshots[image["path"]] == {"sha256": image["sha256"], "width": width, "height": height},
                    f"Standalone image and browser evidence differ: {edition} {label}")
            if view == "guideline-editor":
                require(case["closedByKeyboard"] is True and case["standaloneShareControls"] == 0
                        and case["canAddMetric"] == int(edition == "baseline"),
                        f"Unexpected guideline editor controls: {edition} {label}")
            if view == "kanban-expanded":
                require(case["collapsedByKeyboard"] is True and case["expandedCount"] == 11
                        and set(case["headings"]) == {f"Fixture task {index:02d}" for index in range(1, 12)},
                        f"The expanded Kanban column lost fixture cards: {edition} {label}")
        if view == "presets":
            for edition in ("baseline", "lite"):
                case = observed[edition][label]
                require(case["passed"] is True and case["viewport"] == viewport and case["share"] == 0
                        and case["presetControls"] == int(edition == "baseline"),
                        f"Unexpected Share or R04 Presets menu controls: {edition} {label}")
    require(linked == {identity for identity, row in entries.items() if STANDALONE_EDITOR_CAPTURES in row["evidence"]},
            "Standalone editor evidence links differ from the reviewed declarations")
    tests = report["presets"]["retained_component_tests"]
    require(tests["passed"] == 28, "The preserved permission components need all 28 tests")
    runner = "scripts/replay_lite_standalone_editors.js"
    if verify_artifacts:
        require(report["runner"] == runner, "Standalone evidence cites a different browser runner")
        script = (root / runner).read_text(encoding="utf-8").rstrip()
        outcomes = observe_junit(verify_file(root, tests["junit"]))
        require(sum(map(len, outcomes.values())) == tests["passed"]
                and all(result == "passed" for values in outcomes.values() for result in values)
                and verify_file(root, tests["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                "The preserved permission component tests changed")
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    for edition, run in report["browser"].items():
        fixture = server["editions"][edition]
        terminal, observations = fixture["terminal"], run["observations"]
        require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                and terminal["wheels"].keys() == wheels[edition].keys()
                and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                        for name, item in terminal["wheels"].items())
                and fixture["storage"]["sqlite_quick_check"] == "ok"
                and fixture["storage"]["domain_counts"]["cards"] == 11,
                f"Unexpected {edition} standalone installation or storage")
        require(observations["domainWritesDuringCapture"] == []
                and set(observations["serverErrors"]) <= {"503 /api/v1/boards/{id}/runtime/activate"},
                f"The {edition} standalone replay recorded unexpected traffic")
        if verify_artifacts:
            require(read_json(verify_file(root, fixture["terminal_record"])) == terminal
                    and read_json(verify_file(root, fixture["after"]))["storage"] == fixture["storage"],
                    f"The {edition} standalone fixture evidence changed")
            log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, result, code = log.split("\n", 2)
            require(heading == "### Result" and json.loads(result) == observations
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                    and verify_file(root, run["exit"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} standalone browser replay changed or failed")
            for wheel in wheels[edition].values():
                verify_file(root, wheel)
    identical = sum(captures[f"{size}-kanban-expanded"]["changed_pixels"] == 0 for size in sizes)
    return {"captures": len(captures), "identical_kanban_pairs": identical,
            "standalone_share_controls": 0, "permission_component_tests": tests["passed"]}


def verify_spec_dialog_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / SPEC_DIALOG_CAPTURES)
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    pinned = {name: baseline[1] for name, baseline in BASELINES.items()}
    server = report["server"]
    require(report["baseline"] == server["baseline"] == pinned
            and report["lite_source_commit"] == stage["lite_source_commit"] == release["source_commit"]
            and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and server["original_stores_used"] is False
            and server["editions"].keys() == report["browser"].keys() == {"baseline", "lite"}
            and not git("diff", "--name-only", release["source_commit"], "--", "src", "frontend", "pyproject.toml", "uv.lock"),
            "The Spec dialog comparison used different packages or storage")
    views = {
        "cancel-spec": ("shared/CancellationReasonDialog.tsx", "CancellationReasonDialog", "Cancellation reason required"),
        "spec-validation": ("specs/SubmitSpecValidationModal.tsx", "SubmitSpecValidationModal", "Conclude planning validation"),
        "excalidraw-import": ("architecture/ExcalidrawImportDialog.tsx", "ExcalidrawImportDialog", "Import Excalidraw"),
    }
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    pairs = report["pairs"]
    require(pairs.keys() == {f"{size}-{view}" for size in sizes for view in views},
            "The Spec dialog comparison omitted a dialog or viewport")
    runner = "scripts/replay_lite_spec_dialogs.js"
    if verify_artifacts:
        require(report["runner"] == runner, "Spec dialogs evidence cites a different browser runner")
        script = (root / runner).read_text(encoding="utf-8").rstrip()
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    observations = {}
    for edition, run in report["browser"].items():
        fixture = server["editions"][edition]
        terminal = fixture["terminal"]
        require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                and terminal["wheels"].keys() == wheels[edition].keys()
                and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                        for name, item in terminal["wheels"].items())
                and fixture["storage"]["sqlite_quick_check"] == "ok"
                and fixture["storage"]["domain_counts"]["specs"] == 2,
                f"Unexpected {edition} Spec dialog installation or storage")
        result = run["observations"]
        status = "approved" if edition == "baseline" else "review"
        spec_readback, validation_readback = result["spec_readback"], result["validation_readback"]
        require(result["fixture"] == {"statuses": {"draft": "draft", "review": status},
                                      "validationSetup": {"status": status}, "specStateUnchanged": True,
                                      "validationsUnchanged": True}
                and spec_readback["before"] == spec_readback["after"]
                and [spec["status"] for spec in spec_readback["after"]] == ["draft", status]
                and validation_readback["before"] == validation_readback["after"]
                and set(result["writes"]) <= {"POST /api/v1/boards/{id}/runtime/activate",
                                              "POST /api/v1/workspace-revisions/query"}
                and set(result["serverErrors"]) <= {"503 /api/v1/boards/{id}/runtime/activate"}
                and len(result["cases"]) == len(pairs),
                f"The {edition} Spec dialog run changed fixture records or transport behavior")
        observations[edition] = {case["label"]: case for case in result["cases"]}
        require(observations[edition].keys() == pairs.keys(), f"The {edition} Spec dialog replay omitted cases")
        if verify_artifacts:
            require(read_json(verify_file(root, fixture["terminal_record"])) == terminal
                    and read_json(verify_file(root, fixture["after"]))["storage"] == fixture["storage"],
                    f"The {edition} Spec dialog fixture evidence changed")
            log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, captured, code = log.split("\n", 2)
            require(heading == "### Result" and json.loads(captured) == result
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                    and verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} Spec dialog replay changed")
            for wheel in wheels[edition].values():
                verify_file(root, wheel)
    linked = set()
    for label, pair in pairs.items():
        size, view = label.split("-", 1)
        module, symbol, title = views[view]
        identity = declaration_id(ui, (module, symbol))
        viewport = sizes[size]
        linked.add(identity)
        require(pair["viewport"] == viewport and pair["declaration"] == identity,
                f"The Spec dialog declaration or viewport differs: {label}")
        bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
        require(any(binding.get("source") == "paired_spec_dialogs"
                    and binding.get("path_pointer") == f"/pairs/{label}/baseline/path" for binding in bindings),
                f"Missing tagged Spec dialog capture: {label}")
        for edition, cases in observations.items():
            case, image = cases[label], pair[edition]
            lite = edition == "lite"
            require(case["passed"] is True and case["title"] == title and case["light"] is True
                    and case["viewport"] == viewport and case["shape"]["contained"] is True and case["childModal"] == lite
                    and screenshots[image["path"]] == {"sha256": image["sha256"], "width": viewport[0],
                                                       "height": viewport[1]},
                    f"The {edition} Spec dialog render differs: {label}")
            if view == "cancel-spec":
                require(case["confirmDisabled"] is True and case["namedReason"] == case["restoredFocus"] == lite,
                        f"The {edition} cancellation control behavior differs: {label}")
            if view == "spec-validation":
                require(case["named"] == lite and case["submitDisabled"] is True
                        and case["readiness"] == "Current edition is ready"
                        and (case["restoredFocus"] or case["restoredParentClose"]) == lite,
                        f"The {edition} validation form did not reach a settled state: {label}")
            if view == "excalidraw-import":
                require(case["jsonEditor"] is True and case["restoredFocus"] == lite
                        and (not lite or case["editorWidth"] >= 240),
                        f"The {edition} Excalidraw editor differs: {label}")
    require(linked == {identity for identity, row in entries.items() if SPEC_DIALOG_CAPTURES in row["evidence"]},
            "Spec dialog evidence links differ from the reviewed declarations")
    return {"pairs": len(pairs), "rendered_declarations": len(linked), "settled_validation_pairs": len(sizes)}


def verify_guideline_impact_keyboard(root, replay, catalog, identity):
    require(replay["decision"] == "UNDECIDED_BLOCKING" and replay["editions"].keys() == {"tagged", "lite"},
            "The Guideline impact keyboard issue is missing its paired decision")
    writer = read_json(root / "inventory/r5-retained-writer-adapter-verification.json")["current_installed_pair"]
    verify_file(root, replay["fixture_runner"])
    expected_sizes = {"desktop": [1440, 960], "mobile": [390, 844]}
    views = {item["view"]: item for item in catalog["additional_captures"][identity]}
    browser_cases = []
    for edition, proof in replay["editions"].items():
        installation = writer["editions"][edition]["artifacts"]["installed.json"]
        artifacts = {name: verify_file(root, item) for name, item in proof["artifacts"].items()}
        require(artifacts["installed.json"].read_bytes() == verify_file(root, installation).read_bytes()
                and all(artifacts[f"{step}.exit"].read_text().strip() == "0" for step in ("server", "browser")),
                f"The {edition} Guideline browser did not finish on the qualified installation")
        heading, line, code = artifacts["browser.log"].read_text(encoding="utf-8").split("\n", 2)
        script = artifacts["browser.js"].read_text(encoding="utf-8").rstrip()
        observed = json.loads(line)
        storage = read_json(artifacts["observed.json"])
        require(heading == "### Result" and script in code and observed["edition"] == storage["edition"] == edition
                and storage["original_stores_used"] is False and storage["sqlite_integrity"] == "ok"
                and {case["device"]: [case["width"], case["height"]] for case in observed["cases"]} == expected_sizes
                and len(observed["cases"]) == len(expected_sizes) and proof["screenshots"].keys() == expected_sizes.keys(),
                f"Unexpected {edition} Guideline browser output or fixtures")
        for case in observed["cases"]:
            device = case["device"]
            fixture = storage["cases"][device]
            first, second = case["first"], case["second"]
            require(case["title"] == fixture["title"] and case["board"] == fixture["board"]
                    and case["guideline"] == fixture["guideline"] and first["revision"] == second["revision"] == fixture["revision"]
                    and first["status"] == second["status"] == 201 and first["noBinding"] and second["noBinding"]
                    and case["firstBound"] == case["boundAfterEscape"] == []
                    and case["modal"] == {"child": "true", "parent": "true"} and case["parentAfterEscape"] == "true"
                    and case["wrappedBack"] and case["wrappedForward"]
                    and case["adopted"] == {"status": 200, "receipt": second["id"]}
                    and case["after"] == [{"id": fixture["guideline"], "binding": fixture["binding"]["revision"],
                                           "revision": fixture["revision"], "enforcement": fixture["binding"]["enforcement"]}],
                    f"The {edition} {device} Guideline keyboard replay changed preview or adoption behavior")
            image = proof["screenshots"][device]
            png = verify_file(root, image).read_bytes()[:24]
            require(png.startswith(b"\x89PNG\r\n\x1a\n") and list(unpack(">II", png[16:24])) == expected_sizes[device],
                    f"Wrong {edition} {device} Guideline preview viewport")
            if edition == "tagged":
                view = views[f"{device}-guideline-impact-preview"]
                anchor = f"/keyboard_impact/editions/tagged/screenshots/{device}"
                require(view["path"] == image["path"] and view["path_pointer"] == anchor + "/path"
                        and view["sha256_pointer"] == anchor + "/sha256", "Missing tagged Guideline preview catalog link")
            recovery, = case["recovery"]
            resumed = "guideline-impact-add-metrics" if edition == "tagged" else "guideline-impact-preview"
            require(case["openingTrail"] == [{"label": "Close guideline configuration", "testId": None,
                                               "owner": "guideline-impact-title"}]
                    and case["initial"]["tag"] == "BODY" and case["initial"]["owner"] is None
                    and case["focusContained"] is False and case["recoveredWithTab"] is True
                    and recovery["testId"] == resumed and recovery["owner"] == "guideline-impact-title"
                    and case["escapeRestoredLauncher"] is (edition == "lite")
                    and case["reachedLauncherWithTab"] and case["keyboardReachedAdoptionDialog"]
                    and len(case["escapeRecovery"]) == ({"desktop": 11, "mobile": 7}[device] if edition == "tagged" else 0),
                    f"Unexpected {edition} {device} Guideline keyboard focus sequence")
            browser_cases.append(case)
    lost_focus = [case for case in browser_cases if not case["focusContained"]]
    require(lost_focus and all(case["initial"]["tag"] == "BODY" and case["recovery"] for case in lost_focus),
            "Missing the inherited Guideline impact opening focus observation")
    return {"viewports": len(browser_cases), "lost_opening_focus": len(lost_focus),
            "first_tab_outside": sum(case["recovery"][0]["owner"] != "guideline-impact-title" for case in lost_focus),
            "escape_restored_launcher": sum(case["escapeRestoredLauncher"] for case in browser_cases),
            "keyboard_adoptions": sum(case["keyboardReachedAdoptionDialog"] for case in browser_cases)}


def verify_terms_and_guideline_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / TERMS_GUIDELINE_CAPTURES)
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    current = release["source_commit"]
    require(report["baseline"] == pinned and report["lite_source_commit"] == current
            and stage["lite_source_commit"] == current and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and not git("diff", "--name-only", current, "--", "src", "frontend", "pyproject.toml", "uv.lock"),
            "The Terms and guideline comparison does not use the qualified Lite source")
    terms_source = "frontend/src/constants/terms.ts"
    guideline_source = COMPONENTS + "guidelines/GuidelineImpactDialog.tsx"
    require(git("show", f"{pinned['community']}:{terms_source}") == git("show", f"{current}:{terms_source}")
            and b"Add semantic metrics" in git("show", f"{pinned['community']}:{guideline_source}")
            and b"Add semantic metrics" not in git("show", f"{current}:{guideline_source}"),
            "Terms text or the scoped A1-13 control differs")
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    terms = ("onboarding/TermsAcceptanceModal.tsx", "TermsAcceptanceModal")
    guideline = ("guidelines/GuidelineImpactDialog.tsx", "GuidelineImpactDialog")
    views = {"terms-initial": terms, "terms-end": terms, "guideline-configuration": guideline}
    require(report["sessions"].keys() == {"terms", "guideline"}
            and report["pairs"].keys() == {f"{size}-{view}" for size in sizes for view in views},
            "Terms and guideline comparisons require both states and viewports")
    flags = {"pre_accepted": False, "source": None, "record": None, "current_version": "0.2.0",
             "current_hash": "tos-2026-04-29-elv2-addendum-trademark-cla-cr2026"}
    activation = "POST /api/v1/boards/{id}/runtime/activate"
    runner = "scripts/replay_lite_terms_guideline.js"
    if verify_artifacts:
        require(report["runner"] == runner, "Terms and Guideline evidence cites a different browser runner")
        script = (root / runner).read_text(encoding="utf-8").rstrip()
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    editions = {"baseline", "lite"}
    for group, session in report["sessions"].items():
        server = session["server"]
        require(server["baseline"] == pinned and server["original_stores_used"] is False
                and server["editions"].keys() == session["browser"].keys() == editions,
                f"The {group} comparison used unexpected packages or stores")
        for edition, run in session["browser"].items():
            fixture = server["editions"][edition]
            terminal = fixture["terminal"]
            require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                    and terminal["wheels"].keys() == wheels[edition].keys()
                    and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                            for name, item in terminal["wheels"].items())
                    and fixture["storage"]["sqlite_quick_check"] == "ok",
                    f"Unexpected {edition} {group} installation or storage")
            result = run["observations"]
            require(result["group"] == group and len(result["cases"]) == len(sizes)
                    and {case["size"]: case["viewport"] for case in result["cases"]} == sizes,
                    f"Unexpected {edition} {group} viewports")
            if group == "terms":
                require(result["before"] == result["after"] == flags and set(result["writes"]) <= {activation}
                        and terminal["persisted_acceptance_files"] == 0 and result["serverErrors"] == [],
                        f"A test unexpectedly accepted Terms in {edition}")
                for case in result["cases"]:
                    require(case["disabledInitially"] is True and case["enabledAfterScroll"] is True
                            and case["atEnd"] is True and case["escapeDismissed"] is False
                            and case["savedAcceptance"] is None and case["version"] == flags["current_version"]
                            and case["initialFocus"] == (edition == "lite")
                            and case["role"] == ("region" if edition == "lite" else None),
                            f"The Terms scroll gate or keyboard entry differs in {edition}")
            else:
                matches = [row for row in result["adoptedAfter"] if row["guideline"]["title"] == "Delivery records"]
                require(result["adoptedRowsUnchanged"] is True and result["adoptedBefore"] == result["adoptedAfter"]
                        and len(matches) == 1 and set(result["actions"]) <= {activation}
                        and set(result["serverErrors"]) <= {"503 /api/v1/boards/{id}/runtime/activate"},
                        f"The guideline preview changed the binding or transport in {edition}")
                for case in result["cases"]:
                    require(case["passed"] is True and case["modal"] is True and case["closedByKeyboard"] is True
                            and case["adopted"] == case["latest"] == "v1.0.0"
                            and case["applyDisabled"] is True and case["advisoryDisabled"] is True
                            and case["noChanges"].startswith("This guideline is already configured")
                            and case["previewVisible"] is False,
                            f"The adopted context-only guideline did not settle in {edition}")
            if verify_artifacts:
                require(read_json(verify_file(root, fixture["terminal_record"])) == terminal
                        and read_json(verify_file(root, fixture["after"]))["storage"] == fixture["storage"],
                        f"The {edition} {group} fixture evidence changed")
                log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
                heading, observed, code = log.split("\n", 2)
                require(heading == "### Result" and json.loads(observed) == result
                        and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                        and verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                        f"The recorded {group} replay changed in {edition}")
                for wheel in wheels[edition].values():
                    verify_file(root, wheel)

    linked = set()
    for label, pair in report["pairs"].items():
        size, view = label.split("-", 1)
        viewport = sizes[size]
        identity = declaration_id(ui, views[view])
        linked.add(identity)
        require(pair["viewport"] == viewport and pair["declaration"] == identity,
                f"Wrong declaration or viewport for {label}")
        bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
        require(any(item.get("source") == "paired_terms_guideline_configuration"
                    and item.get("path_pointer") == f"/pairs/{label}/baseline/path" for item in bindings),
                f"Missing tagged capture for {label}")
        for edition in ("baseline", "lite"):
            image = pair[edition]
            width, height = image["size"]
            require((image["size"] == viewport if views[view] == terms else width <= viewport[0] and height <= viewport[1])
                    and screenshots[image["path"]] == {"sha256": image["sha256"], "width": width, "height": height},
                    f"The {edition} image index differs for {label}")
    require(linked == {identity for identity, row in entries.items() if TERMS_GUIDELINE_CAPTURES in row["evidence"]},
            "Terms or guideline evidence links differ from the reviewed declarations")
    keyboard = verify_guideline_impact_keyboard(root, report["keyboard_impact"], catalog, declaration_id(ui, guideline))
    return {"pairs": len(report["pairs"]), "terms_states": 2, "guideline_viewports": len(sizes),
            "guideline_impact_keyboard": keyboard}


def verify_node_detail_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / NODE_DETAIL_CAPTURES)
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    stage = read_json(root / "inventory/r5-stage-creation-visual-pair.json")
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    current = release["source_commit"]
    require(report["baseline"] == pinned and report["lite_source_commit"] == current
            and stage["lite_source_commit"] == current and stage["lite_wheel"]["sha256"] == release["wheel"]["sha256"]
            and not git("diff", "--name-only", current, "--", "src", "frontend", "pyproject.toml", "uv.lock"),
            "The node modal comparison used a different revision")
    for commit in (pinned["community"], current):
        discovery = git("show", f"{commit}:{COMPONENTS}knowledge/GlobalSearchView.tsx")
        renderer = git("show", f"{commit}:{COMPONENTS}modals/ModalStackRenderer.tsx")
        detail = git("show", f"{commit}:{COMPONENTS}knowledge/NodeDetailPanel.tsx")
        modal_source = git("show", f"{commit}:{COMPONENTS}knowledge/NodeDetailModal.tsx")
        require(b"pushModal({ type: 'kg_node', id: result.id, boardId: result.board_id })" in discovery
                and b"<NodeDetailModal" in renderer and b"<NodeSourceLink node={node} boardId={boardId} />" in detail
                and b"<ScopedNodeDetail" in modal_source and b'aria-label="Node detail"' in modal_source,
                f"Search no longer reaches the witnessed node modal and source link at {commit}")
    modal = declaration_id(ui, ("knowledge/NodeDetailModal.tsx", "NodeDetailModal"))
    scoped = declaration_id(ui, ("knowledge/NodeDetailModal.tsx", "ScopedNodeDetail"))
    source = declaration_id(ui, ("knowledge/NodeSourceLink.tsx", "NodeSourceLink"))
    require(report["declaration"] == modal and report["scoped_declaration"] == scoped
            and report["source_declaration"] == source
            and {identity for identity, row in entries.items() if NODE_DETAIL_CAPTURES in row["evidence"]}
            == {modal, scoped, source}, "The node captures have missing or unrelated declaration links")
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    states = {"node-detail-modal", "node-detail-source"}
    require(report["pairs"].keys() == {f"{size}-{state}" for size in sizes for state in states},
            "A node modal or resolved source capture is missing")
    server = report["server"]
    require(server["baseline"] == pinned and server["original_stores_used"] is False
            and server["editions"].keys() == report["browser"].keys() == {"baseline", "lite"},
            "The node detail replay used different installations or stores")
    runner = "scripts/replay_lite_discovery_node.js"
    if verify_artifacts:
        require(report["runner"] == runner, "Node detail evidence cites a different browser runner")
        script = (root / runner).read_text(encoding="utf-8").rstrip()
    wheels = {"baseline": stage["tagged_wheels"], "lite": {"lite": stage["lite_wheel"]}}
    for edition, run in report["browser"].items():
        fixture = server["editions"][edition]
        terminal = fixture["terminal"]
        require(terminal["edition"] == edition and terminal["original_stores_used"] is False
                and terminal["wheels"].keys() == wheels[edition].keys()
                and all({key: item[key] for key in ("path", "sha256")} == wheels[edition][name] and item["members"] > 0
                        for name, item in terminal["wheels"].items())
                and fixture["storage"]["sqlite_quick_check"] == "ok",
                f"Unexpected {edition} node detail installation or storage")
        result = run["observations"]
        require(result["graphFixture"] == "global-search:Retained Bug" and result["states"].keys() == states
                and set(result["activity"]) <= {"POST /api/v1/boards/{id}/runtime/activate"},
                f"Unexpected {edition} discovery fixture or activity")
        for state, cases in result["states"].items():
            resolved = state == "node-detail-source"
            require(len(cases) == len(sizes) and {case["size"]: case["viewport"] for case in cases} == sizes,
                    f"Unexpected {edition} graph fixture traffic for {state}")
            for case in cases:
                require(case["passed"] is True and case["modal"] is True and case["closedByEscape"] is True
                        and case["searchRemains"] is True and case["queryPreserved"] is True and case["source"] == "global-search"
                        and case["reads"] == ["graph", "search", "node", "source"]
                        and case["openedBy"] == ("keyboard" if edition == "lite" else "pointer")
                        and case["node"] == case["panelHeading"] == "Retained Bug"
                        and (not resolved or (case["resolvedSource"] == "Fixture bug report" and case["recordedVersion"] == 7)),
                        f"The {edition} node detail dialog did not complete {state}")
                label = f"{case['size']}-{state}"
                pair = report["pairs"][label]
                image = pair[edition]
                width, height = image["size"]
                require(pair["viewport"] == case["viewport"] and 0 < width <= pair["viewport"][0]
                        and 0 < height <= pair["viewport"][1]
                        and screenshots[image["path"]] == {"sha256": image["sha256"], "width": width, "height": height},
                        f"The {edition} node image differs: {label}")
                for identity in (modal, scoped, source) if resolved else (modal, scoped):
                    bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
                    require(any(item.get("source") == "paired_installed_node_detail"
                                and item.get("path_pointer") == f"/pairs/{label}/baseline/path" for item in bindings),
                            f"Missing tagged node detail binding: {label}")
        if verify_artifacts:
            require(read_json(verify_file(root, fixture["terminal_record"])) == terminal
                    and read_json(verify_file(root, fixture["before"]))["storage"]
                    == read_json(verify_file(root, fixture["after"]))["storage"] == fixture["storage"],
                    f"The {edition} node detail fixture evidence changed")
            log = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, observed, code = log.split("\n", 2)
            require(heading == "### Result" and json.loads(observed) == result
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script}\n)(page);\n```\n")
                    and verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} node detail observations changed")
            for wheel in wheels[edition].values():
                verify_file(root, wheel)
    return {"pairs": len(report["pairs"]), "viewports": len(sizes), "resolved_source_pairs": len(sizes)}


def verify_spec_editor_saves(root, replay, sizes, source_commit):
    require(replay["lite_source_commit"] == source_commit and replay["editions"].keys() == {"baseline", "lite"},
            "The Spec save replay uses a different revision or omits an installed edition")
    verify_file(root, replay["restart_runner"])
    for edition, run in replay["editions"].items():
        files = {name: verify_file(root, proof) for name, proof in run.items()}
        heading, result, code = files["browser_log"].read_text(encoding="utf-8-sig").split("\n", 2)
        script = files["browser_runner"].read_text(encoding="utf-8").rstrip()
        records = read_json(files["browser_records"])
        ready = read_json(files["ready"])
        restart = read_json(files["restart"])
        require(heading == "### Result" and json.loads(result) == records
                and code.startswith(f"### Ran Playwright code\n```js\nawait ({script})(page);\n```\n")
                and all(files[name].read_text().strip() == "0" for name in ("browser_terminal", "controller_terminal"))
                and ready["original_stores_used"] is False and ready["origin"].startswith("http://127.0.0.1:")
                and restart == {"original_stores_used": False, "integrity": "ok",
                                "cases": {device: record["state"] for device, record in records.items()}}
                and records.keys() == sizes.keys(),
                f"The {edition} Spec save and restart evidence changed")
        for device, record in records.items():
            spec_id = record["spec_id"]
            scenario_id = f"ts_note_{device}"
            versions = record["versions"]
            state = record["state"]
            decision, scenario = record["writes"]
            board_path, spec_path = scenario["path"].split(f"/specs/{spec_id}", 1)
            decision_body = decision["body"]
            require(record["viewport"] == sizes[device] and versions == [1, 2, 3]
                    and decision["path"] == f"/api/v1/specs/{spec_id}/structured-entities/decision"
                    and (decision["method"], decision["status"]) == ("POST", 200)
                    and decision_body["expected_spec_version"] == 1
                    and all(decision_body["payload"][key] == value for key, value in state["decision"].items())
                    and board_path.startswith("/api/v1/boards/") and spec_path == f"/scenarios/{scenario_id}/verification-method"
                    and (scenario["method"], scenario["status"], scenario["body"]) ==
                        ("PATCH", 200, {"verification_method": "inspection", "expected_spec_version": 2})
                    and state == {
                        "status": "draft", "version": 3,
                        "decision": {"title": "Keep the note available by identifier", "status": "active",
                                     "verification": {"obligation_refs": ["fr:fr_retrieve"], "inspection": {
                                         "condition": "The saved note is available after reopening.",
                                         "scope_refs": [{"kind": "spec", "id": spec_id}]}}},
                        "scenario": {"id": scenario_id, "verification_method": "inspection", "status": "draft"},
                    },
                    f"The {edition} {device} Spec save changed the version, decision, or scenario")
    return {edition: len(sizes) for edition in replay["editions"]}


def verify_spec_editor_captures(root, ui, catalog, screenshots, entries, *, verify_artifacts):
    report = read_json(root / SPEC_EDITOR_CAPTURES)
    release = read_json(root / "inventory/r5-scope-progress-pagination-keyboard.json")
    pinned = {edition: baseline[1] for edition, baseline in BASELINES.items()}
    current = release["source_commit"]
    server = report["server"]
    require(report["baseline"] == server["baseline"] == pinned and report["lite_source_commit"] == current
            and server["original_stores_used"] is False and server["source_fixture_db_hashes_unchanged"] > 0
            and server["editions"]["lite"]["wheels"] == [release["wheel"]]
            and not git("diff", "--name-only", current, "--", "src", "frontend", "pyproject.toml", "uv.lock"),
            "The Spec editor comparison used a different package or store")
    views = {
        "decision-verification": ("specs/DecisionVerificationEditor.tsx", "DecisionVerificationEditor"),
        "scenario-method": ("specs/ScenarioVerificationMethodEditor.tsx", "ScenarioVerificationMethodEditor"),
    }
    for path, _ in views.values():
        require(git("show", f"{pinned['community']}:{COMPONENTS}{path}") == git("show", f"{current}:{COMPONENTS}{path}"),
                f"The retained editor source changed: {path}")
    sizes = {"desktop": [1440, 900], "mobile": [390, 844]}
    expected = {f"{size}-{view}" for size in sizes for view in views}
    require(report["pairs"].keys() == expected and report["browser"].keys() == {"baseline", "lite"},
            "A Spec editor comparison is missing")
    linked = {declaration_id(ui, renderer) for renderer in views.values()}
    require(linked == {identity for identity, row in entries.items() if SPEC_EDITOR_CAPTURES in row["evidence"]},
            "Spec editor evidence links differ from the reviewed declarations")
    for edition, run in report["browser"].items():
        result = run["observations"]
        require(result["fixture"] == {"status": "draft", "storedUnchanged": True, "savedMethod": None, "decisionCount": 0}
                and set(result["actions"]) <= {"POST /api/v1/boards/{id}/runtime/activate",
                                               "POST /api/v1/workspace-revisions/query"}
                and set(result["serverErrors"]) <= {"503 /api/v1/boards/{id}/runtime/activate"}
                and len(result["cases"]) == len(expected)
                and {f"{case['size']}-{case['view']}" for case in result["cases"]} == expected,
                f"The {edition} Spec editor run changed the fixture or omitted a view")
        for case in result["cases"]:
            size, view = case["size"], case["view"]
            label = f"{size}-{view}"
            pair = report["pairs"][label]
            identity = declaration_id(ui, views[view])
            image = pair[edition]
            width, height = image["size"]
            require(case["passed"] is True and pair["declaration"] == identity
                    and pair["viewport"] == case["viewport"] == sizes[size]
                    and 0 < width <= sizes[size][0] and 0 < height <= sizes[size][1]
                    and screenshots[image["path"]] == {"sha256": image["sha256"], "width": width, "height": height},
                    f"The {edition} Spec editor capture differs: {label}")
            if view == "decision-verification":
                require(case["obligation"] == "fr:fr_retrieve" and case["scope"] == "__spec"
                        and case["condition"] == "The saved note is available after reopening."
                        and case["draftDiscarded"] is True and pair["changed_pixels"] == 0
                        and pair["baseline"]["sha256"] == pair["lite"]["sha256"],
                        f"The {edition} decision draft comparison differs: {label}")
            else:
                require(case["previous"] == "" and case["selected"] == "inspection" and case["saveEnabled"] is True
                        and case["choices"] == ["", "automated_test", "static_analysis", "inspection", "demonstration"],
                        f"The {edition} scenario method editor differs: {label}")
            bindings = [catalog["entries"][identity], *catalog["additional_captures"].get(identity, ())]
            require(any(binding.get("source") == "paired_spec_verification_editors"
                        and binding.get("path_pointer") == f"/pairs/{label}/baseline/path" for binding in bindings),
                    f"Missing tagged Spec editor binding: {label}")
        if verify_artifacts:
            transcript = verify_file(root, run["log"]).read_text(encoding="utf-8-sig")
            heading, raw, code = transcript.split("\n", 2)
            script = verify_file(root, run["runner"]).read_text(encoding="utf-8").rstrip()
            require(heading == "### Result" and json.loads(raw) == result
                    and code.startswith(f"### Ran Playwright code\n```js\nawait ({script})(page);\n```\n")
                    and verify_file(root, run["terminal"]).read_text(encoding="utf-8-sig").strip() == "0",
                    f"The {edition} Spec editor observations changed")
    summary = {"pairs": len(expected), "identical_decision_pairs": len(sizes), "retained_editors": len(linked)}
    if verify_artifacts:
        require(read_json(verify_file(root, report["server_evidence"])) == server, "Spec editor server evidence changed")
        summary["saved_and_reopened_specs"] = verify_spec_editor_saves(root, report["installed_save_and_restart"], sizes, current)
    return summary


def verify_rendered_baseline(root, ui, catalog, entries):
    report = read_json(root / REPORT)
    pinned = BASELINES["community"][1]
    require(report["baseline_community"] == pinned, "Rendered views used the wrong Community revision")
    recorded = read_json(root / VISUAL_COMPARISON)
    require(recorded["baseline"]["community"] == pinned, "Populated view comparison used the wrong revision")
    compared = recorded["populated_native_views"]["pairs"]
    require(compared.keys() == {"light", "dark"}, "Populated comparisons are missing a theme")
    total_pairs = 0
    stats = {}
    eligible = {declaration_id(ui, component) for view in POPULATED_VIEWS for component in populated_components(view)}
    bindings = {identity: {entry["path"]: entry for entry in
                           (catalog["entries"][identity], *catalog["additional_captures"].get(identity, []))}
                for identity in eligible}
    for theme, pairs in compared.items():
        expected = {f"{width}-{view}.png" for width in ("desktop", "mobile") for view in POPULATED_VIEWS}
        require(pairs.keys() == expected, f"The populated {theme} comparison is incomplete")
        for width in ("desktop", "mobile"):
            counts = stats.setdefault(theme, {}).setdefault(width, {"pairs": 0, "identical": 0})
            for view in POPULATED_VIEWS:
                name = f"{width}-{view}.png"
                pair = pairs[name]
                capture = pair["baseline"]["path"]
                pointer = f"/populated_native_views/pairs/{theme}/{name}/baseline"
                for component in populated_components(view):
                    identity = declaration_id(ui, component)
                    entry = bindings[identity].get(capture, {})
                    require(entry.get("source") == "installed_comparison"
                            and entry.get("path_pointer") == f"{pointer}/path"
                            and entry.get("sha256_pointer") == f"{pointer}/sha256",
                            f"Missing {width} {theme} capture of {identity}")
                for edition in ("baseline", "lite"):
                    proof = pair[edition]
                    require(sha256((root / proof["path"]).read_bytes()).hexdigest() == proof["sha256"],
                            f"Changed populated screenshot for {edition} {theme} {name}")
                counts["pairs"] += 1
                counts["identical"] += int(pair["pixels_changed"] == 0)
                total_pairs += 1
    require(stats == report["populated_pixel_replay"], "Populated screenshots differ from the RGB replay")

    provenance = report["code_evidence"]
    original = provenance["capture_commit"]
    native = read_json(root / CODE_EVIDENCE)
    historical = git("show", f"{original}:{CODE_EVIDENCE}")
    require(native == json.loads(historical)
            and native["baseline"]["community"] == pinned and native["browser"]["baseline_passed"] == 1
            and native["browser"]["lite_passed"] == 1, "Invalid Code Evidence screenshot provenance")
    folder = PurePosixPath(native["browser"]["screenshots"])
    for edition in ("baseline", "candidate"):
        files = provenance["screenshots"][edition]
        require(files.keys() == set(CODE_VIEWS.values()), "Code Evidence screenshot pair is incomplete")
        for name, proof in files.items():
            path = (folder / edition / name).as_posix()
            require(proof["path"] == path and sha256((root / path).read_bytes()).hexdigest() == proof["sha256"]
                    and sha256(git("show", f"{original}:{path}")).hexdigest() == proof["sha256"],
                    f"Changed historical screenshot {path}")
    for (module, symbol), name in CODE_VIEWS.items():
        identity = declaration_id(ui, (f"code-traceability/{module}", symbol))
        require(catalog["entries"][identity]["path"] == provenance["screenshots"]["baseline"][name]["path"],
                f"The tagged Code Evidence capture is missing from {identity}")
        eligible.add(identity)
    require(eligible == {identity for identity, row in entries.items() if REPORT in row["evidence"]},
            "The capture report is linked outside the reviewed declarations or has missing inventory links")
    return {"populated_pairs": total_pairs, "rendered_declarations": len(eligible),
            "code_evidence_pairs": len(set(CODE_VIEWS.values())),
            "overview": verify_rendered_overview(root, ui, catalog, entries, recorded)}


def verify_rendered_overview(root, ui, catalog, entries, recorded):
    report = read_json(root / OVERVIEW_REPORT)
    pinned = BASELINES["community"][1]
    require(report["baseline_community"] == recorded["baseline"]["community"] == pinned
            and report["capture_candidate"] == recorded["candidate"]
            and report["comparison"] == VISUAL_COMPARISON,
            "Overview evidence used an unexpected comparison or revision")
    pairs = recorded["pairs"]
    require(set(pairs) == {"light", "dark"}, "Overview comparison is missing a theme")
    identities = {name: [declaration_id(ui, component) for component in renderers]
                  for name, renderers in OVERVIEW_VIEWS.items()}
    require(report["renderers"] == identities, "Overview declarations differ from the tagged renderer review")
    bindings = {identity: {capture["path"]: capture for capture in
                           (catalog["entries"][identity], *catalog["additional_captures"].get(identity, []))}
                for identity in {key for group in identities.values() for key in group}}
    summary = {}
    path_count = 0
    for theme, by_name in pairs.items():
        require(set(by_name) == {f"{viewport}-{name}.png" for viewport in ("desktop", "mobile") for name in identities},
                f"Overview comparison is missing a viewport capture in {theme}")
        summary[theme] = {}
        for viewport in ("desktop", "mobile"):
            stats = {"pairs": 0, "identical": 0}
            for name, renderers in identities.items():
                capture = f"{viewport}-{name}.png"
                pair = by_name[capture]
                pointer = f"/pairs/{theme}/{capture}/baseline"
                path = pair["baseline"]["path"]
                for identity in renderers:
                    binding = bindings[identity].get(path, {})
                    require(binding.get("source") == "installed_comparison"
                            and binding.get("path_pointer") == f"{pointer}/path"
                            and binding.get("sha256_pointer") == f"{pointer}/sha256",
                            f"Missing {viewport} {theme} overview capture for {identity}")
                    path_count += 1
                for edition in ("baseline", "lite"):
                    proof = pair[edition]
                    require(sha256((root / proof["path"]).read_bytes()).hexdigest() == proof["sha256"],
                            f"Changed {edition} overview screenshot for {theme} {capture}")
                stats["pairs"] += 1
                stats["identical"] += int(pair["pixels_changed"] == 0)
            summary[theme][viewport] = stats
    require(summary == report["pixel_replay"], "The overview screenshot summary differs from the RGB replay")
    require(set(bindings) == {identity for identity, row in entries.items() if OVERVIEW_REPORT in row["evidence"]},
            "Overview capture evidence has missing or unrelated declaration links")
    return {"pairs": sum(row["pairs"] for theme in summary.values() for row in theme.values()),
            "identical_pairs": sum(row["identical"] for theme in summary.values() for row in theme.values()),
            "rendered_declarations": len(bindings), "declaration_capture_links": path_count}
