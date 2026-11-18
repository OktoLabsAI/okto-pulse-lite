"""Pure reference for the proposed Pulse Lite progress semantics.

This is an executable specification, not the Pulse backend or an MCP server.
It deliberately has no receipt issuer, human approval or independent reviewer.
The dictionary-shaped fixture state is an internal test model, not an input API.
"""
from __future__ import annotations

from copy import deepcopy

IMPLEMENTATION = frozenset({"not_started", "in_progress", "done"})
VALIDATION = frozenset({"not_run", "passed", "failed", "blocked"})
INACTIVE = frozenset({"cancelled"})
TOOLS = {
    "criterion_missing": "pulse_criterion_save",
    "criterion_unassigned": "pulse_relation_save",
    "scenario_missing": "pulse_scenario_save",
    "requirement_without_criteria": "pulse_criterion_save",
    "scenario_without_active_criteria": "pulse_scenario_save",
    "validation_scope_missing": "pulse_scenario_save",
    "criterion_owner_inactive": "pulse_relation_save",
}


class ProgressConflict(ValueError):
    pass


def _active(value):
    return not value.get("retired", False) and value.get("status") != "retired"


def _inactive(value):
    return value.get("status") in INACTIVE or value.get("archived", False)


def _ref_id(state, ref, collection):
    prefix = f"pulse-lite://projects/{state['spec']['project_id']}/{collection}/"
    if not isinstance(ref, str) or not ref.startswith(prefix):
        return None
    key = ref[len(prefix):]
    return key if key and "/" not in key else None


def _corrective_targets(state, card_id, *, active_only=True):
    """An explicit corrects link changes reporting scope, never ownership."""
    card = next((value for value in state["cards"] if value["id"] == card_id), None)
    if card is None or card.get("kind", "task") != "bug":
        return set()
    if card.get("spec_id", state["spec"]["id"]) != state["spec"]["id"]:
        return set()
    if active_only and (_inactive(card) or _inactive(state["spec"]) or _inactive(state.get("project", {}))
                        or card.get("status") not in {"not_started", "in_progress", "blocked"}):
        return set()
    active_criteria = {value["id"] for value in state["criteria"] if _active(value)}
    return {
        key for relation in state.get("relations", [])
        if _active(relation) and relation.get("kind") == "corrects"
        and _ref_id(state, relation.get("source_ref"), "cards") == card_id
        for key in [_ref_id(state, relation.get("target_ref"), "criteria")]
        if key in active_criteria
    }


def _correctors_for_criteria(state, criterion_ids, *, active_only=True, exclude=None):
    return {
        card["id"] for card in state["cards"] if card["id"] != exclude
        and set(criterion_ids).intersection(_corrective_targets(state, card["id"], active_only=active_only))
    }


def _cards_for_scenarios(state, scenario_ids):
    criterion_ids = {
        key for scenario in state["scenarios"] if scenario["id"] in scenario_ids
        for key in scenario["criterion_ids"]
    }
    return {
        criterion["card_id"] for criterion in state["criteria"]
        if criterion["id"] in criterion_ids and criterion.get("card_id")
    }


def _affected_cards(state, criterion_ids=(), scenario_ids=()):
    criteria = set(criterion_ids)
    for scenario in state["scenarios"]:
        if scenario["id"] in scenario_ids:
            criteria.update(scenario["criterion_ids"])
    return ({value["card_id"] for value in state["criteria"]
             if value["id"] in criteria and value.get("card_id")}
            | _correctors_for_criteria(state, criteria, active_only=False))


def _bump(state, affected_cards):
    for card in state["cards"]:
        if card["id"] in affected_cards:
            card["revision"] += 1
    state["spec"]["revision"] += 1


def _mark_stale(state, scenario_ids):
    """A tiny currentness flag; original observations remain in history."""
    for scenario in state["scenarios"]:
        if scenario["id"] in scenario_ids and scenario.get("result") not in (None, "not_run"):
            scenario["stale"] = True


