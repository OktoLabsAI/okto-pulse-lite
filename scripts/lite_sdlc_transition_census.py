"""Replay the exact pinned SDLC transition metadata and the approved Lite additions."""

from __future__ import annotations

import argparse
import ast
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import ModuleType

from lite_baseline_inventory import BASELINES, ROOT, git, write_json
from lite_operational_gate_inventory import SCENARIO_BOARD_POLICIES, SourceDeclarations
from verify_lite_standard_followups import require, verify_file


CENSUS = "inventory/r5-sdlc-transition-census.json"
VERIFICATION = "inventory/r5-sdlc-transition-verification.json"
REFINEMENT_COGNITIVE_POLICY = "inventory/r5-refinement-cognitive-policy-restart.json"
SPEC_COGNITIVE_POLICY = "inventory/r5-spec-cognitive-policy-restart.json"
SPEC_COMPLETION_COVERAGE = "inventory/r5-spec-completion-coverage-restart.json"
CARD_COGNITIVE_POLICY = "inventory/r5-card-cognitive-readiness-restart.json"
TASK_VALIDATION_SWITCH = "inventory/r5-task-validation-switch-restart.json"
TRANSITION_GATE_PREFIX = "gate_contract:sdlc_"
REST_TRANSITION_ROUTES = {
    "preview": ("GET:/api/v1/boards/{board_id}/allowed-transitions", "allowed_transitions.ListAllowedTransitionsUseCase"),
    "story": ("POST:/api/v1/stories/{story_id}/move", "stories_crud.MoveStoryUseCase"),
    "ideation": ("POST:/api/v1/ideations/{ideation_id}/move", "MoveIdeationUseCase"),
    "refinement": ("POST:/api/v1/refinements/{refinement_id}/move", "refinements_crud.MoveRefinementUseCase"),
    "spec": ("POST:/api/v1/specs/{spec_id}/move", "MoveSpecUseCase"),
    "card": ("POST:/api/v1/cards/{card_id}/move", "MoveCardUseCase"),
    "test_scenario": ("PATCH:/api/v1/specs/{spec_id}/scenarios/{scenario_id}/status", "SetTestScenarioStatusUseCase"),
}
DOMAIN = "core/domain"
REGISTRY_SOURCE = f"{DOMAIN}/sdlc_registry.py"
ENUM_SOURCE = f"{DOMAIN}/enums.py"
SPEC_COMPLETION_SOURCE = "src/okto_pulse/core/services/main.py"
SPEC_COMPLETION_METHOD = "SpecService.validate_completion_gates"
SPEC_COVERAGE_BOARD_FIELD = "skip_test_coverage_global"
SPEC_COVERAGE_OVERRIDE = "skip_test_coverage"
TRANSITION_PREVIEW_PATH = "application/use_cases/allowed_transitions.py"
TRANSITION_ENTRYPOINTS = {
    "ideation": ("move_ideation", "MoveIdeationUseCase", "IdeationService.move_ideation", "_blocked_reason"),
    "refinement": ("refinements_crud", "MoveRefinementUseCase", "RefinementService.move_refinement", "_blocked_reason"),
    "spec": ("spec_crud", "MoveSpecUseCase", "SpecService.move_spec", "_spec_blocked_reason"),
    "card": ("card_crud", "MoveCardUseCase", "CardService.move_card", "_card_blocked_reason"),
    "test_scenario": ("spec_crud", "SetTestScenarioStatusUseCase", "SpecService.set_test_scenario_status",
                      "_test_scenario_blocked_reason"),
}
AUTHORIZED_ADDITIONS = {
    "ideation:draft->evaluating": ("M03", "ideation:approved->evaluating"),
    "ideation:evaluating->draft": ("M03", "ideation:review->draft"),
    "refinement:review->done": ("M03/M04/R01", "refinement:approved->done"),
    "spec:review->validated": ("M03/M04/M08/R01", "spec:approved->validated"),
    "spec:review->in_progress": ("M03/M04/M08/R01", "spec:validated->in_progress"),
    "spec:done->in_progress": ("M03", "spec:validated->in_progress"),
}
TRANSITION_UI = {
    "ideation": "frontend/src/components/ideations/IdeationModal.tsx",
    "refinement": "frontend/src/components/refinements/RefinementModal.tsx",
    "spec": "frontend/src/components/specs/SpecModal.tsx",
    "card": "frontend/src/components/kanban/CardModal.tsx",
    "test_scenario": "frontend/src/components/kanban/CardModal.tsx#TestScenariosSection",
}
TRANSITION_BOARD_CONTROLS = {
    "completion": ("skip_cognitive_consolidation",),
    "coverage_and_tasks": ("skip_cognitive_consolidation", SPEC_COVERAGE_BOARD_FIELD),
    "ideation_done": ("require_ideation_ambiguity_gate", "max_ideation_ambiguity"),
    "refinement_done": ("require_refinement_ambiguity_gate", "max_refinement_ambiguity", "skip_cognitive_consolidation"),
    "spec_validation": ("require_spec_validation",),
    "task_validation": ("require_task_validation",),
    "test_scenario_progression": ("skip_test_evidence_global",),
}
TRANSITION_RUNTIME_EVIDENCE = {
    "completion": (CARD_COGNITIVE_POLICY, TASK_VALIDATION_SWITCH),
    "coverage_and_tasks": (SPEC_COGNITIVE_POLICY, SPEC_COMPLETION_COVERAGE),
    "refinement_done": (REFINEMENT_COGNITIVE_POLICY,),
    "test_scenario_progression": (SCENARIO_BOARD_POLICIES,),
}
TRANSITION_PARITY_TEST = "test_allowed_transitions_mutation_parity_regressions"
CARD_LIFECYCLE_TEST = "test_card_lifecycle"
CANCELLATION_TEST = "test_cancellation_reason"
CANCEL_REOPEN = "test_cancel_requires_reason_then_persists_then_reopen_clears"
TRANSITION_TESTS = {
    "cancellation_reason": (
        (CANCELLATION_TEST, "TestMoveCardCancellation.test_cancel_requires_reason"),
        (CANCELLATION_TEST, f"TestMoveSpecCancellation.{CANCEL_REOPEN}"),
        (CANCELLATION_TEST, f"TestMoveIdeationCancellation.{CANCEL_REOPEN}"),
        (CANCELLATION_TEST, f"TestMoveRefinementCancellation.{CANCEL_REOPEN}"),
    ),
    "completion": (("test_r4_imp1_gate_contracts", "test_move_card_done_test_card_with_draft_scenario_blocks_with_contract"),),
    "completion_rejection": (
        ("test_task_rejected_lifecycle_core", "test_rejection_is_internal_and_only_rework_exit_is_public"),
        ("test_task_rejected_lifecycle_core", "test_completion_decision_keeps_validation_and_completion_outcomes_distinct"),
    ),
    "coverage_and_tasks": (
        ("test_f3_native_execution_admission", "test_native_spec_completion_keeps_pending_task_gate"),
        (TRANSITION_PARITY_TEST, "test_spec_done_preview_blocks_acceptance_criterion_without_scenario"),
    ),
    "execution_readiness": (("test_skm_create_started_precedence", "test_start_move_blocks_before_card_audit_or_event"),),
    "ideation_done": (
        ("test_ambiguity_gate_enforcement", "test_above_threshold_blocks_with_score_and_max_in_error"),
        ("test_ambiguity_gate_enforcement", "test_equal_threshold_passes_gate_and_reaches_done"),
    ),
    "legacy_migration_return": (("test_card_start_authority_routes", "test_migrated_test_bug_retains_only_its_former_return_right"),),
    "refinement_done": (("test_ambiguity_gate_enforcement", "test_refinement_done_runs_ambiguity_resource_cognitive_in_order"),),
    "refinement_scope": ((TRANSITION_PARITY_TEST, "test_refinement_review_preview_blocks_empty_in_scope"),),
    "reopen": (
        (TRANSITION_PARITY_TEST, "test_spec_terminal_to_draft_starts_new_version_and_clears_cancellation"),
        (CARD_LIFECYCLE_TEST, "TestCardStatusTransitionMatrix.test_transition_done_backward_to_in_progress"),
    ),
    "resume": (("test_spec_dependencies_core", "test_every_card_execution_start_or_resume_edge_uses_dependency_blocker"),),
    "rework_handoff": ((TRANSITION_PARITY_TEST, "test_rejected_rework_preview_matches_unsealed_current_cause_guard"),),
    "spec_evaluation": ((TRANSITION_PARITY_TEST, "test_spec_code_evidence_coverage_rechecked_before_in_progress"),),
    "spec_validation": (("test_r4_imp1_gate_contracts", "test_move_spec_validated_raises_gatecontracterror_at_service"),),
    "task_validation": (
        (CARD_LIFECYCLE_TEST, "TestCardStatusTransitionMatrix.test_transition_in_progress_to_validation"),
        (CARD_LIFECYCLE_TEST, "TestCardStatusTransitionMatrix.test_direct_validation_to_done_cannot_bypass_required_gate"),
        (TRANSITION_PARITY_TEST, "test_card_done_preview_uses_canonical_cognitive_gate"),
    ),
    "test_rework": (("test_skm_create_started_precedence", "test_test_card_validation_rework_still_enforces_spec_precedence"),),
    "test_scenario_progression": (
        ("test_test_scenario_lifecycle", "test_status_rejects_gated_without_evidence"),
        ("test_test_scenario_lifecycle", "test_status_allowed_in_progress_blocked_validated_done"),
    ),
    "unlock_content": ((TRANSITION_PARITY_TEST, "test_spec_entering_draft_advances_edition_without_technical_version"),),
}


