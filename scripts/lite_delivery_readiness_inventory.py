"""Review pinned Delivery Readiness declarations and bounded Lite changes."""

import ast
from hashlib import sha256
import json

from audit_lite_declarations import source_declarations
from lite_baseline_inventory import BASELINES, git
from lite_gate_review_tests import verify_gate_review_tests
from verify_lite_file_delta import destination


REPORT = "inventory/r5-delivery-readiness-candidate-review.json"
CORE_MODEL = "src/okto_pulse/core/models/delivery_readiness.py"
CORE_PORT = "src/okto_pulse/core/ports/delivery_readiness.py"
CORE_SERVICE = "src/okto_pulse/core/services/delivery_readiness.py"
CORE_PERSISTENCE = "src/okto_pulse/core/services/persisted_delivery_readiness.py"
CURSOR = "src/okto_pulse/community/adapters/delivery_readiness_cursor.py"
READER = "src/okto_pulse/community/adapters/sqlalchemy_delivery_readiness.py"
STORE = "src/okto_pulse/community/adapters/sqlalchemy_persisted_readiness.py"

MODULES = {
    "core": (CORE_MODEL, CORE_PORT, CORE_SERVICE, CORE_PERSISTENCE),
    "community": (CURSOR, READER, STORE),
}
ROLES = {
    CORE_MODEL: {
        "scope_and_snapshot": (
            "ReadinessScope.card_scope", "ReadinessReadQuery.detail_requires_snapshot",
            "DeliveryReadinessContext.utc_time", "DeliveryReadinessBoardSummary.one_snapshot",
            "DeliveryReadiness.coherent_snapshot",
        ),
        "projection_validation": (
            "DeliveryGate.effective_exceptions", "ReadinessPinpoint.factual_location",
            "ReadinessFact.contribution_source_is_complete", "ReadinessAction.action_surface",
            "ReadinessIssue.truthful_summary", "ReadinessRelation.edge_shape",
            "ReadinessDetailEntry.closed_entry_shape",
        ),
        "page_validation": ("ReadinessPage.cursor_matches_page", "DeliveryReadinessDetail.entry_page"),
    },
    CORE_PORT: {
        "read_authority": (
            "resolve_readiness_access", "ReadinessReadError.__init__", "ReadinessAccessDenied.__init__",
            "ReadinessAccess.allows", "ReadinessAccess.require",
        ),
        "read_port": ("ReadinessClock.now", "DeliveryReadinessReadPort.load"),
        "cursor_port": (
            "DeliveryReadinessCursorPort.encode_summary", "DeliveryReadinessCursorPort.decode_summary",
            "DeliveryReadinessCursorPort.encode", "DeliveryReadinessCursorPort.decode",
        ),
    },
    CORE_SERVICE: {
        "read_orchestration": (
            "DeliveryReadinessService.__init__", "DeliveryReadinessService.delivery_summary",
            "DeliveryReadinessService.read_persisted", "DeliveryReadinessService.board_summary_persisted",
            "DeliveryReadinessService.read_persisted_detail", "DeliveryReadinessService.read",
            "DeliveryReadinessService.board_summary",
        ),
        "requeue": ("DeliveryReadinessService.requeue_terminal",),
        "native_evaluation": (
            "EvaluatedDeliveryReadiness.__init__", "EvaluatedDeliveryReadiness._unavailable",
            "EvaluatedDeliveryReadiness.assessment", "EvaluatedDeliveryReadiness.diagnostics",
            "EvaluatedDeliveryReadiness._native_lifecycle", "EvaluatedDeliveryReadiness.context",
        ),
        "paging": (
            "PreparedDeliveryReadiness.__init__", "PreparedDeliveryReadiness._binding",
            "PreparedDeliveryReadiness._page", "PreparedDeliveryReadiness._fit",
            "PreparedDeliveryReadiness.page", "PreparedDeliveryReadiness._detail_entries",
            "PreparedDeliveryReadiness._detail_page", "serialize_readiness_response",
        ),
    },
    CORE_PERSISTENCE: {
        "generation_manifest": ("readiness_manifest_digest", "readiness_manifest_digest_stored"),
        "generation_build": ("build_readiness_generation",),
    },
    CURSOR: {
        "cursor_configuration": (
            "CommunityReadinessCursorCodec.__init__", "CommunityReadinessCursorCodec.from_settings",
        ),
        "cursor_binding": (
            "CommunityReadinessCursorCodec._binding", "CommunityReadinessCursorCodec._signed_payload",
            "CommunityReadinessCursorCodec._summary_binding", "CommunityReadinessCursorCodec.peek_detail_generation",
        ),
        "cursor_encoding": (
            "CommunityReadinessCursorCodec.encode", "CommunityReadinessCursorCodec.decode",
            "CommunityReadinessCursorCodec.encode_summary", "CommunityReadinessCursorCodec.decode_summary",
            "CommunityReadinessCursorCodec.encode_projection", "CommunityReadinessCursorCodec.decode_projection",
        ),
    },
    READER: {
        "read_authority": (
            "_resolve_readiness_policy", "CommunityDeliveryReadinessReader._access",
            "CommunityDeliveryReadinessReader._access_persisted",
        ),
        "relational_read": (
            "CommunityReadinessClock.now", "CommunityDeliveryReadinessReader.__init__",
            "CommunityDeliveryReadinessReader._rows", "CommunityDeliveryReadinessReader._load_transaction",
            "CommunityDeliveryReadinessReader._snapshot_from_rows", "CommunityDeliveryReadinessReader.load",
            "CommunityDeliveryReadinessReader.load_for_projection", "CommunityDeliveryReadinessReader.load_persisted",
            "CommunityDeliveryReadinessReader.load_delivery_summary", "CommunityDeliveryReadinessReader._capacity_snapshot",
        ),
        "projection_facts": (
            "_BatchFacts._receipt_revocation", "CommunityDeliveryReadinessReader._remember_projection_records",
            "CommunityDeliveryReadinessReader._progress_record_rows", "CommunityDeliveryReadinessReader._projection_record_rows",
        ),
        "requeue": ("CommunityDeliveryReadinessReader.requeue_terminal",),
    },
    STORE: {
        "queue_and_leases": (
            "eligible_pending_count", "queue_status", "claim", "heartbeat", "fail", "requeue_terminal",
        ),
        "generation_integrity": (
            "active_predecessor_revision", "load_progress_delta_chain", "stage", "verify_stage",
            "_verify_generation", "load_verified_predecessor", "audit_active_generation", "publish",
        ),
        "storage_and_maintenance": ("__init__", "read", "gc_once", "reconcile_once"),
    },
}
DELTAS = {
    CORE_SERVICE: {
        "authority": "M01/M02/R08/K17",
        "prior_evidence": "inventory/r5-readiness-rest-action-projection-verification.json",
        "declarations": [
            "DeliveryReadinessService.read_persisted_detail", "PreparedDeliveryReadiness.__init__",
            "PreparedDeliveryReadiness._fit",
        ],
        "old_imports": [],
        "lite_imports": ["from collections.abc import Callable"],
    },
    READER: {
        "authority": "M14/R04",
        "prior_evidence": "inventory/r5-boundary-and-adapter-qualification.json",
        "declarations": [
            "_resolve_readiness_policy", "CommunityDeliveryReadinessReader._access",
            "CommunityDeliveryReadinessReader._access_persisted",
        ],
        "old_imports": ["from sqlalchemy import and_, case, event, or_, select"],
        "lite_imports": [
            "from sqlalchemy import and_, case, event, null, or_, select",
            "from pulse_lite.auth import is_local_operator, local_operator_permissions",
        ],
    },
}
SUITES = {
    "core": (
        "upstream.core.tests.test_delivery_readiness_paging",
        "upstream.core.tests.test_persisted_delivery_readiness",
        "upstream.core.tests.test_delivery_readiness_contracts",
        "upstream.core.tests.test_delivery_readiness_gates",
    ),
    "community": (
        "tests.test_delivery_readiness_cursor", "tests.test_delivery_readiness_authorization",
        "tests.test_readiness_projection_access", "tests.test_readiness_projection_worker",
        "tests.test_readiness_gc", "tests.test_lite_readiness_rest_actions", "tests.test_readiness_requeue_route",
    ),
}
RELATED_GATES = {"gate_contract:delivery_evidence", "gate_contract:sdlc_execution_readiness"}