def apply_report(state, *, card_id, expected_revision, implementation=(), validation=(), summary="", request_id=None):
    """Atomic partial update. Identity/timestamp are server metadata in production.

    passed is accepted independently of implementation state (e.g. TDD).
    Implementation changes invalidate prior relevant results. Validation in
    this same report is then applied to the resulting state, so done+passed
    needs no second report. Repeating an identical current value is a no-op
    for invalidation, while a new report remains visible in simple history.
    """
    payload = {"card_id": card_id, "expected_revision": expected_revision,
               "implementation": list(implementation), "validation": list(validation), "summary": summary}
    replay_key = f"{card_id}:{request_id}" if request_id else None
    previous = state.get("request_keys", {}).get(replay_key) if replay_key else None
    if previous is not None:
        if previous != payload:
            raise ProgressConflict("request_id_conflict")
        return deepcopy(state)
    if not implementation and not validation and not summary.strip():
        raise ValueError("empty_report")
    cards = {value["id"]: value for value in state["cards"]}
    if card_id not in cards:
        raise ValueError("card_not_found")
    if cards[card_id]["revision"] != expected_revision:
        raise ProgressConflict("revision_conflict")
    if _inactive(cards[card_id]) or _inactive(state["spec"]) or _inactive(state.get("project", {})):
        raise ValueError("inactive_target")
    if (implementation or validation) and state["spec"]["status"] != "in_progress":
        raise ValueError("invalid_transition: start_spec_before_execution")
    criteria = {value["id"]: value for value in state["criteria"] if _active(value)}
    scenarios = {value["id"]: value for value in state["scenarios"] if _active(value)}
    corrective_targets = _corrective_targets(state, card_id)
    reportable_criteria = {key for key, value in criteria.items() if value.get("card_id") == card_id} | corrective_targets
    implementation_ids = [value["criterion_id"] for value in implementation]
    validation_ids = [value["scenario_id"] for value in validation]
    if len(implementation_ids) != len(set(implementation_ids)) or len(validation_ids) != len(set(validation_ids)):
        raise ValueError("duplicate_subject")
    for value in implementation:
        criterion = criteria.get(value["criterion_id"])
        if not criterion or criterion["id"] not in reportable_criteria:
            raise ValueError("criterion_not_owned")
        if value["status"] not in IMPLEMENTATION:
            raise ValueError("invalid_implementation_status")
        if cards[card_id]["status"] == "done" and criterion.get("implementation", "not_started") != value["status"]:
            raise ValueError("invalid_transition: reopen_before_material_implementation")
    for value in validation:
        scenario = scenarios.get(value["scenario_id"])
        if not scenario or not reportable_criteria.intersection(scenario["criterion_ids"]):
            raise ValueError("scenario_outside_card")
        if value["status"] not in VALIDATION:
            raise ValueError("invalid_validation_status")

    # Validation of all patches precedes any write: a bad item changes nothing.
    result = deepcopy(state)
    next_criteria = {value["id"]: value for value in result["criteria"]}
    next_scenarios = {value["id"]: value for value in result["scenarios"]}
    changed_criteria = set()
    for value in implementation:
        item = next_criteria[value["criterion_id"]]
        if item.get("implementation", "not_started") != value["status"]:
            changed_criteria.add(item["id"])
        item["implementation"] = value["status"]
    invalidated = {
        value["id"] for value in result["scenarios"]
        if _active(value) and changed_criteria.intersection(value["criterion_ids"])
    }
    _mark_stale(result, invalidated)
    for value in validation:
        item = next_scenarios[value["scenario_id"]]
        item["result"] = value["status"]
        item["stale"] = False
    touched_scenarios = invalidated | set(validation_ids)
    affected_cards = {card_id} | _affected_cards(result, implementation_ids, touched_scenarios)
    _bump(result, affected_cards)
    result.setdefault("history", []).append({
        "card_id": card_id, "implementation": deepcopy(list(implementation)),
        "validation": deepcopy(list(validation)), "summary": summary,
        "request_id": request_id,
    })
    if replay_key:
        result.setdefault("request_keys", {})[replay_key] = deepcopy(payload)
    return result