def transition_test_references(label: str, tests: dict[str, dict]) -> list[str]:
    references = []
    for module, symbol in TRANSITION_TESTS[label]:
        path = f"tests/{module}.py"
        row = tests[f"test_baseline:core:{path}#{symbol}"]
        references.append(f"core:{path}:{row['line']}")
    return references


def read_registry(registry_source: bytes, enum_source: bytes) -> tuple[dict, dict]:
    # Both input modules are stdlib-only domain leaves. Inject the enums from
    # the same edition so imports cannot accidentally use the other edition.
    enums = {}
    exec(compile(enum_source, ENUM_SOURCE, "exec"), enums)
    tree = ast.parse(registry_source, filename=REGISTRY_SOURCE)
    imports = [
        node for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module in {
            "core.domain.enums", "okto_pulse.core.domain.enums",
        }
    ]
    enum_import, = imports
    tree.body.remove(enum_import)
    namespace = ModuleType("_pulse_sdlc_transition_census")
    namespace.__dict__.update({
        name.asname or name.name: enums[name.name] for name in enum_import.names
    })
    sys.modules[namespace.__name__] = namespace
    try:
        exec(compile(tree, REGISTRY_SOURCE, "exec"), namespace.__dict__)
        registry = namespace.SDLC_REGISTRY
    finally:
        del sys.modules[namespace.__name__]

    states = {}
    edges = {}
    for entity, definition in registry.items():
        states[entity] = [state.value for state in definition.status_enum]
        for origin, transitions in definition.transitions.items():
            for edge in transitions:
                identity = f"{entity}:{origin}->{edge.to_status}"
                if edge.card_types:
                    identity += ":" + ",".join(edge.card_types)
                if identity in edges:
                    raise ValueError(f"Duplicate SDLC transition {identity}")
                edges[identity] = {
                    key: list(value) if isinstance(value, tuple) else value
                    for key, value in asdict(edge).items()
                }
    return states, edges


