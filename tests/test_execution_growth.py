import pytest

from test_workspace import call


class Execution:
    def __init__(self, call):
        self.call = call
        self.project = call("project_save", name="Board", purpose="Durable scope")["entity"]
        self.scope = {"project_id": self.project["id"]}
        self.spec = self.save("spec", title="Delivery", purpose="Deliver reliably", scope="Board delivery", delivery_context="greenfield")
        self.spec_scope = {"spec_id": self.spec["id"]}
        self.req = self.save("requirement", **self.spec_scope, statement="Expose deliveries", kind="functional")

    def save(self, name, **fields):
        return self.call(name + "_save", **self.scope, **fields)["entity"]

    def read(self, item):
        return self.call("read", ref=item["ref"])["entity"]

    def move(self, item, action, **fields):
        return self.call("transition", **self.scope, target_type=item["entity_type"], target_id=item["id"],
                         expected_revision=self.read(item)["revision"], action=action, **fields)

    def retire(self, item, **fields):
        return self.call("retire", **self.scope, target_type=item["entity_type"], target_id=item["id"],
                         expected_revision=self.read(item)["revision"], reason="Replaced during QA", **fields)

    def report(self, card, implementation=(), validation=(), **args):
        return self.call("report_progress", **self.scope, card_id=card["id"], expected_revision=self.read(card)["revision"],
                         implementation=list(implementation), validation=list(validation), **args)

    def guide(self, item=None, **args):
        target = item or self.spec
        return self.call("next", **self.scope, target_type=target["entity_type"], target_id=target["id"], **args)

    def criterion(self, title):
        return self.save("criterion", requirement_id=self.req["id"], statement=title)

    def scenario(self, title, *criteria):
        return self.save("scenario", **self.spec_scope, title=title, criterion_ids=[row["id"] for row in criteria],
                         given="A board", when="A task is shipped", then="The status is visible", method="inspection")

    def card(self, title, kind="task"):
        defect = {"expected": "Delivery is visible", "observed": "Indicator is blank", "reproduce": "Ship a task"} if kind == "bug" else None
        return self.save("card", **self.spec_scope, title=title, kind=kind, objective="Display status", defect=defect)

    def link(self, card, item, relation="implements", **fields):
        return self.call("relation_save", **self.scope, source_ref=card["ref"], target_ref=item["ref"], relation=relation, **fields)

    def start(self):
        self.move(self.spec, "evaluate")
        self.move(self.spec, "start")


@pytest.fixture
def flow(call):
    return Execution(call)


def implementation(item, status="done"):
    return {"criterion_id": item["id"], "status": status}


def validation(item, status="passed"):
    return {"scenario_id": item["id"], "status": status}