def mark_criterion_changed(state, criterion_id):
    """Relevant criterion/requirement meaning changed: reset implementation."""
    result = deepcopy(state)
    criterion = next(value for value in result["criteria"] if value["id"] == criterion_id)
    criterion["implementation"] = "not_started"
    related = {value["id"] for value in result["scenarios"] if criterion_id in value["criterion_ids"]}
    _mark_stale(result, related)
    _bump(result, _affected_cards(result, {criterion_id}, related))
    return result


def mark_scenario_changed(state, scenario_id):
    result = deepcopy(state)
    _mark_stale(result, {scenario_id})
    _bump(result, _affected_cards(result, scenario_ids={scenario_id}))
    return result


def add_fixture_item(state, collection, value):
    """Focused creation effects for fixtures, not a general CRUD/tool API.

    It omits production DTO/FK validation and demonstrates initial states,
    evaluated-tree edit protection and affected revisions without resets.
    """
    from .lifecycle import validate_material_edit
    if collection not in {"cards", "criteria", "scenarios", "relations"}:
        raise ValueError("unsupported_fixture_collection")
    validate_material_edit(state["spec"], target_type="spec", material=True)
    if any(item["id"] == value["id"] for item in state.get(collection, [])):
        raise ValueError("duplicate_id")
    result = deepcopy(state)
    item = deepcopy(value)
    affected = set()
    if collection == "cards":
        item.update(status="not_started", archived=False, revision=1)
        item.setdefault("kind", "task")
    elif collection == "criteria":
        item.update(implementation="not_started")
        if item.get("card_id"):
            affected.add(item["card_id"])
    elif collection == "scenarios":
        item.update(result="not_run", stale=False)
        affected |= _affected_cards(result, item["criterion_ids"])
    else:
        if item.get("kind") != "corrects":
            raise ValueError("unsupported_fixture_relation")
        item["status"] = "active"
        original = _ref_id(result, item.get("target_ref"), "criteria")
        source = _ref_id(result, item.get("source_ref"), "cards")
        source_card = next((card for card in result["cards"] if card["id"] == source), {})
        if source_card.get("kind") != "bug" or not any(criterion["id"] == original and _active(criterion) for criterion in result["criteria"]):
            raise ValueError("scope_mismatch")
        affected |= _affected_cards(result, {original}) | {source}
    result.setdefault(collection, []).append(item)
    _bump(result, affected)
    return result


def retire_fixture_correction(state, relation_id):
    """Remove routing without inventing outcomes or changing ownership."""
    from .lifecycle import validate_material_edit
    validate_material_edit(state["spec"], target_type="spec", material=True)
    result = deepcopy(state)
    relation = next(value for value in result.get("relations", []) if value["id"] == relation_id)
    if relation.get("kind") != "corrects":
        raise ValueError("unsupported_fixture_relation")
    original = _ref_id(result, relation.get("target_ref"), "criteria")
    affected = _affected_cards(result, {original})
    relation["status"] = "retired"
    _bump(result, affected)
    return result


