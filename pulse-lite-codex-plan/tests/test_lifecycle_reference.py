"""Focused 2.0-plan lifecycle/self-answer cases, without a running service."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from lifecycle import LifecycleConflict, transition, validate_material_edit, validate_message_reply
from progress import apply_report, build_guide
from test_progress_reference import fixture, completed_fixture, correction_fixture


def discovery(status="draft"):
    return {"id": "dis-1", "status": status, "revision": 1, "archived": False, "created_by": "agent-1"}


def complete_guide(state, target_type, target_id):
    return build_guide(state, target_type=target_type, target_id=target_id)


class LifecycleCases(unittest.TestCase):
    def test_discovery_same_agent_can_evaluate_and_complete(self):
        item = transition(discovery(), target_type="discovery", action="evaluate", expected_revision=1)
        self.assertEqual(item["status"], "evaluate")
        item = transition(item, target_type="discovery", action="complete", expected_revision=2)
        self.assertEqual(item["status"], "done")
        self.assertEqual(item["created_by"], "agent-1")

    def test_discovery_cannot_skip_evaluate(self):
        with self.assertRaisesRegex(LifecycleConflict, "invalid_transition"):
            transition(discovery(), target_type="discovery", action="complete", expected_revision=1)

    def test_discovery_revise_returns_to_editable_draft(self):
        item = transition(discovery("evaluate"), target_type="discovery", action="revise", expected_revision=1)
        self.assertEqual(item["status"], "draft")
        self.assertTrue(validate_material_edit(item, target_type="discovery", material=True))

    def test_discovery_cancel_and_reopen_from_both_nonterminal_stages(self):
        for stage in ("draft", "evaluate"):
            item = transition(discovery(stage), target_type="discovery", action="cancel", expected_revision=1, reason="Recorte substituído")
            self.assertEqual(item["status"], "cancelled")
            item = transition(item, target_type="discovery", action="reopen", expected_revision=2)
            self.assertEqual(item["status"], "draft")

    def test_spec_follows_draft_evaluate_in_progress_done(self):
        state = completed_fixture()
        state["spec"].update(status="draft", created_by="agent-1")
        for action, status in [("evaluate", "evaluate"), ("start", "in_progress"), ("complete", "done")]:
            state["spec"] = transition(state["spec"], target_type="spec", action=action,
                expected_revision=state["spec"]["revision"], guide=complete_guide(state, "spec", "sp-1"))
            self.assertEqual(state["spec"]["status"], status)
        self.assertEqual(state["spec"]["created_by"], "agent-1")

    def test_spec_start_only_from_evaluate(self):
        for stage in ("draft", "in_progress", "done", "cancelled"):
            item = {"id": "sp-1", "status": stage, "revision": 1, "archived": False}
            with self.assertRaisesRegex(LifecycleConflict, "invalid_transition"):
                transition(item, target_type="spec", action="start", expected_revision=1)

    def test_spec_cannot_complete_from_draft_or_evaluate_even_at_100(self):
        for stage in ("draft", "evaluate"):
            state = completed_fixture(); state["spec"]["status"] = stage
            guide = complete_guide(state, "spec", "sp-1")
            self.assertEqual(guide["status"], "complete")
            with self.assertRaisesRegex(LifecycleConflict, "invalid_transition"):
                transition(state["spec"], target_type="spec", action="complete", expected_revision=1, guide=guide)

    def test_spec_revise_only_from_evaluate(self):
        for stage in ("draft", "in_progress", "done", "cancelled"):
            item = {"id": "sp-1", "status": stage, "revision": 1, "archived": False}
            with self.assertRaisesRegex(LifecycleConflict, "invalid_transition"):
                transition(item, target_type="spec", action="revise", expected_revision=1)
        item = {"id": "sp-1", "status": "evaluate", "revision": 1, "archived": False}
        self.assertEqual(transition(item, target_type="spec", action="revise", expected_revision=1)["status"], "draft")

    def test_spec_cancel_from_nonterminal_and_reopen_to_in_progress(self):
        for stage in ("draft", "evaluate", "in_progress"):
            item = {"id": "sp-1", "status": stage, "revision": 1, "archived": False}
            item = transition(item, target_type="spec", action="cancel", expected_revision=1, reason="Adiado")
            self.assertEqual(item["status"], "cancelled")
            self.assertEqual(transition(item, target_type="spec", action="reopen", expected_revision=2)["status"], "in_progress")
        item = {"id": "sp-1", "status": "done", "revision": 1, "archived": False}
        self.assertEqual(transition(item, target_type="spec", action="reopen", expected_revision=1)["status"], "in_progress")

    def test_card_has_no_evaluate_or_revise_step(self):
        item = fixture()["cards"][0]
        for action in ("evaluate", "revise"):
            with self.assertRaisesRegex(LifecycleConflict, "invalid_transition"):
                transition(item, target_type="card", action=action, expected_revision=1, spec_status="in_progress")

    def test_card_start_requires_spec_in_progress(self):
        item = fixture()["cards"][0]; item["status"] = "not_started"
        for stage in ("draft", "evaluate", "done"):
            with self.assertRaisesRegex(LifecycleConflict, "start_spec_before_execution"):
                transition(item, target_type="card", action="start", expected_revision=1, spec_status=stage)
        self.assertEqual(transition(item, target_type="card", action="start", expected_revision=1, spec_status="in_progress")["status"], "in_progress")

    def test_card_can_complete_directly_from_not_started_or_blocked(self):
        for stage in ("not_started", "blocked"):
            state = completed_fixture(); state["cards"][0].update(status=stage, blocked_reason="Impedimento já resolvido")
            guide = complete_guide(state, "card", "ca-1")
            card = transition(state["cards"][0], target_type="card", action="complete", expected_revision=1, spec_status="in_progress", guide=guide)
            self.assertEqual(card["status"], "done")
            self.assertIsNone(card["blocked_reason"])

    def test_card_completion_rejects_real_pending_work(self):
        state = fixture()
        with self.assertRaisesRegex(LifecycleConflict, "pending_work"):
            transition(state["cards"][0], target_type="card", action="complete", expected_revision=1, spec_status="in_progress", guide=complete_guide(state, "card", "ca-1"))

    def test_bug_completion_checks_assumed_original_pending(self):
        state = correction_fixture()
        state["criteria"][-1]["implementation"] = "done"
        state["scenarios"][-1]["result"] = "passed"
        guide = complete_guide(state, "card", "bug-1")
        self.assertEqual(guide["implementation"]["percent"], 100)
        self.assertEqual(guide["validation"]["percent"], 100)
        with self.assertRaisesRegex(LifecycleConflict, "pending_work"):
            transition(state["cards"][-1], target_type="card", action="complete", expected_revision=1, spec_status="in_progress", guide=guide)

    def test_bug_can_complete_after_corrective_report_without_reopening_original(self):
        state = apply_report(correction_fixture(), card_id="bug-1", expected_revision=1,
            implementation=[{"criterion_id": key, "status": "done"} for key in ("ac-1", "ac-fix")],
            validation=[{"scenario_id": key, "status": "passed"} for key in ("sc-1", "sc-2", "sc-fix")])
        bug = transition(state["cards"][-1], target_type="card", action="complete", expected_revision=2, spec_status="in_progress", guide=complete_guide(state, "card", "bug-1"))
        self.assertEqual(bug["status"], "done")
        self.assertEqual(state["cards"][0]["status"], "done")
        self.assertEqual(state["criteria"][0]["card_id"], "ca-1")

    def test_evaluate_blocks_material_parent_and_tree_edits(self):
        evaluated = {"id": "sp-1", "status": "evaluate", "revision": 1}
        with self.assertRaisesRegex(LifecycleConflict, "revise_before_material_edit"):
            validate_material_edit(evaluated, target_type="spec", material=True)
        for kind in ("requirement", "criterion", "scenario", "card", "relation"):
            with self.assertRaisesRegex(LifecycleConflict, "revise_before_material_edit"):
                validate_material_edit({"status": "active"}, target_type=kind, material=True, ancestors=[evaluated])

    def test_evaluate_allows_presentation_notes_questions_and_answers(self):
        evaluated = {"id": "sp-1", "status": "evaluate", "revision": 1}
        for kind in ("spec", "message", "card"):
            self.assertTrue(validate_material_edit({"status": "active"}, target_type=kind, material=False, ancestors=[evaluated]))

    def test_revise_reenables_material_tree_edits(self):
        evaluated = {"id": "sp-1", "status": "evaluate", "revision": 1, "archived": False}
        draft = transition(evaluated, target_type="spec", action="revise", expected_revision=1)
        self.assertTrue(validate_material_edit({"status": "active"}, target_type="criterion", material=True, ancestors=[draft]))

    def test_done_direct_material_edit_requires_reopen(self):
        for kind in ("spec", "card", "discovery"):
            with self.assertRaisesRegex(LifecycleConflict, "reopen_before_material_edit"):
                validate_material_edit({"status": "done"}, target_type=kind, material=True)
            self.assertTrue(validate_material_edit({"status": "done"}, target_type=kind, material=False))

    def test_question_author_can_answer_own_question(self):
        question = {"id": "q-1", "kind": "question", "project_id": "pr-1", "subject_ref": "pulse-lite://projects/pr-1/specs/sp-1", "created_by": "agent-1"}
        answer = {"kind": "answer", "reply_to": "q-1", "project_id": "pr-1", "subject_ref": question["subject_ref"], "created_by": "agent-1"}
        self.assertTrue(validate_message_reply(question, answer))
        answer["created_by"] = "agent-2"
        self.assertTrue(validate_message_reply(question, answer))

    def test_answer_still_requires_existing_question_in_same_context(self):
        question = {"id": "q-1", "kind": "question", "project_id": "pr-1", "subject_ref": "pulse-lite://projects/pr-1/specs/sp-1"}
        answer = {"kind": "answer", "reply_to": "q-1", "project_id": "pr-1", "subject_ref": question["subject_ref"]}
        for key, value in [("project_id", "pr-2"), ("subject_ref", "pulse-lite://projects/pr-1/specs/sp-2"), ("reply_to", "q-2")]:
            invalid = {**answer, key: value}
            with self.assertRaises(LifecycleConflict):
                validate_message_reply(question, invalid)
        with self.assertRaisesRegex(LifecycleConflict, "reply_to_must_be_question"):
            validate_message_reply({**question, "kind": "note"}, answer)

    def test_archive_restore_preserves_prior_state_without_reopen(self):
        item = {"id": "ca-1", "status": "done", "revision": 1, "archived": False}
        archived = transition(item, target_type="card", action="archive", expected_revision=1)
        self.assertEqual(archived["status"], "done")
        self.assertTrue(archived["archived"])
        restored = transition(archived, target_type="card", action="restore", expected_revision=2)
        self.assertEqual(restored["status"], "done")
        self.assertFalse(restored["archived"])

    def test_revision_inactivity_and_reason_checks_are_not_author_checks(self):
        item = {"id": "ca-1", "status": "in_progress", "revision": 2, "archived": False, "created_by": "agent-1"}
        with self.assertRaisesRegex(LifecycleConflict, "revision_conflict"):
            transition(item, target_type="card", action="block", expected_revision=1, reason="Blocked")
        with self.assertRaisesRegex(LifecycleConflict, "reason_required"):
            transition(item, target_type="card", action="block", expected_revision=2)
        with self.assertRaisesRegex(LifecycleConflict, "inactive_target"):
            transition(item, target_type="card", action="block", expected_revision=2, reason="Blocked", ancestors_inactive=True)
        blocked = transition(item, target_type="card", action="block", expected_revision=2, reason="Ambiente indisponível")
        self.assertEqual(blocked["status"], "blocked")

    def test_complete_requires_current_internal_guide(self):
        state = completed_fixture(); state["cards"][0]["status"] = "in_progress"
        guide = complete_guide(state, "card", "ca-1")
        guide["target"]["revision"] = 99
        with self.assertRaisesRegex(LifecycleConflict, "current_internal_guide_required"):
            transition(state["cards"][0], target_type="card", action="complete", expected_revision=1, spec_status="in_progress", guide=guide)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LifecycleCases)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    report = {"scope": "Pure lifecycle, evaluated-tree edit and question-context predicates. No service, SQL, MCP, RBAC, harness or model execution.",
              "tests_run": result.testsRun, "passed": result.testsRun - len(result.failures) - len(result.errors),
              "failures": len(result.failures), "errors": len(result.errors),
              "test_names": sorted(name for name in dir(LifecycleCases) if name.startswith("test_"))}
    (ROOT / "tests/lifecycle-reference-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