def test_scope_growth_validation_only_and_lifecycle(flow):
    card = flow.card("Implementation")
    criteria = [flow.criterion(f"Criterion {index}") for index in range(4)]
    for criterion in criteria:
        flow.link(card, criterion)
    scenarios = [flow.scenario(f"Scenario {index}", criterion) for index, criterion in enumerate(criteria)]
    flow.start()
    flow.report(card, [implementation(item) for item in criteria[:2]], [validation(scenarios[0]), validation(scenarios[1], "failed")])
    guide = flow.guide()
    assert (guide["implementation"]["done"], guide["implementation"]["total"], guide["implementation"]["percent"]) == (2, 4, 50)
    assert (guide["validation"]["passed"], guide["validation"]["failed"], guide["validation"]["not_run"]) == (1, 1, 2)
    flow.report(card, [implementation(item) for item in criteria[2:]], [validation(item) for item in scenarios[1:]])
    flow.move(card, "block", reason="Waiting for delivery")
    flow.move(card, "complete")
    assert flow.read(card)["blocked_reason"] is None
    assert flow.guide()["status"] == "complete"

    regression = flow.scenario("Late inspection", criteria[0])
    assert flow.read(flow.spec)["state"] == "in_progress"
    metrics = flow.guide(card)
    assert metrics["implementation"]["percent"] == 100 and metrics["validation"]["percent"] == 80
    assert flow.read(card)["state"] == "done"
    flow.report(card, validation=[validation(regression)])
    assert flow.guide(card)["validation"]["percent"] == 100
    assert flow.read(card)["state"] == "done"
    flow.report(card, implementation=[implementation(criteria[0], "in_progress")], error="invalid_transition")

    extra = flow.card("Independent work")
    full_metrics = flow.guide()
    assert full_metrics["implementation"]["percent"] == 100 and full_metrics["validation"]["percent"] == 100
    assert any(issue["code"] == "card_completion_pending" for issue in full_metrics["pending"])
    flow.move(flow.spec, "complete", error="pending_work")
    extra_criterion = flow.criterion("Criterion from growth")
    guide = flow.guide()
    assert guide["implementation"]["percent"] == 80
    assert guide["validation"]["percent"] == 100
    assert flow.read(extra)["state"] == "not_started"
    flow.move(flow.spec, "complete", error="pending_work")
    flow.move(extra, "cancel", reason="Split into successor")
    assert flow.read(extra_criterion)["implementation_status"] == "not_started"


def test_atomic_report_correction_without_reopening_original(flow):
    original = flow.card("Original delivery")
    original_criterion = flow.criterion("Original requirement")
    flow.link(original, original_criterion)
    passed_scenario = flow.scenario("Original scenario", original_criterion)
    flow.start()
    flow.report(original, [implementation(original_criterion)], [validation(passed_scenario)])
    flow.move(original, "complete")
    late = flow.scenario("Late regression", original_criterion)
    flow.report(original, validation=[validation(late, "failed")])

    bug = flow.card("Correct delivery", kind="bug")
    bug_criterion = flow.criterion("Fix regression")
    flow.link(bug, bug_criterion)
    fix = flow.scenario("Repair validation", bug_criterion)
    assert flow.read(bug)["state"] == "not_started"
    assert flow.read(fix)["validation_status"] == "not_run"
    flow.link(original, original_criterion, "corrects", error="scope_mismatch")
    correction = flow.link(bug, original_criterion, "corrects")["entity"]
    assert flow.read(original_criterion)["card_id"] == original["id"]
    pending = flow.guide(original, limit=10)["pending"]
    assert any(issue["correction_ref"] == bug["ref"] for issue in pending)
    original_revision = flow.read(original)["revision"]
    flow.report(bug, [implementation(bug_criterion)], [validation(fix)])
    assert flow.guide(bug)["implementation"]["percent"] == 100
    assert flow.guide(bug)["validation"]["percent"] == 100
    flow.move(bug, "complete", error="pending_work")

    current_revision = flow.read(bug)["revision"]
    flow.report(bug, [implementation(bug_criterion, "in_progress"), {"criterion_id": "missing", "status": "done"}],
                error="item_not_in_card_scope")
    assert flow.read(bug)["revision"] == current_revision
    assert flow.read(bug_criterion)["implementation_status"] == "done"
    flow.report(bug, validation=[validation(late)])
    assert flow.read(original)["revision"] > original_revision
    assert flow.read(original)["state"] == "done"
    flow.move(bug, "complete")
    assert flow.guide()["status"] == "complete"
    flow.retire(correction)
    assert all(issue["correction_ref"] is None for issue in flow.guide(original)["pending"])


