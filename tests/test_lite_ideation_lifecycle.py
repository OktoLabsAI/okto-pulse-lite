from core.domain.enums import IdeationStatus, RefinementStatus
from core.domain.code_traceability import CodeTraceabilitySubjectType
from core.domain.pending_qa import planning_qa_transition_requires_answers
from core.domain.permissions import (
    LITE_IDEATION_PERMISSION_INTRODUCTION_V1,
    LITE_IDEATION_REVIEW_EXIT_PERMISSION_V1,
    LITE_REFINEMENT_PERMISSION_INTRODUCTION_V1,
    LITE_REFINEMENT_EVALUATE_PERMISSION_INTRODUCTION_V1,
    SDLC_TRANSITION_PERMISSION_INTRODUCTION_V1,
)
from core.domain.sdlc_registry import transition_contracts, transition_map, transition_permission_flag
from core.services.code_traceability_gate import phases_for_transition


def test_ideation_can_enter_evaluation_and_return_to_draft():
    moves = transition_map("ideation")
    assert set(moves[IdeationStatus.DRAFT]) == {IdeationStatus.EVALUATING, IdeationStatus.CANCELLED}
    assert set(moves[IdeationStatus.EVALUATING]) == {IdeationStatus.DRAFT, IdeationStatus.DONE, IdeationStatus.CANCELLED}
    assert IdeationStatus.EVALUATING in moves[IdeationStatus.REVIEW]
    assert IdeationStatus.EVALUATING in moves[IdeationStatus.APPROVED]
    assert all(not {IdeationStatus.REVIEW, IdeationStatus.APPROVED}.intersection(targets) for targets in moves.values())
    assert planning_qa_transition_requires_answers("ideation", IdeationStatus.EVALUATING)


def test_ideation_completion_reuses_structural_gates():
    edge = next(item for item in transition_contracts("ideation", "evaluating") if item.to_status == "done")
    assert edge.gate == "ideation_done"
    assert {"ambiguity_gate_ready", "resource_gate_ready"} <= set(edge.preconditions)
    assert not edge.policy_compliance


def test_new_transitions_use_a_separate_permission_generation():
    introduced = LITE_IDEATION_PERMISSION_INTRODUCTION_V1
    expected = {
        transition_permission_flag("ideation", "draft", "evaluating"),
        transition_permission_flag("ideation", "evaluating", "draft"),
    }
    assert set(introduced.leaves) == expected
    assert set(introduced.leaves).isdisjoint(SDLC_TRANSITION_PERMISSION_INTRODUCTION_V1.leaves)
    assert set(dict(introduced.preset_grants)["Spec"]) == expected
    assert LITE_IDEATION_REVIEW_EXIT_PERMISSION_V1.leaves == (
        transition_permission_flag("ideation", "review", "evaluating"),
    )


def test_refinement_goes_directly_to_evaluate_and_preserves_legacy_exits():
    moves = transition_map("refinement")
    assert set(moves[RefinementStatus.DRAFT]) == {RefinementStatus.EVALUATING, RefinementStatus.CANCELLED}
    assert set(moves[RefinementStatus.EVALUATING]) == {
        RefinementStatus.DRAFT, RefinementStatus.DONE, RefinementStatus.CANCELLED,
    }
    assert all(not {RefinementStatus.REVIEW, RefinementStatus.APPROVED}.intersection(targets) for targets in moves.values())
    assert RefinementStatus.EVALUATING in moves[RefinementStatus.REVIEW]
    assert RefinementStatus.EVALUATING in moves[RefinementStatus.APPROVED]
    assert transition_permission_flag("refinement", "evaluating", "done") in LITE_REFINEMENT_EVALUATE_PERMISSION_INTRODUCTION_V1.leaves

    direct = next(edge for edge in transition_contracts("refinement", "review") if edge.to_status == "done")
    approved = next(edge for edge in transition_contracts("refinement", "approved") if edge.to_status == "done")
    evaluating = next(edge for edge in transition_contracts("refinement", "evaluating") if edge.to_status == "done")
    assert direct == approved == evaluating
    assert planning_qa_transition_requires_answers("refinement", "done")
    assert phases_for_transition(CodeTraceabilitySubjectType.REFINEMENT, "evaluating", "done") == (
        phases_for_transition(CodeTraceabilitySubjectType.REFINEMENT, "approved", "done")
    )
    leaf = transition_permission_flag("refinement", "review", "done")
    assert LITE_REFINEMENT_PERMISSION_INTRODUCTION_V1.leaves == (leaf,)
    assert leaf not in SDLC_TRANSITION_PERMISSION_INTRODUCTION_V1.leaves