def compare_registries(baseline_states: dict, baseline_edges: dict, states: dict, edges: dict) -> dict:
    if states != baseline_states:
        raise ValueError("The SDLC state enums differ from the pinned registry")
    absent_or_changed = [key for key, edge in baseline_edges.items() if edges.get(key) != edge]
    if absent_or_changed:
        raise ValueError(f"Pinned SDLC transitions removed or changed: {absent_or_changed}")
    if [key for key in edges if key in baseline_edges] != list(baseline_edges):
        raise ValueError("The relative order of pinned SDLC transitions changed")
    if edges.keys() - baseline_edges.keys() != AUTHORIZED_ADDITIONS.keys():
        raise ValueError("SDLC transition additions differ from the authorized inventory")
    additions = {}
    for key, (authority, baseline_template) in AUTHORIZED_ADDITIONS.items():
        expected = dict(baseline_edges[baseline_template])
        if key == "spec:done->in_progress":
            expected["capabilities"] = ["start", "reopen"]
        if edges[key] != expected:
            raise ValueError(f"Unexpected contract for approved SDLC transition {key}")
        additions[key] = {"authority": authority, "baseline_template": baseline_template, "contract": edges[key]}
    return additions


def rest_transition_bindings(census: dict) -> dict:
    public = {key: edge for key, edge in census["pinned_transitions"].items() if edge["visibility"] == "public"}
    bindings = {}
    for entity, (operation, use_case) in REST_TRANSITION_ROUTES.items():
        edges = {key: edge for key, edge in public.items() if entity == "preview" or key.startswith(entity + ":")}
        bindings[f"api_routes:community:{operation}"] = {
            "role": "preview" if entity == "preview" else "mutation_entrypoint",
            "entity_types": list(census["states"]) if entity == "preview" else [entity],
            "source_use_case": "okto_pulse.core.application.use_cases." + use_case,
            "public_transition_ids": list(edges),
            "gate_ids": sorted({TRANSITION_GATE_PREFIX + edge["gate"] for edge in edges.values()
                                if edge["gate"] != "none"}),
        }
    return bindings