def test_retry_pagination_and_retirement(flow):
    card = flow.card("Responsible")
    other = flow.card("Another")
    criterion = flow.criterion("Acceptance condition")
    flow.link(card, criterion)
    flow.link(other, criterion, error="criterion_already_assigned")
    scenario = flow.scenario("Inspection", criterion)
    first = flow.guide(limit=1)
    second = flow.guide(limit=1, cursor=first["page"]["next_cursor"])
    assert first["pending_count"] == second["pending_count"]
    assert first["pending"] != second["pending"]
    assert len(first["next_actions"]) <= 3
    flow.retire(flow.req, error="pending_work")
    flow.retire(criterion, error="pending_work")
    flow.retire(scenario)
    flow.guide(limit=1, cursor=first["page"]["next_cursor"], error="cursor_expired")
    assert any(issue["code"] == "scenario_missing" for issue in flow.guide(limit=10)["pending"])
    flow.move(card, "cancel", reason="Needs reassignment")
    guide = flow.guide(limit=10)
    assert guide["implementation"]["total"] == 1
    assert any(issue["code"] == "criterion_owner_inactive" for issue in guide["pending"])
    assert flow.read(criterion)["card_id"] == card["id"]


def test_dependency_is_visible_and_blocks_completion(flow):
    dependent = flow.card("Dependent")
    prerequisite = flow.card("Prerequisite")
    criterion = flow.criterion("Own implementation")
    flow.link(dependent, criterion)
    scenario = flow.scenario("Own inspection", criterion)
    flow.link(dependent, prerequisite, "depends_on")
    flow.link(prerequisite, dependent, "depends_on", error="dependency_cycle")
    flow.start()
    flow.report(dependent, [implementation(criterion)], [validation(scenario)])
    guide = flow.guide(dependent, limit=10)
    assert any(issue["code"] == "dependency_pending" for issue in guide["pending"])
    flow.move(dependent, "complete", error="pending_work")
    flow.move(prerequisite, "cancel", reason="Removed from scope")
    flow.move(dependent, "complete", error="pending_work")


def test_concurrent_update_with_same_revision_has_one_winner(flow):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    card = flow.card("Concurrent")
    flow.start()
    revision = flow.read(card)["revision"]
    gate = Barrier(2)

    def submit(note):
        gate.wait(timeout=5)
        try:
            return flow.call("report_progress", **flow.scope, card_id=card["id"], expected_revision=revision, summary=note)
        except AssertionError as error:
            assert "revision_conflict" in str(error)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, ("First observation", "Second observation")))
    assert sum(response is not None for response in responses) == 1
    assert flow.read(card)["revision"] == revision + 1
    assert len(flow.call("read", ref=card["ref"], section="progress")["reports"]) == 1


def test_deduplicated_shared_scenario_and_structural_gap(flow):
    first, second = flow.card("One"), flow.card("Two")
    shared_first, shared_second, uncovered = [flow.criterion(title) for title in ("First", "Second", "Third")]
    flow.link(first, shared_first)
    flow.link(second, shared_second)
    flow.link(second, uncovered)
    scenario = flow.scenario("Shared inspection", shared_first, shared_second)
    flow.start()
    flow.report(first, [implementation(shared_first)], [validation(scenario)])
    flow.report(second, [implementation(shared_second), implementation(uncovered)], [validation(scenario)])
    for item in (first, second, flow.spec):
        metrics = flow.guide(item, limit=10)
        assert metrics["validation"]["total"] == 1
        assert metrics["validation"]["percent"] == 100
    assert any(issue["code"] == "scenario_missing" for issue in flow.guide(limit=10)["pending"])
    flow.move(second, "complete", error="pending_work")


def test_repeated_reports_and_actual_state_change_invalidate_only_when_needed(flow):
    card = flow.card("Task")
    criterion = flow.criterion("Owned")
    flow.link(card, criterion)
    scenario = flow.scenario("Inspection", criterion)
    flow.report(card, validation=[validation(scenario)], error="invalid_transition")
    flow.start()
    flow.report(card, [implementation(criterion)], [validation(scenario)])
    flow.report(card, [implementation(criterion, "done")])
    flow.report(card, summary="Checkpoint")
    assert flow.guide(card)["implementation"]["percent"] == 100
    assert flow.guide(card)["validation"]["percent"] == 100
    flow.report(card, [implementation(criterion, "in_progress")])
    assert flow.guide(card)["validation"]["stale"] == 1


