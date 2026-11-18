"""Focused executable examples of progress semantics; no backend/model tests."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference"))
from progress import apply_report, build_guide, mark_criterion_changed, mark_scenario_changed, add_fixture_item, retire_fixture_correction, ProgressConflict
from lifecycle import LifecycleConflict


def fixture():
    return {
        "spec": {"id": "sp-1", "project_id": "pr-1", "revision": 1, "status": "in_progress", "archived": False},
        "cards": [
            {"id": "ca-1", "revision": 1, "status": "in_progress", "archived": False},
            {"id": "ca-2", "revision": 1, "status": "in_progress", "archived": False},
        ],
        "requirements": [{"id": "rq-1"}],
        "criteria": [
            {"id": "ac-1", "requirement_id": "rq-1", "card_id": "ca-1", "implementation": "done"},
            {"id": "ac-2", "requirement_id": "rq-1", "card_id": "ca-2", "implementation": "not_started"},
        ],
        "scenarios": [
            {"id": "sc-1", "criterion_ids": ["ac-1"], "result": "passed", "stale": False},
            {"id": "sc-2", "criterion_ids": ["ac-1", "ac-2"], "result": "not_run", "stale": False},
        ],
        "history": [],
    }


def completed_fixture():
    state = fixture()
    for card in state["cards"]:
        card["status"] = "done"
    for criterion in state["criteria"]:
        criterion["implementation"] = "done"
    for scenario in state["scenarios"]:
        scenario["result"] = "passed"
    return state


def correction_fixture():
    """Observed original regression plus a separate explicit corrective Bug."""
    state = completed_fixture()
    state["cards"].append({"id": "bug-1", "kind": "bug", "status": "not_started", "revision": 1, "archived": False})
    state["criteria"].append({"id": "ac-fix", "requirement_id": "rq-1", "card_id": "bug-1", "implementation": "not_started"})
    state["scenarios"].append({"id": "sc-fix", "criterion_ids": ["ac-1", "ac-fix"], "result": "not_run", "stale": False})
    state["relations"] = [{"id": "rel-fix", "kind": "corrects", "status": "active",
                           "source_ref": "pulse-lite://projects/pr-1/cards/bug-1",
                           "target_ref": "pulse-lite://projects/pr-1/criteria/ac-1"}]
    state["criteria"][0]["implementation"] = "in_progress"
    state["scenarios"][0]["result"] = "failed"
    state["scenarios"][1]["stale"] = True
    return state


class ProgressCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = json.loads((ROOT / "design/guide.output.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        cls.validator = Draft202012Validator(schema)

    def guide(self, state, kind="spec", key="sp-1", **options):
        result = build_guide(state, target_type=kind, target_id=key, **options)
        self.validator.validate(result)
        self.assertLessEqual(len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()), 8192)
        if result["implementation"]["status"] == "known":
            m = result["implementation"]
            self.assertEqual(m["percent"], 100 * m["done"] // m["total"])
        if result["validation"]["status"] == "known":
            m = result["validation"]
            self.assertEqual(m["total"], sum(m[k] for k in ("passed", "failed", "blocked", "not_run", "stale")))
            self.assertEqual(m["percent"], 100 * m["passed"] // m["total"])
        return result

    def test_spec_unique_counts(self):
        value = self.guide(fixture())
        self.assertEqual(value["implementation"]["percent"], 50)
        self.assertEqual(value["validation"]["percent"], 50)
        self.assertEqual(value["validation"]["total"], 2)

    def test_card_population_uses_related_scenarios(self):
        state = fixture()
        one = self.guide(state, "card", "ca-1")
        two = self.guide(state, "card", "ca-2")
        self.assertEqual(one["validation"]["total"], 2)
        self.assertEqual(two["validation"]["total"], 1)
        self.assertEqual(self.guide(state)["validation"]["total"], 2)

    def test_no_average_of_card_percentages(self):
        state = fixture()
        for index in range(3, 11):
            state["criteria"].append({"id": f"ac-{index}", "card_id": "ca-2", "implementation": "not_started", "requirement_id": "rq-1"})
        self.assertEqual(self.guide(state)["implementation"]["percent"], 10)

    def test_unassigned_criterion_stays_in_denominator(self):
        state = fixture()
        state["criteria"][1]["card_id"] = None
        value = self.guide(state, limit=10)
        self.assertEqual(value["implementation"]["total"], 2)
        self.assertIn("criterion_unassigned", {item["code"] for item in value["pending"]})

    def test_done_unassigned_criterion_still_structural_pending(self):
        state = fixture()
        state["criteria"][1].update(card_id=None, implementation="done")
        state["scenarios"][1]["result"] = "passed"
        for card in state["cards"]:
            card["status"] = "done"
        value = self.guide(state)
        self.assertEqual(value["implementation"]["percent"], 100)
        self.assertEqual(value["validation"]["percent"], 100)
        self.assertEqual(value["status"], "pending")

    def test_missing_scenario_does_not_disappear(self):
        state = fixture()
        state["criteria"][1]["implementation"] = "done"
        state["scenarios"].pop()
        for card in state["cards"]:
            card["status"] = "done"
        value = self.guide(state)
        self.assertEqual(value["validation"]["percent"], 100)
        self.assertEqual(value["status"], "pending")
        self.assertIn("scenario_missing", {item["code"] for item in value["pending"]})

    def test_zero_active_population_unknown(self):
        state = fixture()
        state["criteria"] = []
        state["scenarios"] = []
        value = self.guide(state)
        self.assertEqual(value["status"], "unknown")
        self.assertIsNone(value["implementation"]["percent"])
        self.assertIsNone(value["validation"]["percent"])

    def test_new_spec_without_requirements_guides_requirement_first(self):
        state = fixture()
        state["requirements"] = []
        state["criteria"] = []
        state["scenarios"] = []
        state["cards"] = []
        value = self.guide(state)
        self.assertEqual(value["status"], "unknown")
        self.assertEqual(value["next_actions"][0]["tool"], "pulse_requirement_save")

    def test_unavailable_population_not_zero(self):
        state = fixture()
        state["population_available"] = False
        value = self.guide(state)
        self.assertIsNone(value["pending_count"])
        self.assertIsNone(value["implementation"]["total"])
        self.assertEqual(value["status"], "unknown")

    def test_inactive_never_complete(self):
        state = fixture()
        state["spec"]["status"] = "cancelled"
        value = self.guide(state)
        self.assertEqual(value["status"], "inactive")
        self.assertEqual(value["next_actions"], [])

    def test_archived_overlay_keeps_workflow_status(self):
        state = fixture()
        state["spec"]["archived"] = True
        value = self.guide(state)
        self.assertEqual(value["target"]["workflow_status"], "in_progress")
        self.assertTrue(value["target"]["archived"])
        self.assertEqual(value["status"], "inactive")

    def test_empty_inactive_not_applicable(self):
        state = fixture()
        state["criteria"] = []
        state["scenarios"] = []
        state["spec"]["archived"] = True
        value = self.guide(state)
        self.assertEqual(value["implementation"]["status"], "not_applicable")
        self.assertIsNone(value["implementation"]["percent"])

    def test_spec_counts_criteria_on_cancelled_card(self):
        state = fixture()
        state["cards"][1]["status"] = "cancelled"
        value = self.guide(state, limit=10)
        self.assertEqual(value["implementation"]["total"], 2)
        self.assertIn("criterion_owner_inactive", {item["code"] for item in value["pending"]})

    def test_failed_blocked_not_run_and_stale_not_passed(self):
        state = fixture()
        state["scenarios"] = [
            {"id": f"sc-{index}", "criterion_ids": ["ac-1"], "result": status, "stale": stale}
            for index, (status, stale) in enumerate([("passed", False), ("failed", False), ("blocked", False), ("not_run", False), ("passed", True)])
        ]
        value = self.guide(state)
        self.assertEqual(value["validation"]["percent"], 20)
        self.assertEqual(value["validation"]["stale"], 1)

    def test_pass_before_implementation_is_allowed(self):
        state = apply_report(fixture(), card_id="ca-2", expected_revision=1, validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="TDD/check result")
        value = self.guide(state)
        self.assertEqual(value["implementation"]["percent"], 50)
        self.assertEqual(value["validation"]["percent"], 100)
        self.assertEqual(value["status"], "pending")

    def test_implementation_change_invalidates_prior_result(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "in_progress"}], summary="Rework")
        self.assertEqual(self.guide(state)["validation"]["stale"], 1)

    def test_done_and_pass_in_same_atomic_report_are_current(self):
        state = apply_report(fixture(), card_id="ca-2", expected_revision=1, implementation=[{"criterion_id": "ac-2", "status": "done"}], validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="Finished")
        value = self.guide(state)
        self.assertEqual(value["implementation"]["percent"], 100)
        self.assertEqual(value["validation"]["percent"], 100)
        self.assertEqual(value["validation"]["stale"], 0)
        self.assertEqual(value["status"], "pending")  # explicit Card completion remains

    def test_same_status_noop_preserves_pass(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}], summary="Unchanged")
        self.assertEqual(self.guide(state)["validation"]["passed"], 1)
        self.assertEqual(self.guide(state)["validation"]["stale"], 0)

    def test_summary_only_preserves_all_current_results(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, summary="Handoff note")
        self.assertEqual(self.guide(state)["validation"]["passed"], 1)

    def test_partial_report_preserves_other_subjects(self):
        state = apply_report(fixture(), card_id="ca-2", expected_revision=1, implementation=[{"criterion_id": "ac-2", "status": "in_progress"}], summary="Started")
        self.assertEqual(state["criteria"][0]["implementation"], "done")
        self.assertEqual(state["scenarios"][0]["result"], "passed")

    def test_invalid_batch_changes_nothing(self):
        state = fixture()
        before = deepcopy(state)
        with self.assertRaisesRegex(ValueError, "criterion_not_owned"):
            apply_report(state, card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "in_progress"}, {"criterion_id": "ac-2", "status": "done"}], summary="Bad owner")
        self.assertEqual(state, before)

    def test_duplicate_subject_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate_subject"):
            apply_report(fixture(), card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}] * 2, summary="Duplicate")

    def test_stale_revision_rejected(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, summary="First")
        with self.assertRaisesRegex(ProgressConflict, "revision_conflict"):
            apply_report(state, card_id="ca-1", expected_revision=1, summary="Second")

    def test_shared_scenario_bumps_all_affected_cards(self):
        state = apply_report(fixture(), card_id="ca-2", expected_revision=1, validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="Shared")
        self.assertEqual([card["revision"] for card in state["cards"]], [2, 2])
        with self.assertRaises(ProgressConflict):
            apply_report(state, card_id="ca-1", expected_revision=1, summary="Old context")

    def test_identical_replay_does_not_duplicate_history(self):
        arguments = {"card_id": "ca-1", "expected_revision": 1, "summary": "One", "request_id": "request-1"}
        state = apply_report(fixture(), **arguments)
        replay = apply_report(state, **arguments)
        self.assertEqual(replay, state)
        self.assertEqual(len(replay["history"]), 1)

    def test_replay_after_later_update_does_not_restore_old_state(self):
        arguments = {"card_id": "ca-1", "expected_revision": 1, "summary": "One", "request_id": "request-1"}
        state = apply_report(fixture(), **arguments)
        later = apply_report(state, card_id="ca-1", expected_revision=2, summary="Two")
        self.assertEqual(apply_report(later, **arguments), later)

    def test_request_key_conflict(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, summary="One", request_id="request-1")
        with self.assertRaisesRegex(ProgressConflict, "request_id_conflict"):
            apply_report(state, card_id="ca-1", expected_revision=1, summary="Different", request_id="request-1")

    def test_later_failed_result_supersedes_current_pass_keeps_history(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-1", "status": "failed"}], summary="Regression")
        self.assertEqual(self.guide(state)["validation"]["passed"], 0)
        self.assertEqual(self.guide(state)["validation"]["failed"], 1)
        self.assertEqual(len(state["history"]), 1)

    def test_criterion_semantic_edit_resets_implementation_and_validation(self):
        state = mark_criterion_changed(fixture(), "ac-1")
        value = self.guide(state)
        self.assertEqual(value["implementation"]["done"], 0)
        self.assertEqual(value["validation"]["stale"], 1)

    def test_scenario_edit_does_not_reset_implementation(self):
        state = mark_scenario_changed(fixture(), "sc-1")
        value = self.guide(state)
        self.assertEqual(value["implementation"]["done"], 1)
        self.assertEqual(value["validation"]["stale"], 1)

    def test_retiring_last_scenario_creates_missing_structure(self):
        state = fixture()
        for scenario in state["scenarios"]:
            scenario["retired"] = True
        value = self.guide(state, limit=10)
        self.assertIsNone(value["validation"]["percent"])
        self.assertIn("scenario_missing", {item["code"] for item in value["pending"]})

    def test_paginated_totals_and_diagnostics_match_full_population(self):
        state = fixture()
        pages = [self.guide(state, limit=2, offset=offset) for offset in (0, 2)]
        total = pages[0]["pending_count"]
        self.assertEqual(total, 4)
        self.assertEqual(pages[1]["pending_count"], total)
        self.assertEqual(len({item["id"] for page in pages for item in page["pending"]}), total)
        self.assertEqual(pages[0]["implementation"], pages[1]["implementation"])
        self.assertFalse(pages[1]["page"]["has_more"])
        self.assertEqual(pages[1]["status"], "pending")

    def test_cursor_expired_on_scope_change(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, summary="Changed")
        with self.assertRaisesRegex(ProgressConflict, "cursor_expired"):
            self.guide(state, scope_revision=1)

    def test_complete_card_needs_no_human_and_does_not_auto_transition(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="Checks")
        value = self.guide(state, "card", "ca-1")
        self.assertEqual(value["status"], "complete")
        self.assertEqual(value["target"]["workflow_status"], "in_progress")
        self.assertEqual(value["pending_count"], 0)
        self.assertEqual(value["next_actions"][0]["tool"], "pulse_transition")
        self.assertEqual(value["next_actions"][0]["kind"], "transition")

    def test_complete_blocked_card_guides_direct_completion(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="Checks")
        state["cards"][0]["status"] = "blocked"
        value = self.guide(state, "card", "ca-1")
        self.assertEqual(value["status"], "complete")
        self.assertEqual(value["next_actions"][0]["kind"], "transition")
        self.assertIn("complete", value["next_actions"][0]["summary"])

    def test_done_card_guide_has_no_completion_action(self):
        state = apply_report(fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-2", "status": "passed"}], summary="Checks")
        state["cards"][0]["status"] = "done"
        value = self.guide(state, "card", "ca-1")
        self.assertEqual(value["status"], "complete")
        self.assertEqual(value["next_actions"], [])

    def test_done_target_with_material_pending_guides_reopen_first(self):
        for kind, key in [("card", "ca-1"), ("spec", "sp-1")]:
            state = fixture()
            state["cards"][0]["status"] = "done"
            state["spec"]["status"] = "done"
            state["criteria"][0]["implementation"] = "in_progress"
            value = self.guide(state, kind, key)
            self.assertEqual(value["status"], "pending")
            self.assertEqual(value["target"]["workflow_status"], "done")
            self.assertEqual(value["next_actions"][0]["kind"], "transition")
            self.assertEqual(value["next_actions"][0]["tool"], "pulse_transition")
            self.assertIn("reopen", value["next_actions"][0]["summary"])
            self.assertLessEqual(len(value["next_actions"]), 3)

    def test_spec_complete_requires_active_cards_done(self):
        state = fixture()
        for criterion in state["criteria"]:
            criterion["implementation"] = "done"
        for scenario in state["scenarios"]:
            scenario["result"] = "passed"
        self.assertEqual(self.guide(state)["status"], "pending")
        for card in state["cards"]:
            card["status"] = "done"
        value = self.guide(state)
        self.assertEqual(value["status"], "complete")
        self.assertEqual(value["next_actions"][0]["tool"], "pulse_transition")
        state["spec"]["status"] = "done"
        self.assertEqual(self.guide(state)["next_actions"], [])

    def test_floor_prevents_rounded_false_100(self):
        state = fixture()
        state["criteria"] = [{"id": f"ac-{index}", "card_id": "ca-1", "implementation": "done" if index < 2 else "in_progress"} for index in range(3)]
        self.assertEqual(self.guide(state)["implementation"]["percent"], 66)

    def test_corrective_bug_routes_original_work_without_reopen(self):
        state = correction_fixture()
        value = self.guide(state, "card", "ca-1", limit=10)
        self.assertEqual(value["status"], "pending")
        self.assertEqual(value["implementation"]["percent"], 0)
        self.assertEqual(value["validation"]["failed"], 1)
        self.assertEqual(value["validation"]["stale"], 1)
        self.assertEqual(value["target"]["workflow_status"], "done")
        self.assertTrue(all(item.get("correction_ref") == "pulse-lite://projects/pr-1/cards/bug-1" for item in value["pending"]))
        self.assertEqual(value["next_actions"][0]["subject_id"], "bug-1")
        self.assertEqual(value["next_actions"][0]["tool"], "pulse_next")
        self.assertFalse(any(item["kind"] == "transition" for item in value["next_actions"]))

    def test_bug_own_percentages_do_not_hide_original_obligations(self):
        state = correction_fixture()
        state["criteria"][-1]["implementation"] = "done"
        state["scenarios"][-1]["result"] = "passed"
        value = self.guide(state, "card", "bug-1", limit=10)
        self.assertEqual(value["implementation"]["total"], 1)
        self.assertEqual(value["implementation"]["percent"], 100)
        self.assertEqual(value["validation"]["total"], 1)
        self.assertEqual(value["validation"]["percent"], 100)
        self.assertEqual(value["status"], "pending")
        self.assertIn("ac-1", {item["subject_id"] for item in value["pending"]})
        self.assertIn("sc-1", {item["subject_id"] for item in value["pending"]})
        self.assertFalse(any("correction_ref" in item for item in value["pending"]))

    def test_bug_reports_own_and_original_without_ownership_transfer(self):
        state = apply_report(correction_fixture(), card_id="bug-1", expected_revision=1,
                             implementation=[{"criterion_id": "ac-1", "status": "done"}, {"criterion_id": "ac-fix", "status": "done"}],
                             validation=[{"scenario_id": key, "status": "passed"} for key in ("sc-1", "sc-2", "sc-fix")])
        self.assertEqual(state["criteria"][0]["card_id"], "ca-1")
        self.assertEqual(state["cards"][0]["status"], "done")
        self.assertEqual([card["revision"] for card in state["cards"]], [2, 2, 2])
        self.assertEqual(self.guide(state, "card", "bug-1")["status"], "complete")
        self.assertEqual(self.guide(state, "card", "ca-1")["status"], "complete")
        self.assertEqual(self.guide(state)["status"], "pending")  # Bug still not_started

    def test_bug_can_validate_original_scenario_via_corrects(self):
        state = apply_report(correction_fixture(), card_id="bug-1", expected_revision=1,
                             validation=[{"scenario_id": "sc-1", "status": "passed"}])
        self.assertEqual(state["scenarios"][0]["result"], "passed")
        self.assertEqual(self.guide(state, "card", "bug-1")["validation"]["passed"], 0)

    def test_bug_without_explicit_corrects_cannot_report_foreign_criterion(self):
        state = correction_fixture(); state["relations"] = []
        with self.assertRaisesRegex(ValueError, "criterion_not_owned"):
            apply_report(state, card_id="bug-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}])

    def test_task_cannot_gain_corrective_scope_from_invalid_link(self):
        state = correction_fixture(); state["cards"][-1]["kind"] = "task"
        with self.assertRaisesRegex(ValueError, "criterion_not_owned"):
            apply_report(state, card_id="bug-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}])
        self.assertIn("reopen", self.guide(state, "card", "ca-1")["next_actions"][0]["summary"])

    def test_closed_or_archived_bug_does_not_hide_original_pending(self):
        for status, archived in [("done", False), ("cancelled", False), ("in_progress", True)]:
            state = correction_fixture()
            state["cards"][-1].update(status=status, archived=archived)
            value = self.guide(state, "card", "ca-1")
            self.assertEqual(value["status"], "pending")
            self.assertFalse(any("correction_ref" in item for item in value["pending"]))
            self.assertIn("reopen", value["next_actions"][0]["summary"])
            self.assertEqual(value["validation"]["failed"], 1)

    def test_inactive_ancestor_removes_effective_corrective_route(self):
        for ancestor in ("spec", "project"):
            state = correction_fixture()
            state.setdefault(ancestor, {})["archived"] = True
            value = self.guide(state, "card", "ca-1")
            self.assertEqual(value["status"], "inactive")
            self.assertEqual(value["next_actions"], [])
            self.assertFalse(any("correction_ref" in item for item in value["pending"]))

    def test_retiring_corrects_preserves_original_state_and_reexposes_action(self):
        before = correction_fixture()
        state = retire_fixture_correction(before, "rel-fix")
        self.assertEqual(state["criteria"], before["criteria"])
        self.assertEqual(state["scenarios"], before["scenarios"])
        self.assertEqual(state["criteria"][0]["card_id"], "ca-1")
        self.assertGreater(state["cards"][0]["revision"], before["cards"][0]["revision"])
        self.assertIn("reopen", self.guide(state, "card", "ca-1")["next_actions"][0]["summary"])

    def test_bug_without_original_can_complete_its_own_scope(self):
        state = correction_fixture(); state["relations"] = []
        state["criteria"][-1]["implementation"] = "done"
        state["scenarios"][-1].update(criterion_ids=["ac-fix"], result="passed")
        self.assertEqual(self.guide(state, "card", "bug-1")["status"], "complete")

    def test_corrective_report_bumps_original_owner_even_without_scenario(self):
        state = correction_fixture()
        state["scenarios"] = [{"id": "sc-fix", "criterion_ids": ["ac-fix"], "result": "not_run", "stale": False}]
        state = apply_report(state, card_id="bug-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}])
        self.assertEqual(state["cards"][0]["revision"], 2)
        self.assertEqual(state["cards"][-1]["revision"], 2)

    def test_original_validation_report_advances_corrector_revision(self):
        state = apply_report(correction_fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-1", "status": "passed"}])
        self.assertEqual(state["cards"][-1]["revision"], 2)
        with self.assertRaisesRegex(ProgressConflict, "revision_conflict"):
            apply_report(state, card_id="bug-1", expected_revision=1, summary="Old context")

    def test_new_task_expands_scope_preserving_previous_work(self):
        before = completed_fixture()
        before["history"] = [{"summary": "Previously completed work"}]
        state = add_fixture_item(before, "cards", {"id": "ca-new", "kind": "task"})
        state = add_fixture_item(state, "criteria", {"id": "ac-new", "requirement_id": "rq-1", "card_id": "ca-new"})
        state = add_fixture_item(state, "scenarios", {"id": "sc-new", "criterion_ids": ["ac-new"]})
        self.assertEqual(state["spec"]["status"], "in_progress")
        self.assertEqual(state["criteria"][:-1], before["criteria"])
        self.assertEqual(state["scenarios"][:-1], before["scenarios"])
        self.assertEqual(state["history"], before["history"])
        self.assertEqual(state["cards"][-1]["status"], "not_started")
        value = self.guide(state)
        self.assertEqual(value["implementation"]["percent"], 66)
        self.assertEqual(value["validation"]["percent"], 66)

    def test_new_bug_and_corrects_do_not_invent_failure_or_reset(self):
        before = completed_fixture()
        state = add_fixture_item(before, "cards", {"id": "bug-1", "kind": "bug"})
        state = add_fixture_item(state, "relations", {"id": "rel-fix", "kind": "corrects",
                 "source_ref": "pulse-lite://projects/pr-1/cards/bug-1", "target_ref": "pulse-lite://projects/pr-1/criteria/ac-1"})
        self.assertEqual(state["criteria"], before["criteria"])
        self.assertEqual(state["scenarios"], before["scenarios"])
        self.assertEqual(state["history"], before["history"])
        self.assertEqual(self.guide(state)["validation"]["failed"], 0)
        self.assertEqual(self.guide(state)["status"], "pending")

    def test_new_validation_only_scenario_needs_no_reopen_of_done_card(self):
        state = add_fixture_item(completed_fixture(), "scenarios", {"id": "sc-new", "criterion_ids": ["ac-1"]})
        value = self.guide(state, "card", "ca-1")
        self.assertEqual(value["implementation"]["percent"], 100)
        self.assertEqual(value["validation"]["percent"], 66)
        self.assertEqual(value["target"]["workflow_status"], "done")
        self.assertEqual(value["next_actions"][0]["kind"], "validate")
        state = apply_report(state, card_id="ca-1", expected_revision=2, validation=[{"scenario_id": "sc-new", "status": "passed"}])
        self.assertEqual(state["cards"][0]["status"], "done")
        self.assertEqual(state["spec"]["status"], "in_progress")
        self.assertEqual(self.guide(state, "card", "ca-1")["status"], "complete")

    def test_done_card_material_implementation_requires_reopen(self):
        state = completed_fixture()
        with self.assertRaisesRegex(ValueError, "reopen_before_material_implementation"):
            apply_report(state, card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "in_progress"}])
        unchanged = apply_report(state, card_id="ca-1", expected_revision=1, implementation=[{"criterion_id": "ac-1", "status": "done"}])
        self.assertEqual(unchanged["cards"][0]["status"], "done")

    def test_done_card_can_record_validation_failure_without_auto_reopen(self):
        state = apply_report(completed_fixture(), card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-1", "status": "failed"}])
        self.assertEqual(state["cards"][0]["status"], "done")
        self.assertEqual(self.guide(state, "card", "ca-1")["validation"]["failed"], 1)
        self.assertEqual(self.guide(state, "card", "ca-1")["status"], "pending")

    def test_scope_authoring_in_evaluate_requires_revise(self):
        state = completed_fixture(); state["spec"]["status"] = "evaluate"
        with self.assertRaisesRegex(LifecycleConflict, "revise_before_material_edit"):
            add_fixture_item(state, "scenarios", {"id": "sc-new", "criterion_ids": ["ac-1"]})

    def test_execution_before_spec_start_rejected_but_summary_allowed(self):
        for stage in ("draft", "evaluate"):
            state = fixture(); state["spec"]["status"] = stage
            with self.assertRaisesRegex(ValueError, "start_spec_before_execution"):
                apply_report(state, card_id="ca-1", expected_revision=1, validation=[{"scenario_id": "sc-1", "status": "passed"}])
            note = apply_report(state, card_id="ca-1", expected_revision=1, summary="Evaluation observation")
            self.assertEqual(note["spec"]["status"], stage)
            self.assertEqual(note["scenarios"], state["scenarios"])

    def test_report_does_not_require_card_start_or_move_workflow(self):
        state = fixture(); state["cards"][1]["status"] = "not_started"
        state = apply_report(state, card_id="ca-2", expected_revision=1,
                             implementation=[{"criterion_id": "ac-2", "status": "done"}],
                             validation=[{"scenario_id": "sc-2", "status": "passed"}])
        self.assertEqual(state["cards"][1]["status"], "not_started")
        self.assertEqual(self.guide(state, "card", "ca-2")["status"], "complete")

    def test_guide_suggests_only_legal_spec_stage_actions(self):
        for stage, action in [("draft", "evaluate"), ("evaluate", "start")]:
            state = completed_fixture(); state["spec"]["status"] = stage
            value = self.guide(state)
            self.assertIn(action, value["next_actions"][0]["summary"])
            self.assertNotIn("complete", value["next_actions"][0]["summary"])
        state = fixture(); state["spec"]["status"] = "evaluate"; state["criteria"] = []
        self.assertIn("revise", self.guide(state)["next_actions"][0]["summary"])

    def test_draft_structural_gap_does_not_suggest_execution_or_validation(self):
        state = fixture()
        state["spec"]["status"] = "draft"
        state["criteria"][0]["implementation"] = "in_progress"
        state["criteria"].append({"id": "ac-no-scenario", "requirement_id": "rq-1", "card_id": "ca-1", "implementation": "done"})
        state["scenarios"][0]["result"] = "failed"
        for kind, key in [("spec", "sp-1"), ("card", "ca-1")]:
            value = self.guide(state, kind, key, limit=10)
            self.assertEqual(sum(item["phase"] == "structure" for item in value["pending"]), 1)
            self.assertTrue(any(item["phase"] == "implementation" for item in value["pending"]))
            self.assertTrue(any(item["code"] == "validation_failed" for item in value["pending"]))
            self.assertTrue(value["next_actions"])
            self.assertTrue(all(item["kind"] in {"author", "inspect"} for item in value["next_actions"]))
            self.assertFalse(any(item["kind"] in {"implement", "validate", "transition"} for item in value["next_actions"]))

    def test_partial_correction_does_not_hide_uncovered_material_work(self):
        state = correction_fixture()
        state["criteria"][1].update(card_id="ca-1", implementation="in_progress")
        value = self.guide(state, "card", "ca-1", limit=10)
        self.assertIn("reopen", value["next_actions"][0]["summary"])
        uncovered = next(item for item in value["pending"] if item["subject_id"] == "ac-2")
        self.assertNotIn("correction_ref", uncovered)

    def test_multiple_correctors_have_stable_route_without_doublecount(self):
        state = correction_fixture()
        state["cards"].append({"id": "bug-0", "kind": "bug", "status": "in_progress", "revision": 1, "archived": False})
        state["relations"].append({"id": "rel-fix-0", "kind": "corrects", "status": "active",
                                  "source_ref": "pulse-lite://projects/pr-1/cards/bug-0", "target_ref": "pulse-lite://projects/pr-1/criteria/ac-1"})
        value = self.guide(state, "card", "ca-1")
        self.assertEqual(value["next_actions"][0]["subject_id"], "bug-0")
        self.assertEqual(value["implementation"]["total"], 1)
        self.assertEqual(self.guide(state)["implementation"]["total"], 3)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ProgressCases)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    report = {"scope": "Pure reference semantics and JSON Schema examples; no backend, SQL, MCP, authorization or model execution.",
              "tests_run": result.testsRun, "passed": result.testsRun - len(result.failures) - len(result.errors),
              "failures": len(result.failures), "errors": len(result.errors),
              "test_names": sorted(name for name in dir(ProgressCases) if name.startswith("test_"))}
    (ROOT / "tests/progress-reference-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    examples = {
        "partial-spec": build_guide(fixture(), target_type="spec", target_id="sp-1"),
        "partial-card": build_guide(fixture(), target_type="card", target_id="ca-1"),
    }
    empty = fixture()
    for collection in ("cards", "requirements", "criteria", "scenarios"): empty[collection] = []
    examples["empty-spec"] = build_guide(empty, target_type="spec", target_id="sp-1")
    reopened = fixture(); reopened["cards"][0]["status"] = "done"; reopened["criteria"][0]["implementation"] = "in_progress"
    examples["reopen-card"] = build_guide(reopened, target_type="card", target_id="ca-1")
    available = fixture(); available["population_available"] = False
    examples["unknown"] = build_guide(available, target_type="spec", target_id="sp-1")
    inactive = fixture(); inactive["spec"]["archived"] = True
    examples["inactive"] = build_guide(inactive, target_type="spec", target_id="sp-1")
    completed = fixture()
    for criterion in completed["criteria"]: criterion["implementation"] = "done"
    for scenario in completed["scenarios"]: scenario["result"] = "passed"
    for card in completed["cards"]: card["status"] = "done"
    examples["complete"] = build_guide(completed, target_type="spec", target_id="sp-1")
    correcting = correction_fixture()
    examples["correction-original-card"] = build_guide(correcting, target_type="card", target_id="ca-1")
    examples["correction-bug"] = build_guide(correcting, target_type="card", target_id="bug-1")
    examples["correction-spec"] = build_guide(correcting, target_type="spec", target_id="sp-1")
    scenario_added = add_fixture_item(completed_fixture(), "scenarios", {"id": "sc-new", "criterion_ids": ["ac-1"]})
    examples["done-card-new-scenario"] = build_guide(scenario_added, target_type="card", target_id="ca-1")
    directory = ROOT / "design/guide-examples"; directory.mkdir(parents=True, exist_ok=True)
    for name, value in examples.items():
        (directory / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