def _metric(total, count, *, inactive=False):
    if not total:
        return {"status": "not_applicable" if inactive else "unknown", "total": 0, "done": 0, "percent": None}
    return {"status": "known", "total": total, "done": count, "percent": 100 * count // total}


def _issue(phase, code, kind, subject_id, summary):
    return {"id": f"{code}:{subject_id}", "phase": phase, "code": code,
            "subject_type": kind, "subject_id": subject_id, "summary": summary,
            "detail_ref": f"pulse-lite://{kind}/{subject_id}"}


def _scope_issue(value, project_id):
    collections = {"criterion": "criteria", "scenario": "scenarios", "requirement": "requirements", "card": "cards", "spec": "specs"}
    value["detail_ref"] = f"pulse-lite://projects/{project_id}/{collections[value['subject_type']]}/{value['subject_id']}"
    return value


def build_guide(state, *, target_type, target_id, limit=5, offset=0, scope_revision=None):
    """Calculate exact whole-population metrics before paginating diagnostics.

    offset/scope_revision model the decoded server cursor. They are not public
    pulse_next parameters. Production uses one read transaction and an opaque
    cursor bound to project, target, revision and page size.
    """
    if target_type not in {"spec", "card"} or not 1 <= limit <= 10 or offset < 0:
        raise ValueError("invalid_query")
    spec = state["spec"]
    if scope_revision is not None and scope_revision != spec["revision"]:
        raise ProgressConflict("cursor_expired")
    target = spec if target_type == "spec" else next((value for value in state["cards"] if value["id"] == target_id), None)
    if target is None or target["id"] != target_id:
        raise ValueError("target_not_found")
    inactive = _inactive(target) or _inactive(spec) or _inactive(state.get("project", {}))
    base = {
        "contract_version": "pulse-lite-guide/2.0",
        "target": {"project_id": spec["project_id"], "target_type": target_type,
                   "target_id": target_id, "spec_id": spec["id"],
                   "revision": target["revision"], "workflow_status": target["status"], "archived": bool(target.get("archived", False))},
    }
    if not state.get("population_available", True):
        issue = _issue("structure", "scope_unknown", target_type, target_id, "Não foi possível obter todo o escopo atual.")
        _scope_issue(issue, spec["project_id"])
        return {**base, "status": "unknown",
                "implementation": {"status": "unknown", "total": None, "done": None, "percent": None},
                "validation": {"status": "unknown", "total": None, "passed": None, "failed": None, "blocked": None, "not_run": None, "stale": None, "percent": None},
                "pending_count": None, "pending": [issue], "next_actions": [],
                "page": {"returned": 1, "has_more": False, "next_cursor": None}}

    # A Spec owns every active criterion/scenario, including unassigned ones.
    all_criteria = {value["id"]: value for value in state["criteria"] if _active(value)}
    cards = {value["id"]: value for value in state["cards"]}
    criteria = all_criteria if target_type == "spec" else {
        key: value for key, value in all_criteria.items() if value.get("card_id") == target_id
    }
    all_scenarios = {value["id"]: value for value in state["scenarios"] if _active(value)}
    scenarios = all_scenarios if target_type == "spec" else {
        key: value for key, value in all_scenarios.items() if set(value["criterion_ids"]).intersection(criteria)
    }
    # A Bug's metric scope remains its own. corrects adds completion obligations
    # without assigning another owner or counting an original criterion twice.
    corrective_ids = _corrective_targets(state, target_id, active_only=False) if target_type == "card" else set()
    obligation_criteria = {**criteria, **{key: all_criteria[key] for key in corrective_ids}}
    obligation_scenarios = {**scenarios, **{key: value for key, value in all_scenarios.items()
                                          if corrective_ids.intersection(value["criterion_ids"])}}
    issues = []
    if not criteria:
        summary = "Definir critérios de aceite para estabelecer o escopo de implementação."
        if target_type == "spec" and not any(_active(value) for value in state.get("requirements", [])):
            summary = "Definir primeiro um requisito para então registrar seus critérios de aceite."
        issues.append(_issue("structure", "criterion_missing", target_type, target_id, summary))
    for criterion_id, criterion in obligation_criteria.items():
        owner = criterion.get("card_id")
        if not owner:
            issues.append(_issue("structure", "criterion_unassigned", "criterion", criterion_id, "Atribuir este critério a um Card responsável."))
        elif criterion.get("implementation", "not_started") != "done" and _inactive(cards.get(owner, {})):
            issues.append(_issue("structure", "criterion_owner_inactive", "criterion", criterion_id, "Retomar o Card responsável ou reatribuir este critério ainda pendente."))
        if not any(criterion_id in scenario["criterion_ids"] for scenario in all_scenarios.values()):
            issues.append(_issue("structure", "scenario_missing", "criterion", criterion_id, "Definir ao menos um cenário para validar este critério."))
        current = criterion.get("implementation", "not_started")
        if current != "done":
            code = "implementation_not_started" if current == "not_started" else "implementation_in_progress"
            issues.append(_issue("implementation", code, "criterion", criterion_id, "Implementar o comportamento deste critério."))
    if target_type == "spec":
        for requirement in state.get("requirements", []):
            if _active(requirement) and not any(value.get("requirement_id") == requirement["id"] for value in criteria.values()):
                issues.append(_issue("structure", "requirement_without_criteria", "requirement", requirement["id"], "Definir critérios de aceite para este requisito."))
        for card in state["cards"]:
            if not _inactive(card) and card.get("status") != "done":
                issues.append(_issue("dependency", "card_completion_pending", "card", card["id"], "Finalizar este Card quando suas pendências estiverem resolvidas."))
    counts = {name: 0 for name in ("passed", "failed", "blocked", "not_run", "stale")}
    for scenario_id, scenario in scenarios.items():
        result = "stale" if scenario.get("stale", False) else scenario.get("result") or "not_run"
        counts[result] += 1
    for scenario_id, scenario in obligation_scenarios.items():
        result = "stale" if scenario.get("stale", False) else scenario.get("result") or "not_run"
        if not set(scenario["criterion_ids"]).intersection(all_criteria):
            issues.append(_issue("structure", "scenario_without_active_criteria", "scenario", scenario_id, "Associar o cenário a critérios ativos ou retirá-lo explicitamente."))
        if result != "passed":
            issues.append(_issue("validation", f"validation_{result}", "scenario", scenario_id, {
                "failed": "Corrigir o comportamento ou o cenário e executar a validação novamente.",
                "blocked": "Resolver o impedimento registrado e executar a validação.",
                "not_run": "Executar a validação deste cenário e registrar seu resultado.",
                "stale": "Validar novamente após a alteração relevante registrada.",
            }[result]))
    for dependency in state.get("dependencies", {}).get(target_id, []):
        issues.append(_issue("dependency", "dependency_pending", dependency["entity_type"], dependency["id"],
                             "Concluir a dependência declarada antes de finalizar este trabalho."))
    if not scenarios:
        issues.append(_issue("structure", "validation_scope_missing", target_type, target_id, "Definir cenários para estabelecer o escopo de validação."))
    implementation = _metric(len(criteria), sum(value.get("implementation") == "done" for value in criteria.values()), inactive=inactive)
    validation_base = _metric(len(scenarios), counts["passed"], inactive=inactive)
    validation = {"status": validation_base["status"], "total": validation_base["total"], **counts, "percent": validation_base["percent"]}
    order = {"structure": 0, "dependency": 1, "implementation": 2, "validation": 3}
    issues.sort(key=lambda value: (order[value["phase"]], value["code"], value["subject_id"]))
    for value in issues:
        _scope_issue(value, spec["project_id"])
        # An active Bug executes its own assumed obligations. Other views may
        # route them to an explicit active corrector, never infer one from text.
        if not (target_type == "card" and target.get("kind") == "bug" and target.get("status") in {"not_started", "in_progress", "blocked"}):
            related = {value["subject_id"]} if value["subject_type"] == "criterion" else set()
            if value["subject_type"] == "scenario":
                related = set(all_scenarios[value["subject_id"]]["criterion_ids"])
            correctors = sorted(_correctors_for_criteria(state, related, exclude=target_id if target_type == "card" else None))
            if correctors:
                value["correction_ref"] = f"pulse-lite://projects/{spec['project_id']}/cards/{correctors[0]}"
    if offset > len(issues):
        raise ValueError("cursor_out_of_range")
    page = issues[offset:offset + limit]
    has_more = offset + len(page) < len(issues)
    metric_unknown = implementation["status"] == "unknown" or validation["status"] == "unknown"
    status = "inactive" if inactive else "unknown" if metric_unknown else "pending" if issues else "complete"
    actions = []
    if not inactive:
        action_keys = set()
        for value in issues:
            topic = "specification" if value["phase"] == "structure" else "execution" if value["phase"] == "implementation" else "progress"
            tool = "pulse_next" if value["phase"] == "dependency" else TOOLS.get(value["code"])
            if value["code"] == "criterion_missing" and target_type == "spec" and not any(_active(item) for item in state.get("requirements", [])):
                tool = "pulse_requirement_save"
            if value.get("correction_ref"):
                bug_id = _ref_id(state, value["correction_ref"], "cards")
                action = {"kind": "inspect", "subject_type": "card", "subject_id": bug_id, "tool": "pulse_next",
                          "summary": "Continuar a correção no Bug explicitamente associado a esta pendência.",
                          "context_ref": value["correction_ref"], "resource_uri": "pulse-lite://protocol/execution@2.0-plan"}
            else:
                action = {"kind": "author" if value["phase"] == "structure" else "implement" if value["phase"] == "implementation" else "inspect" if value["phase"] == "dependency" else "validate",
                          "subject_type": value["subject_type"], "subject_id": value["subject_id"],
                          "tool": tool, "summary": value["summary"],
                          "context_ref": value["detail_ref"], "resource_uri": f"pulse-lite://protocol/{topic}@2.0-plan"}
            action_key = (action["kind"], action["tool"], action["subject_type"], action["subject_id"])
            if action_key not in action_keys:
                action_keys.add(action_key)
                actions.append(action)
            if len(actions) == 3:
                break
        material_without_route = any(value["phase"] in {"structure", "implementation"} and not value.get("correction_ref") for value in issues)
        needs_reopen = bool(issues) and target["status"] == "done" and (target_type == "spec" or material_without_route)
        if needs_reopen:
            collection = "specs" if target_type == "spec" else "cards"
            actions.insert(0, {"kind": "transition", "subject_type": target_type,
                               "subject_id": target_id, "tool": "pulse_transition",
                               "summary": "Reabrir com a ação reopen antes de continuar o trabalho que voltou a ficar pendente.",
                               "context_ref": f"pulse-lite://projects/{spec['project_id']}/{collection}/{target_id}",
                               "resource_uri": "pulse-lite://protocol/recovery@2.0-plan"})
            actions = actions[:3]
        if status == "complete" and target["status"] != "done" and spec["status"] == "in_progress":
            collection = "specs" if target_type == "spec" else "cards"
            actions.append({"kind": "transition", "subject_type": target_type,
                            "subject_id": target_id, "tool": "pulse_transition",
                            "summary": "Registrar a conclusão com a ação complete; o trabalho definido já está coberto.",
                            "context_ref": f"pulse-lite://projects/{spec['project_id']}/{collection}/{target_id}",
                            "resource_uri": "pulse-lite://protocol/progress@2.0-plan"})
        structural = any(value["phase"] == "structure" for value in issues)
        if spec["status"] == "evaluate" or (spec["status"] == "draft" and not structural):
            stage_action = "revise" if spec["status"] == "evaluate" and structural else "start" if spec["status"] == "evaluate" else "evaluate"
            actions = [{"kind": "transition", "subject_type": "spec", "subject_id": spec["id"], "tool": "pulse_transition",
                        "summary": {"revise": "Usar revise para editar o conteúdo material da versão em avaliação.",
                                    "start": "Usar start para iniciar a execução da Spec avaliada.",
                                    "evaluate": "Usar evaluate para sinalizar que esta versão está pronta para avaliação."}[stage_action],
                        "context_ref": f"pulse-lite://projects/{spec['project_id']}/specs/{spec['id']}",
                        "resource_uri": "pulse-lite://protocol/specification@2.0-plan"}]
        elif spec["status"] == "draft" and structural:
            # Draft authoring remains useful, but executing or completing the
            # work would be illegal before evaluate -> start on the Spec.
            actions = [action for action in actions if action["kind"] in {"author", "inspect"}]
    return {**base, "status": status, "implementation": implementation, "validation": validation,
            "pending_count": len(issues), "pending": page, "next_actions": actions,
            "page": {"returned": len(page), "has_more": has_more,
                     "next_cursor": f"fixture-cursor:{spec['revision']}:{offset + len(page)}:{limit}" if has_more else None}}