def test_bug_can_finish_without_known_origin_and_archive_is_effective(flow):
    bug = flow.card("Local regression", kind="bug")
    criterion = flow.criterion("Fix the regression")
    flow.link(bug, criterion)
    scenario = flow.scenario("Regression test", criterion)
    flow.start()
    flow.move(flow.spec, "archive")
    assert flow.guide(bug)["status"] == "inactive"
    assert flow.read(criterion)["state"] == "active"
    flow.move(bug, "start", error="inactive_target")
    flow.move(flow.spec, "restore")
    flow.report(bug, [implementation(criterion)], [validation(scenario)])
    flow.move(bug, "complete")
    assert flow.read(bug)["state"] == "done"


def test_material_edit_advances_only_affected_context_and_suggests_reopen(flow):
    first, second = flow.card("First"), flow.card("Second")
    affected, untouched = flow.criterion("Affected"), flow.criterion("Untouched")
    flow.link(first, affected)
    flow.link(second, untouched)
    first_scenario = flow.scenario("First inspection", affected)
    second_scenario = flow.scenario("Second inspection", untouched)
    third_scenario = flow.scenario("Third inspection", untouched)
    flow.start()
    flow.report(first, [implementation(affected)], [validation(first_scenario)])
    flow.report(second, [implementation(untouched)], [validation(second_scenario, "failed")])
    observed = flow.guide()
    assert (observed["validation"]["passed"], observed["validation"]["failed"], observed["validation"]["not_run"],
            observed["validation"]["percent"]) == (1, 1, 1, 33)
    flow.report(second, validation=[validation(second_scenario), validation(third_scenario)])
    flow.move(first, "complete")
    before_first, before_second, before_spec = [flow.read(item)["revision"] for item in (first, second, flow.spec)]
    result = flow.save("criterion", id=affected["id"], expected_revision=flow.read(affected)["revision"],
                       requirement_id=flow.req["id"], statement="Changed acceptance behavior")
    assert result["revision"] == flow.read(affected)["revision"]
    assert flow.read(affected)["implementation_status"] == "not_started"
    assert flow.read(first_scenario)["validation_status"] == "stale"
    assert flow.read(second_scenario)["validation_status"] == "passed"
    assert flow.read(first)["revision"] > before_first and flow.read(flow.spec)["revision"] > before_spec
    assert flow.read(second)["revision"] == before_second
    assert flow.read(first)["state"] == "done"
    assert "reopen" in flow.guide(first)["next_actions"][0]["summary"]
    assert flow.move(first, "reopen")["entity"]["state"] == "in_progress"


def test_correction_routing_remains_deterministic_across_multiple_bugs(flow):
    parent = flow.card("Original")
    criterion = flow.criterion("Original behavior")
    flow.link(parent, criterion)
    scenario = flow.scenario("Later regression", criterion)
    flow.start()
    flow.report(parent, [implementation(criterion)], [validation(scenario)])
    flow.move(parent, "complete")
    flow.report(parent, validation=[validation(scenario, "failed")])
    bugs = sorted([flow.card("Correction one", kind="bug"), flow.card("Correction two", kind="bug")], key=lambda bug: bug["id"])
    for bug in reversed(bugs):
        flow.link(bug, criterion, "corrects")
    for _ in range(2):
        assert flow.guide(parent)["pending"][0]["correction_ref"] == bugs[0]["ref"]
    flow.move(bugs[0], "cancel", reason="Use the alternate correction")
    assert flow.guide(parent)["pending"][0]["correction_ref"] == bugs[1]["ref"]
    flow.report(bugs[1], validation=[validation(scenario)])
    assert flow.read(parent)["state"] == "done"
    assert flow.guide(parent)["validation"]["percent"] == 100