def verify_explicit_status_reads(census, edition, transcript, lite_revision):
    tagged = edition == "tagged"
    revision = census["baseline_core"] if tagged else lite_revision
    namespace = "src/okto_pulse/" if tagged else "src/"
    states, edges = read_registry(*(git("show", f"{revision}:{namespace}{path}")
                                    for path in (REGISTRY_SOURCE, ENUM_SOURCE)))
    if tagged:
        require(states == census["states"] and edges == census["pinned_transitions"], "Tagged registry drifted")
    else:
        require(compare_registries(census["states"], census["pinned_transitions"], states, edges) == census["lite_additions"],
                "The Lite REST registry differs from the authorized lifecycle")
    route = REST_TRANSITION_ROUTES["preview"][0]
    require(transcript["edition"] == edition and transcript["route"] == route
            and transcript["original_stores_used"] is False and transcript["sqlite_integrity"] == "ok"
            and transcript["fixtures"] == dict.fromkeys(("stories", "ideations", "refinements", "specs", "cards"), 0),
            f"The {edition} transition replay did not use an intact empty fixture Board")
    cases = transcript["cases"]
    require(cases.keys() == {f"{kind}:{status}" for kind, statuses in states.items() for status in statuses},
            f"The {edition} replay omitted an explicit status")
    card_statuses = [status for status in states["card"] if status != "started"]
    status_error = lambda detail: {"status": 400, "body": {"detail": detail}}
    require(cases["card:started"] == status_error(f"Invalid status for card. Must be one of: {card_statuses}")
            and transcript["errors"] == {
                "unknown_type": status_error("Invalid entity_type. Must be one of: " + ", ".join(sorted(states))),
                "unknown_status": status_error(f"Invalid status for spec. Must be one of: {states['spec']}"),
                "missing_status": status_error("current_status is required when entity_id is not provided"),
            }, f"The {edition} explicit status validation changed")
    checked = 0
    projected = set()
    for state, case in cases.items():
        if state == "card:started":
            continue
        kind, status = state.split(":")
        transitions = []
        for key, edge in edges.items():
            if not (key.startswith(state + "->") and edge["visibility"] == "public" and not edge["card_types"]):
                continue
            projected.add(key)
            wire = {name: value for name, value in edge.items() if name not in {"visibility", "card_types"}}
            wire.update(blocked_reason=None, blocked_facts=None, policy_compliance_decision=None)
            if edge["policy_compliance"]:
                wire["blocked_reason"] = "policy_subject_required: entity_id is required to evaluate Policy Compliance."
                wire["policy_compliance_decision"] = {"projection": "redacted", "state": "policy_subject_required",
                                                      "allowed": None, "policy_compliance_required": True}
            transitions.append(wire)
        require(case == {"status": 200, "body": {
            "board_id": transcript["board"], "entity_type": kind, "entity_id": None, "current_status": status,
            "allowed_transitions": transitions, "source": "core_sdlc_registry_v1",
        }}, f"The {edition} REST projection diverged for {state}")
        checked += 1
    return {"successful_status_reads": checked, "http_400_responses": 1 + len(transcript["errors"]),
            "projected_transitions": len(projected), "transitions_requiring_other_proof": sorted(edges.keys() - projected)}


