"""Review current Spec decisions against the board's canonical knowledge."""

from core.application.use_cases.authorization import PermissionRequirement, decide_authorization
from core.application.use_cases.mutation_permissions import entity_state
from core.composition import RuntimeProviderMissing
from core.domain.delivery_inventory import delivery_digest
from core.domain.spec_knowledge_review import KNOWLEDGE_REVIEW_OPERATION, decision_knowledge_digest
from core.kg.cypher_templates import active_read_filter_clause
from core.kg.interfaces import get_kg_registry
from core.kg.interfaces.graph_errors import GraphError
from core.kg.kg_service import KGToolError, get_kg_service
from core.kg.tier_power import TierPowerError
from core.application.processors.deterministic_kg import _spec_child_ref
from pulse_lite.inbound.lite_mcp_errors import LiteToolError
from pulse_lite.inbound.lite_mcp_knowledge import _run_board_query

_MAX_DECISIONS = 30
_MAX_PER_DECISION = 5


def _graph_candidates(board_id, decisions, spec_id):
    graph = get_kg_service()
    executor = get_kg_registry().cypher_executor
    predicate = active_read_filter_clause("d") + " AND d.graph_layer = 'canonical' AND d.superseded_by IS NULL"

    def read(query, params, limit=1):
        return executor.execute_read_only(board_id, query, params, max_rows=limit)["rows"]

    found = []
    for decision in decisions:
        source = _spec_child_ref(spec_id, "decision", decision)
        current_ids = {row[0] for row in read(
            f"MATCH (d:Decision) WHERE d.source_artifact_ref = $ref AND {predicate} RETURN d.id LIMIT 8",
            {"ref": source}, 8,
        )}
        matches = {}
        for node_id in current_ids:
            for pair in graph.find_contradictions(board_id, node_id, max_rows=_MAX_PER_DECISION):
                peer = pair["id_b"] if pair["id_a"] == node_id else pair["id_a"]
                matches[peer] = "contradiction"
        # Similarity is a lead for review. Only an existing contradiction edge
        # is reported as a known contradiction.
        for peer, ref in read(
            f"MATCH (d:Decision) WHERE d.title = $title AND {predicate} "
            "RETURN d.id, d.source_artifact_ref LIMIT 8", {"title": decision["title"][:120]}, 8,
        ):
            if not str(ref or "").startswith(f"spec:{spec_id}:"):
                matches.setdefault(peer, "possible_supersession")
        for match in graph.find_similar_decisions(
            board_id, f"{decision['title']}\n{decision.get('rationale') or ''}"[:1500],
            top_k=_MAX_PER_DECISION, min_similarity=0.84,
        ):
            if not str(match.get("source_artifact_ref") or "").startswith(f"spec:{spec_id}:"):
                matches.setdefault(match["id"], "possible_supersession")
        for peer, kind in sorted(matches.items(), key=lambda row: (row[1] != "contradiction", row[0]))[:_MAX_PER_DECISION]:
            if peer in current_ids:
                continue
            rows = read(f"MATCH (d:Decision) WHERE d.id = $id AND {predicate} "
                "RETURN d.id, d.title, d.content, d.source_artifact_ref LIMIT 1", {"id": peer})
            if rows and rows[0][3]:
                found.append((decision, kind, rows[0]))
    return found


def can_read_knowledge_source(actor, spec, board_id):
    return spec is not None and spec.board_id == board_id and not spec.archived and decide_authorization(
        actor, PermissionRequirement("spec.entity.read", entity="spec", state=entity_state(spec)),
    ).allowed