def without_reviewed_changes(source, declarations, symbols, imports):
    removed = []
    for symbol in symbols:
        node, = declarations[symbol]
        removed.append((min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)]), node.end_lineno))
    top_level = [node for node in ast.parse(source).body if isinstance(node, ast.ImportFrom)]
    for statement in imports:
        node, = [candidate for candidate in top_level if ast.unparse(candidate) == statement]
        removed.append((node.lineno, node.end_lineno))
    lines = source.splitlines(keepends=True)
    for first, last in sorted(removed, reverse=True):
        del lines[first - 1:last]
    return b"".join(lines)


def delivery_readiness_semantics(candidates, bindings, matrix, source_commit):
    modules = {}
    reviewed = {}
    for edition, paths in MODULES.items():
        for path in paths:
            module_id = f"files:{edition}:{path}"
            pinned = git("show", f"{BASELINES[edition][1]}:{path}")
            normalized = (pinned.replace(b"okto_pulse.core.", b"core.")
                          .replace(b"okto_pulse.community.", b"pulse_lite.")
                          .replace(b"from okto_pulse.core import ", b"from core import "))
            lite_path = destination(edition, path)
            lite = git("show", f"{source_commit}:{lite_path}")
            record = {"baseline_sha256": sha256(pinned).hexdigest(),
                      "lite_path": lite_path, "lite_sha256": sha256(lite).hexdigest()}
            delta = DELTAS.get(path)
            if delta:
                approved = matrix[module_id]
                if approved["disposition"] != "MODIFY" or approved["authority"] != delta["authority"]:
                    raise ValueError(f"Missing authority for a Delivery Readiness module modification: {path}")
                before = source_declarations(normalized, path)
                after = source_declarations(lite, lite_path)
                symbols = delta["declarations"]
                if without_reviewed_changes(normalized, before, symbols, delta["old_imports"]) != without_reviewed_changes(
                    lite, after, symbols, delta["lite_imports"],
                ):
                    raise ValueError(f"Delivery Readiness module differs outside its approved declarations: {path}")
                if any(ast.dump(before[symbol][0]) == ast.dump(after[symbol][0]) for symbol in symbols):
                    raise ValueError(f"An expected Delivery Readiness modification is missing: {path}")
                record["authorized_delta"] = delta
            elif normalized != lite:
                raise ValueError(f"Delivery Readiness module differs after package relocation: {path}")
            modules[module_id] = record
            prefix = "CommunityPersistedReadinessStore." if path == STORE else ""
            roles = {prefix + symbol: role for role, symbols in ROLES[path].items() for symbol in symbols}
            selected = {key: row for key, row in candidates.items()
                        if (row["repository"], row["path"]) == (edition, path)}
            if len(roles) != len(selected) or set(roles) != {row["symbol"] for row in selected.values()}:
                raise ValueError(f"Delivery Readiness review differs from the pinned candidate set: {path}")
            for key, row in selected.items():
                direct = bindings["candidates"][key]
                reviewed[key] = {
                    "role": roles[row["symbol"]], "git_blob": direct["git_blob"],
                    "gate_contracts": direct["gate_contracts"], "rest_routes": direct["rest_routes"],
                    "mcp_tools": direct["mcp_tools"],
                    "modified": bool(delta and row["symbol"] in delta["declarations"]),
                }
    return {
        "modules": modules, "declarations": dict(sorted(reviewed.items())),
        "counts": {
            "modules": len(modules), "declarations": len(reviewed),
            "modified_declarations": sum(row["modified"] for row in reviewed.values()),
            "without_direct_binding": sum(not (row["gate_contracts"] or row["rest_routes"] or row["mcp_tools"])
                                          for row in reviewed.values()),
        },
    }


def verify_delivery_readiness_inventory(root, candidates, bindings, matrix, entries, *, verify_artifacts):
    report = json.loads((root / REPORT).read_bytes())
    review = delivery_readiness_semantics(candidates, bindings, matrix, report["source_commit"])
    if review != report["semantics"]:
        raise ValueError("Delivery Readiness roles differ from the pinned declarations")
    expected = review["declarations"].keys() | review["modules"].keys() | RELATED_GATES
    if {key for key, row in entries.items() if REPORT in row["evidence"]} != expected:
        raise ValueError("Delivery Readiness evidence has missing or unrelated inventory links")
    for identity, module in review["modules"].items():
        delta = module.get("authorized_delta")
        if delta and delta["prior_evidence"] not in entries[identity]["evidence"]:
            raise ValueError(f"Delivery Readiness modification has no prior functional evidence: {identity}")
    paths = [item["lite_path"] for item in review["modules"].values()]
    passed = verify_gate_review_tests(root, report, SUITES, paths, verify_artifacts=verify_artifacts)
    return {**review["counts"], "passing_tests": passed}