def verify_card_subtypes(census, edition, observed):
    legacy_error = "card_legacy_return_not_eligible"
    rejection_error = "current_rejection_cause_missing"
    internal_error = "Unregistered transition 'card:validation->rejected'"
    cases = {
        "task_return": ("in_progress->not_started:normal", "normal", "in_progress", 200, None),
        "test_migrated": ("in_progress->not_started:test,bug", "test", "started", 200, None),
        "bug_migrated": ("in_progress->not_started:test,bug", "bug", "started", 200, None),
        "test_current": ("in_progress->not_started:test,bug", "test", "in_progress", 403, legacy_error),
        "bug_current": ("in_progress->not_started:test,bug", "bug", "in_progress", 403, legacy_error),
        "test_rework": ("validation->in_progress:test", "test", "validation", 200, None),
        "task_rework": ("rejected->in_progress:normal,bug", "normal", "rejected", 409, rejection_error),
        "bug_rework": ("rejected->in_progress:normal,bug", "bug", "rejected", 409, rejection_error),
        "task_internal": ("validation->rejected:normal,bug", "normal", "validation", 409, internal_error),
        "bug_internal": ("validation->rejected:normal,bug", "bug", "validation", 409, internal_error),
    }
    require(observed["edition"] == edition and observed["original_stores_used"] is False
            and observed["fixture_seeded_offline"] and observed["sqlite_integrity"] == "ok"
            and observed["responses"].keys() == observed["effects"].keys() == cases.keys(),
            f"The {edition} typed Card replay is missing an intact fixture or case")
    identities = set()
    covered = set()
    allowed = 0
    for label, (suffix, subtype, seeded, http, error) in cases.items():
        transition = "card:" + suffix
        contract = census["pinned_transitions"][transition]
        current = "in_progress" if seeded == "started" else seeded
        target = contract["to_status"]
        case = observed["responses"][label]
        identity = case["id"]
        before, after = case["before"], case["after"]
        preview = case["preview"]["body"]
        require(identity not in identities and case["seed_status"] == seeded
                and case["card_type"] == subtype and subtype in contract["card_types"] and case["target"] == target
                and before["status"] == after["status"] == case["preview"]["status"] == 200
                and before["body"]["card_type"] == after["body"]["card_type"] == subtype
                and before["body"]["id"] == after["body"]["id"] == preview["entity_id"] == identity
                and before["body"]["status"] == preview["current_status"] == current
                and preview["entity_type"] == "card" and preview["board_id"] == observed["board"],
                f"The {edition} {label} preview used a different subject or state")
        require(preview["source"] == "core_sdlc_registry_v1", f"The {edition} {label} uses a different registry")
        identities.add(identity)
        covered.add(transition)
        targets = [edge for edge in preview["allowed_transitions"] if edge["to_status"] == target]
        if contract["visibility"] == "internal":
            require(not targets and error == internal_error, f"The {edition} exposed internal rejection")
        else:
            edge, = targets
            require(all(edge[key] == value for key, value in contract.items() if key not in {"visibility", "card_types"})
                    and (edge["blocked_reason"].startswith(error + ":") if error else edge["blocked_reason"] is None),
                    f"The {edition} {label} preview changed its gate or decision")
        move = case["move"]
        require(move["status"] == http, f"The {edition} {label} mutation disagrees with the preview")
        migration = [("card_status_normalized", "started", "in_progress")] if seeded == "started" else []
        actual_effects = [(row["action"], row["details"]["from_status"], row["details"]["to_status"])
                          for row in observed["effects"][label]]
        if http == 200:
            require(move["body"]["status"] == after["body"]["status"] == target
                    and actual_effects == [*migration, ("card_moved", current, target)],
                    f"The {edition} {label} did not commit exactly the expected move")
            allowed += 1
        else:
            detail = move["body"]["detail"]
            code = detail["code"] if isinstance(detail, dict) else detail
            require(code == error and before == after and not actual_effects,
                    f"The {edition} {label} refusal changed the Card or its history")
    return {"cases": len(cases), "allowed_moves": allowed, "refused_moves": len(cases) - allowed,
            "covered_transition_ids": sorted(covered)}