async def inspect_knowledge(spec, board, actor, uow, *, editable, payload, can):
    submitted = (payload or {}).get("knowledge_resolutions", [])
    decisions = [row for row in spec.decisions or [] if row.get("status", "active") == "active"]
    if not decisions:
        if submitted:
            raise LiteToolError("CONFLICT", "spec_knowledge_findings_changed", "The Spec has no active decision. Refresh validation.", retryable=True)
        return {"state": "not_applicable", "findings": [], "limited": False}, None
    if not can("spec.validation.read") or not can("kg.power.natural"):
        if submitted:
            raise LiteToolError("POLICY_BLOCKED", "spec_knowledge_read_access_required", "Knowledge review requires access to the Spec and its board graph.")
        return {"state": "restricted", "findings": [], "limited": False}, None
    stored = await uow.lite_progress.spec_review(
        board_id=board.id, spec_id=spec.id, edition=spec.edition, operation=KNOWLEDGE_REVIEW_OPERATION,
    )
    previous = {item["id"]: item for item in (stored or {}).get("resolutions", [])}
    if not editable:
        visible = []
        for item in previous.values():
            source = await uow.services.specs.get_spec(item["prior"]["spec_id"])
            if can_read_knowledge_source(actor, source, board.id):
                visible.append(item)
        return {"state": "recorded", "findings": visible, "limited": False}, None
    try:
        candidates = await _run_board_query(
            board, lambda: _graph_candidates(board.id, decisions[:_MAX_DECISIONS], spec.id),
            task_name="lite.validation.knowledge",
        )
    except (GraphError, KGToolError, RuntimeProviderMissing, TierPowerError, LiteToolError):
        if submitted:
            raise LiteToolError("CONFLICT", "spec_knowledge_unavailable", "The graph could not confirm these findings. Refresh validation and retry.", retryable=True)
        return {"state": "unavailable", "findings": [], "limited": False}, None

    current = {}
    other_specs = {spec.id: spec}
    for decision, kind, (_, _, content, source_ref) in candidates:
        pieces = str(source_ref).split(":")
        if len(pieces) != 4 or pieces[0] != "spec" or pieces[2] != "decision":
            continue
        other_id = pieces[1]
        if other_id not in other_specs:
            other_specs[other_id] = await uow.services.specs.get_spec(other_id)
        other = other_specs[other_id]
        if not can_read_knowledge_source(actor, other, board.id):
            continue
        predecessor = next((item for item in other.decisions or () if item.get("status", "active") == "active"
                            and _spec_child_ref(other.id, "decision", item) == source_ref), None)
        if predecessor is None or (other.id == spec.id and predecessor["id"] == decision.get("supersedes_decision_id")):
            continue
        basis = decision_knowledge_digest(decision)
        prior_basis = decision_knowledge_digest(predecessor)
        identity = "kg_review_" + delivery_digest([spec.id, spec.edition, basis, source_ref, prior_basis])[:32]
        current[identity] = {
            "id": identity, "kind": kind, "decision_id": decision["id"], "decision_title": decision["title"][:240],
            "decision_revision": basis, "decision_excerpt": str(decision.get("rationale") or "")[:800],
            "decision_source_ref": _spec_child_ref(spec.id, "decision", decision),
            "prior": {"spec_id": other_id, "decision_id": predecessor["id"], "source_ref": source_ref,
                      "revision": prior_basis, "title": predecessor["title"][:240],
                      "excerpt": str(predecessor.get("rationale") or content or "")[:800]},
            "resolution": previous.get(identity, {}).get("resolution"),
        }
    if submitted and not can("spec.validation.submit"):
        raise LiteToolError("POLICY_BLOCKED", "spec_knowledge_submit_access_required", "Submitting a resolution requires Spec validation permission.")
    updates = {}
    for selection in submitted:
        identity = selection["finding_id"]
        if identity in updates or identity not in current:
            raise LiteToolError("CONFLICT", "spec_knowledge_findings_changed", "Refresh validation and use the finding IDs in its report.", retryable=True)
        resolution = {"action": selection["action"], "rationale": selection["rationale"].strip(), "actor_id": actor.actor_id}
        updates[identity] = {**current[identity], "resolution": resolution}
    current.update(updates)
    findings = list(current.values())
    return {"state": "review_required" if any(not item["resolution"] for item in findings) else "checked",
            "findings": findings, "limited": len(decisions) > _MAX_DECISIONS}, (
                {**previous, **updates} if updates else None
            )