def test_local_user_can_resolve_own_qa_and_revise_an_evaluating_ideation(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from pulse_lite.main import create_community_app

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "pulse-home"))
    monkeypatch.setenv("KG_EMBEDDING_MODE", "stub")
    monkeypatch.setenv("KG_CLEANUP_ENABLED", "false")
    for key in ("DATABASE_URL", "KG_BASE_DIR", "UPLOAD_DIR", "METRICS_DIR"):
        monkeypatch.delenv(key, raising=False)

    def checked(response, status=200):
        assert response.status_code == status, response.text
        return response.json()

    with TestClient(create_community_app()) as client:
        board = checked(client.post("/api/v1/boards", json={
            "name": "Lifecycle test", "settings": {
                "allow_agent_self_answering": False,
                "require_full_context_for_critical_actions": False,
            },
        }), 201)
        target = checked(client.post(f"/api/v1/boards/{board['id']}/ideations", json={
            "title": "Show current model results",
        }), 201)
        path = f"/api/v1/ideations/{target['id']}"
        choices = [{"id": "current", "label": "Current revision", "recommended": True},
                   {"id": "all", "label": "All revisions"}]
        question = checked(client.post(path + "/qa", json={
            "question": "Which results qualify?",
            "question_type": "choice", "choices": choices, "allow_free_text": True,
        }), 201)
        assert question["allow_free_text"] and question["choices"][0]["recommended"]
        answered = checked(client.post(
            path + f"/qa/{question['id']}/answer",
            json={"selected": ["current"], "answer": "Include only complete results."},
        ))
        assert answered["answered_at"]
        response = checked(client.post(path + "/move", json={"status": "evaluating"}))
        assert response["status"] == "evaluating"
        reopened = checked(client.post(path + "/move", json={"status": "draft"}))
        assert reopened["status"] == "draft"
        assert reopened["edition"] == target["edition"] + 1
        qa = checked(client.get(path + "/qa"))
        assert [item["id"] for item in qa] == [question["id"]]

        checked(client.post(path + "/move", json={"status": "review"}), 400)
        checked(client.post(path + "/move", json={"status": "evaluating"}))
        checked(client.post(path + "/move", json={"status": "done"}))

        refinement = checked(client.post(path + "/refinements", json={
            "ideation_id": target["id"],
            "title": "Refine model-result display",
            "in_scope": ["Show the result for the current revision"],
            "delivery_context": "greenfield",
        }), 201)
        refinement_path = f"/api/v1/refinements/{refinement['id']}"
        checked(client.patch(f"/api/v1/boards/{board['id']}", json={
            "settings": {"require_refinement_ambiguity_gate": True},
        }))
        checked(client.post(refinement_path + "/move", json={"status": "review"}), 400)
        evaluating = checked(client.post(refinement_path + "/move", json={"status": "evaluating"}))
        blocked = checked(client.post(refinement_path + "/move", json={"status": "done"}), 400)
        assert "no current ambiguity assessment exists" in blocked["detail"]
        assert checked(client.get(refinement_path))["status"] == "evaluating"

        assessment = checked(client.post(refinement_path + "/quality-assessments", json={
            "assessment_kind": "ambiguity",
            "idempotency_key": "assess-refinement-in-evaluate",
            "expected_subject_version": evaluating["version"],
            "expected_subject_edition": evaluating["edition"],
            "expected_head_revision": 0,
            "assessment": {"score": 0, "summary": "The result label is specified."},
        }), 201)
        assert assessment["subject_edition"] == evaluating["edition"]
        finished = checked(client.post(refinement_path + "/move", json={"status": "done"}))
        assert finished["status"] == "done"
        assert finished["edition"] == refinement["edition"]
        assert checked(client.get(refinement_path + "/snapshots"))