def read_installed_transition_trial(root, edition, trial, writer):
    require(verify_file(root, trial["terminal"]).read_text().strip() == "0", f"The {edition} REST replay failed")
    installation = writer["editions"][edition]["artifacts"]["installed.json"]
    require(verify_file(root, trial["installed"]).read_bytes() == verify_file(root, installation).read_bytes(),
            f"The {edition} REST replay used different package bytes")
    return json.loads(gzip.decompress(verify_file(root, trial["observed"]).read_bytes()))


def verify_rest_transition_bindings(root, census, routes, gates):
    bindings = rest_transition_bindings(census)
    require(bindings.keys() <= routes.keys(), "A canonical SDLC REST entrypoint disappeared")
    for identity, row in routes.items():
        binding = bindings.get(identity)
        require(json.loads(row["sdlc_registry_binding"]) == binding, f"REST lifecycle binding differs for {identity}")
        if binding:
            require(binding["source_use_case"] in json.loads(row["source_service_references"])
                    and set(binding["gate_ids"]) <= gates.keys(),
                    f"The pinned handler or gate binding is missing for {identity}")
    verification = json.loads((root / VERIFICATION).read_bytes())
    report = verification["native_rest_status_replay"]
    runner = verify_file(root, report["runner"])
    require(runner.name == "read-transitions.py", "Unexpected REST lifecycle replay runner")
    writer = json.loads((root / "inventory/r5-retained-writer-adapter-verification.json").read_bytes())["current_installed_pair"]
    require(report["lite_source_commit"] == writer["source_commit"] and report["editions"].keys() == {"tagged", "lite"},
            "The REST lifecycle replay is missing a qualified wheel")
    outcomes = {}
    for edition, trial in report["editions"].items():
        observation = read_installed_transition_trial(root, edition, trial, writer)
        outcomes[edition] = verify_explicit_status_reads(census, edition, observation, report["lite_source_commit"])
    subtypes = verification["native_card_subtypes_replay"]
    require(subtypes["lite_source_commit"] == writer["source_commit"] and subtypes["editions"].keys() == outcomes.keys()
            and subtypes["runners"].keys() == {"seed", "replay"}, "The typed Card replay used an unexpected installation")
    for runner in subtypes["runners"].values():
        verify_file(root, runner)
    subtype_outcomes = {}
    for edition, trial in subtypes["editions"].items():
        observation = read_installed_transition_trial(root, edition, trial, writer)
        subtype_outcomes[edition] = verify_card_subtypes(census, edition, observation)
        require(subtype_outcomes[edition]["covered_transition_ids"] == outcomes[edition]["transitions_requiring_other_proof"],
                f"The {edition} typed replay omitted a transition outside the status-only projection")
    require(subtype_outcomes["tagged"] == subtype_outcomes["lite"], "Typed Card outcomes differ between editions")
    return {"linked_rest_routes": len(bindings), "editions": outcomes, "card_subtypes": subtype_outcomes}


