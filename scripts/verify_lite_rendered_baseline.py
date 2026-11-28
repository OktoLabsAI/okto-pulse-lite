"""Verify the declaration bindings for reviewed tagged UI captures."""

from hashlib import sha256
import json
from pathlib import PurePosixPath

from lite_baseline_inventory import BASELINES, git
from verify_lite_standard_followups import require
from verify_lite_standard_qualification import read_json


REPORT = "inventory/r5-rendered-capture-coverage.json"
OVERVIEW_REPORT = "inventory/r5-overview-capture-coverage.json"
VISUAL_COMPARISON = "inventory/r5-installed-visual-comparison.json"
CODE_EVIDENCE = "inventory/r5-code-evidence-verification.json"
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