def spec_completion_diagnostics(source):
    declarations = SourceDeclarations(lambda _: source, "src/okto_pulse/core")
    _, method = declarations.declaration("services/main.py", SPEC_COMPLETION_METHOD)
    nodes = list(ast.walk(method))
    if not (any(isinstance(node, ast.Constant) and node.value == SPEC_COVERAGE_BOARD_FIELD for node in nodes)
            and any(isinstance(node, ast.Attribute) and node.attr == SPEC_COVERAGE_OVERRIDE for node in nodes)):
        raise ValueError("Tagged Spec completion has different coverage controls")
    contracts = []
    for call in nodes:
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != "GateContractError":
            continue
        fields = {keyword.arg: keyword.value.value for keyword in call.keywords if isinstance(keyword.value, ast.Constant)}
        if fields.get("gate_type") != "spec_completion" or fields.get("blocked_transition") != "done":
            raise ValueError("Tagged Spec completion emits a different gate diagnostic")
        contracts.append({"code": fields["code"], "gate_type": fields["gate_type"], "line": call.lineno})
    if len(contracts) != 2 or {item["code"] for item in contracts} != {"coverage_incomplete", "cards_incomplete"}:
        raise ValueError("Tagged Spec completion has a different set of diagnostic codes")
    return method.lineno, sorted(contracts, key=lambda item: item["line"])


def native_transition_bindings(load: Callable[[str], bytes]) -> tuple[dict, dict]:
    declarations = SourceDeclarations(load, "src/okto_pulse/core")

    def anchor(path, symbol):
        source, node = declarations.declaration(path, symbol)
        body = ast.get_source_segment(source, node)
        return {
            "declaration": symbol, "source": f"core:{declarations.prefix}/{path}:{node.lineno}",
            "sha256": sha256(body.encode()).hexdigest(),
        }

    def writer(module, handler, service):
        path = f"application/use_cases/{module}.py"
        use_case = f"{handler}.execute"
        _, execute = declarations.declaration(path, use_case)
        if not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == service.rsplit(".", 1)[1] for node in ast.walk(execute)):
            raise ValueError(f"Tagged SDLC writer {use_case} no longer calls {service}")
        return {"use_case": anchor(path, use_case), "service": anchor("services/main.py", service)}

    public = {
        entity: {
            "preview": anchor(TRANSITION_PREVIEW_PATH, f"ListAllowedTransitionsUseCase.{preview}"),
            **writer(module, handler, service),
        }
        for entity, (module, handler, service, preview) in TRANSITION_ENTRYPOINTS.items()
    }
    internal = writer("card_crud", "SubmitTaskValidationUseCase", "CardService.submit_task_validation")
    return public, internal


def transition_gate_rows(
    registry_source: bytes, pinned_edges: dict, board_settings: list[dict], tests: dict[str, dict],
    *, pinned_source: Callable[[str], bytes],
) -> list[dict]:
    """Index the registry labels and their exact transition contracts in the gate matrix."""
    gate_lines = {}
    for node in ast.walk(ast.parse(registry_source)):
        if isinstance(node, ast.keyword) and node.arg == "gate" and isinstance(node.value, ast.Constant):
            gate_lines.setdefault(node.value.value, node.lineno)
    indexed_settings = {row["setting"]: json.loads(row["baseline_contract"]) for row in board_settings}
    spec_completion_line, completion_diagnostics = spec_completion_diagnostics(pinned_source(SPEC_COMPLETION_SOURCE))
    public, rejection = native_transition_bindings(pinned_source)
    rows = []
    gate_labels = {contract["gate"] for contract in pinned_edges.values()} - {"none"}
    if gate_labels != TRANSITION_TESTS.keys():
        raise ValueError("SDLC test references do not cover the pinned gate labels")
    for label in sorted(gate_labels):
        retained = {edge: contract for edge, contract in pinned_edges.items() if contract["gate"] == label}
        additions = {
            edge: {"authority": authority, "baseline_template": template}
            for edge, (authority, template) in AUTHORIZED_ADDITIONS.items() if template in retained
        }
        authorities = dict.fromkeys(code for entry in additions.values() for code in entry["authority"].split("/"))
        public_entities = {
            edge.split(":", 1)[0] for edge, contract in retained.items() if contract["visibility"] == "public"
        }
        setting_names = TRANSITION_BOARD_CONTROLS.get(label, ())
        settings = {field: indexed_settings[field]["default"] for field in setting_names}
        schema = f"core:src/okto_pulse/{REGISTRY_SOURCE}:{gate_lines[label]}"
        scenario = label == "test_scenario_progression"
        engine = (
            "core:src/okto_pulse/core/services/test_scenario_lifecycle.py" if scenario
            else "core:src/okto_pulse/core/application/use_cases/allowed_transitions.py"
        )
        services = [schema, engine]
        contract = {"scope": "entity lifecycle transition", "retained_edges": retained,
                    "board_controls": settings, "approved_lite_edges": additions,
                    "native_entrypoints": {entity: public[entity] for entity in sorted(public_entities)}}
        internal_edges = {edge for edge, entry in retained.items() if entry["visibility"] == "internal"}
        if internal_edges:
            if label != "completion_rejection" or public_entities:
                raise ValueError(f"Unmapped native writer for {label}: {sorted(internal_edges)}")
            contract["native_entrypoints"]["card"] = {"internal_decision": rejection}
        if label == "coverage_and_tasks":
            services.append(f"core:{SPEC_COMPLETION_SOURCE}:{spec_completion_line}")
            contract.update(spec_overrides=[SPEC_COVERAGE_OVERRIDE], native_diagnostics=completion_diagnostics)
        rows.append({
            "id": TRANSITION_GATE_PREFIX + label,
            "setting": label,
            "schema": schema,
            "baseline_contract": json.dumps(contract, sort_keys=True),
            "ui_references": json.dumps(sorted(TRANSITION_UI[entity] for entity in public_entities)),
            "service_reference_candidates": json.dumps(services),
            "test_reference_candidates": json.dumps(transition_test_references(label, tests)),
            "disposition": "MODIFY" if additions else "KEEP",
            "authority": "/".join(authorities) if additions else "DEFAULT KEEP",
            "resulting_rule": (
                "Retain the pinned transition contracts and apply them to the listed Lite additions."
                if additions else "Retain the pinned transition contracts."
            ),
            "test_evidence": "; ".join(
                (CENSUS, VERIFICATION, *TRANSITION_RUNTIME_EVIDENCE.get(label, ()))
            ),
        })
    return rows


def transition_census(root: Path, pinned: str) -> dict:
    baseline_sources = {
        path: git("show", f"{pinned}:src/okto_pulse/{path}")
        for path in (REGISTRY_SOURCE, ENUM_SOURCE)
    }
    sources = {path: (root / "src" / path).read_bytes() for path in baseline_sources}
    baseline_states, baseline_edges = read_registry(baseline_sources[REGISTRY_SOURCE], baseline_sources[ENUM_SOURCE])
    states, edges = read_registry(sources[REGISTRY_SOURCE], sources[ENUM_SOURCE])
    additions = compare_registries(baseline_states, baseline_edges, states, edges)
    return {
        "baseline_core": pinned,
        "baseline_source_sha256": {
            path: sha256(source).hexdigest() for path, source in baseline_sources.items()
        },
        "candidate_source_sha256": {
            path: sha256(source.replace(b"\r\n", b"\n")).hexdigest() for path, source in sources.items()
        },
        "states": states,
        "transition_counts": {
            "retained": len(baseline_edges), "added": len(additions), "total": len(edges),
        },
        "pinned_gate_counts": dict(sorted(Counter(edge["gate"] for edge in baseline_edges.values()).items())),
        "candidate_gate_counts": dict(sorted(Counter(edge["gate"] for edge in edges.values()).items())),
        "pinned_transitions": baseline_edges,
        "lite_additions": additions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / CENSUS)
    args = parser.parse_args()
    report = transition_census(ROOT, BASELINES["core"][1])
    write_json(args.output, report)
    counts = report["transition_counts"]
    print(f"Verified {counts['retained']} retained and {counts['added']} authorized SDLC transitions")


if __name__ == "__main__":
    main()
