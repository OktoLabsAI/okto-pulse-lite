import json

import pytest
from sqlalchemy import select

from core.domain.enums import CardType, SpecStatus
from core.domain.realm import RealmScope
from core.mcp import server as legacy_mcp
from core.services.analytics_service import spec_coverage_summary
from core.services.main import spec_is_content_locked
from pulse_lite.adapters.sqlalchemy_models import Board, Card, LiteMutationReceiptRow, Spec

from spec_validation_fixtures import native_validation
from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports  # noqa: F401


_CHILDREN = (
    ("test_scenario", "scenario", "test_scenarios", {
        "id": "ts_link", "title": "Saved delivery", "given": "A record exists",
        "when": "It is read", "then": "The record is returned",
    }),
    ("functional_requirement", "fr", "functional_requirements", {
        "id": "fr_link", "text": "Read the saved delivery", "status": "active",
    }),
    ("business_rule", "rule", "business_rules", {
        "id": "br_link", "title": "Read access", "rule": "Read the current Board only",
        "when": "Reading delivery", "then": "Filter to the Board",
    }),
    ("decision", "decision", "decisions", {
        "id": "dec_link", "title": "Local storage", "rationale": "Work offline",
    }),
    ("technical_requirement", "tr", "technical_requirements", {
        "id": "tr_link", "title": "Storage", "text": "Persist the delivery",
    }),
    ("api_contract", "contract", "api_contracts", {"id": "ct_link", "method": "GET", "path": "/delivery"}),
    ("integration_requirement", "ir", "integration_requirements", {
        "id": "ir_link", "title": "Board events", "integration_type": "event",
    }),
    ("observability_requirement", "or", "observability_requirements", {
        "id": "or_link", "title": "Reads", "signal_type": "metric", "metric_name": "board_reads",
    }),
)
_REST_CHILD_PATH = {
    "test_scenario": "scenarios",
    "integration_requirement": "integration-requirements",
    "observability_requirement": "observability-requirements",
}
_LOCKED_CHILDREN = {"test_scenario", "functional_requirement", "business_rule", "decision", "technical_requirement"}


def _legacy_payload(result):
    if isinstance(result, str):
        return json.loads(result)
    return result.payload or result.structured_content()


async def _seed(factory, actor, spec_id, card_id, *, locked=False, card_parent=True, approved=False):
    children = {field: [{**item, "id": f"{item['id']}_{spec_id}"}] for _, _, field, item in _CHILDREN}
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec = _draft_spec(actor, spec_id, **children)
        if locked:
            spec.status = SpecStatus.IN_PROGRESS
            spec.current_validation_id = "accepted"
            spec.validations = [native_validation("accepted", board_id=actor.board_id, spec_id=spec_id)]
        if approved:
            spec.status = SpecStatus.APPROVED
        session.add(spec)
        await session.flush()
        card = Card(id=card_id, board_id=actor.board_id, title="Verify delivery", card_type=CardType.TEST,
                    spec_id=spec_id if card_parent else None, created_by=actor.actor_id)
        session.add(card)
        await session.flush()
        return spec.version, spec.edition, card.policy_version


def _request(spec_id, revision, edition, card_id, card_revision, kind, child_id):
    return {
        "board_id": "work", "source": {"type": "test", "id": card_id},
        "target": {"type": kind, "id": child_id}, "relation_type": "link_task", "operation": "add",
        "request_id": f"{spec_id}-{kind}", "expected_revision": revision, "expected_edition": edition,
        "expected_card_revision": card_revision,
        **({"spec_id": spec_id} if kind != "spec" else {}),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("locked", [False, True], ids=["draft", "validation-locked"])
async def test_task_child_links_preserve_legacy_dispatch_and_coverage(validation_transports, locked):
    mcp, rest, actor, factory, _ = validation_transports
    revision, edition, card_revision = await _seed(factory, actor, "lite", "lite-test", locked=locked)
    await _seed(factory, actor, "legacy", "legacy-test", locked=locked)
    if not locked:
        await _seed(factory, actor, "rest", "rest-test")

    request = _request("lite", revision, edition, "lite-test", card_revision, "test_scenario", "ts_link_lite")
    for changes, code in (
        ({"target": {"type": "test_scenario", "id": "missing"}}, "NOT_FOUND"),
        ({"spec_id": "legacy", "target": {"type": "test_scenario", "id": "ts_link_legacy"}}, "POLICY_BLOCKED"),
    ):
        failed = await mcp.call_tool_mcp("pulse_relation_save", {**request, **changes})
        assert failed.isError and failed.structuredContent["error"]["code"] == code, failed.content

    for kind, alias, _, item in _CHILDREN:
        target_id = item["id"]
        request = _request("lite", revision, edition, "lite-test", card_revision, kind, f"{target_id}_lite")
        legacy = _legacy_payload(await legacy_mcp.okto_pulse_link_task.fn(
            board_id="work", spec_id="legacy", card_id="legacy-test", target_type=alias, target_id=f"{target_id}_legacy",
        ))
        result = await mcp.call_tool_mcp("pulse_relation_save", request)
        if locked and kind not in _LOCKED_CHILDREN:
            assert "error" in legacy, legacy
            assert result.isError, (kind, result.content)
            assert result.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            continue
        assert legacy.get("success"), (kind, legacy)
        assert not result.isError, (kind, result.content)
        reply = result.structuredContent
        detail = reply["task_link"]
        assert detail["linked_task_ids"] == ["lite-test"]
        assert detail["link_changed"] is True
        assert detail["saturation"] == legacy["saturation"]
        assert detail["traceability_only"] == legacy.get("traceability_only", False)
        assert {"type": "spec", "id": "lite"} in reply["graph_impacts"]
        replay = await mcp.call_tool_mcp("pulse_relation_save", request)
        assert not replay.isError and replay.structuredContent == reply
        async with factory() as session:
            session.info["realm_scope"] = RealmScope.local()
            legacy_spec = await session.get(Spec, "legacy")
            lite_spec = await session.get(Spec, "lite")
            assert reply["revision"] == lite_spec.version == legacy_spec.version, kind
        revision, card_revision = reply["revision"], detail["card_revision"]
        if kind == "functional_requirement":
            assert "Business Rules" in detail["coverage_note"]
            assert "functional_requirements" in detail["saturation"]["blocking"]
            read = await mcp.call_tool_mcp("pulse_read", {
                "board_id": "work", "target_type": "card", "target_id": "lite-test", "profile": "detail",
            })
            assert not read.isError, read.content
            links = read.structuredContent["result"]["spec_links"]
            assert links["functional_requirement_ids"] == [f"{target_id}_lite"]
            assert (links["spec_revision"], links["spec_edition"], links["card_revision"]) == (
                revision, edition, card_revision,
            )
        if not locked and kind in _REST_CHILD_PATH:
            response = await rest.post(f"/api/v1/specs/rest/{_REST_CHILD_PATH[kind]}/{target_id}_rest/link-task/rest-test")
            assert response.status_code == 200, response.text

    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        for spec_id, card_id in (("lite", "lite-test"), ("legacy", "legacy-test"), ("rest", "rest-test")):
            if locked and spec_id == "rest":
                continue
            spec = await session.get(Spec, spec_id)
            card = await session.get(Card, card_id)
            assert card.test_scenario_ids == [f"ts_link_{spec_id}"]
            assert spec_coverage_summary(spec)["fr_coverage_pct"] == 0
            assert spec.edition == edition
            assert spec_is_content_locked(spec) is locked
            if locked:
                assert spec.current_validation_id == "accepted"
                assert spec.validations == [native_validation("accepted", board_id="work", spec_id=spec_id)]
            for kind, _, field, _ in _CHILDREN:
                written = (not locked or kind in _LOCKED_CHILDREN) and (
                    spec_id != "rest" or kind in _REST_CHILD_PATH
                )
                assert (getattr(spec, field)[0].get("linked_task_ids") or []) == ([card.id] if written else [])


@pytest.mark.asyncio
async def test_task_scenario_link_cap_keeps_native_error_details(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    await _seed(factory, actor, "cap", "cap-test")
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        board = await session.get(Board, actor.board_id)
        board.settings = {**(board.settings or {}), "max_scenarios_per_card": 1}
        spec = await session.get(Spec, "cap")
        spec.test_scenarios = [*spec.test_scenarios, {"id": "ts_other", "title": "Another scenario"}]

    route = "/api/v1/specs/cap/scenarios/{}/link-task/cap-test"
    linked = await rest.post(route.format("ts_link_cap"))
    assert linked.status_code == 200, linked.text
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec = await session.get(Spec, "cap")
        card = await session.get(Card, "cap-test")
        request = _request("cap", spec.version, spec.edition, card.id, card.policy_version, "test_scenario", "ts_other")

    refused = await rest.post(route.format("ts_other"))
    assert refused.status_code == 409, refused.text
    detail = refused.json()["detail"]
    assert detail["facts"] == {"provided_count": 2, "max_scenarios_per_card": 1}
    reply = await mcp.call_tool_mcp("pulse_relation_save", request)
    assert reply.isError, reply.content
    assert reply.structuredContent["error"] == {
        "code": "POLICY_BLOCKED",
        "message": detail["message"],
        "details": {"reason": detail["code"], "facts": detail["facts"], "remediation": detail["remediation"]},
        "retryable": False,
    }
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        spec = await session.get(Spec, "cap")
        card = await session.get(Card, "cap-test")
        assert card.test_scenario_ids == ["ts_link_cap"]
        assert not spec.test_scenarios[1].get("linked_task_ids")


@pytest.mark.asyncio
async def test_task_spec_link_version_permissions_and_single_receipt(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    revision, edition, card_revision = await _seed(factory, actor, "lite", "lite-test", card_parent=False, approved=True)
    await _seed(factory, actor, "legacy", "legacy-test", card_parent=False, approved=True)
    await _seed(factory, actor, "rest", "rest-test", card_parent=False, approved=True)
    request = _request("lite", revision, edition, "lite-test", card_revision, "spec", "lite")
    denied_operations = actor.permissions
    missing = "card.entity.link_spec"
    assert missing in denied_operations
    actor.permissions = tuple(flag for flag in denied_operations if flag != missing)
    denied = await mcp.call_tool_mcp("pulse_relation_save", request)
    assert denied.isError and denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
    actor.permissions = denied_operations
    for changes, code in (
        ({"operation": "remove"}, "VALIDATION_ERROR"),
        ({"spec_id": "legacy"}, "VALIDATION_ERROR"),
        ({"target": {"type": "business_rule", "id": "br_link"}}, "VALIDATION_ERROR"),
        ({"expected_revision": revision + 1}, "CONFLICT"),
        ({"expected_edition": edition + 1}, "CONFLICT"),
        ({"expected_card_revision": card_revision + 1}, "CONFLICT"),
        ({"source": {"type": "task", "id": "lite-test"}}, "NOT_FOUND"),
        ({"source": {"type": "card", "id": "foreign"}}, "NOT_FOUND"),
    ):
        failed = await mcp.call_tool_mcp("pulse_relation_save", {**request, **changes})
        assert failed.isError and failed.structuredContent["error"]["code"] == code, failed.content
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        assert (await session.get(Card, "lite-test")).spec_id is None
        assert (await session.scalars(select(LiteMutationReceiptRow))).all() == []

    response = await rest.post("/api/v1/specs/rest/link-card/rest-test")
    assert response.status_code == 200, response.text
    legacy = _legacy_payload(await legacy_mcp.okto_pulse_link_task.fn(
        board_id="work", card_id="legacy-test", target_type="spec", target_id="legacy",
    ))
    assert legacy == {"success": True, "spec_id": "legacy", "card_id": "legacy-test"}
    result = await mcp.call_tool_mcp("pulse_relation_save", request)
    assert not result.isError, result.content
    assert result.structuredContent["task_link"]["link_changed"] is True
    assert result.structuredContent["revision"] == revision
    actor.permissions = tuple(flag for flag in denied_operations if flag != "card.entity.read")
    denied_replay = await mcp.call_tool_mcp("pulse_relation_save", request)
    actor.permissions = denied_operations
    assert denied_replay.isError and denied_replay.structuredContent["error"]["code"] == "POLICY_BLOCKED"
    replay = await mcp.call_tool_mcp("pulse_relation_save", request)
    assert not replay.isError and replay.structuredContent == result.structuredContent
    reused = await mcp.call_tool_mcp("pulse_relation_save", {**request, "target": {"type": "spec", "id": "rest"}})
    assert reused.isError and reused.structuredContent["error"]["code"] == "CONFLICT"
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        assert len((await session.scalars(select(LiteMutationReceiptRow))).all()) == 1
        for identity in ("lite", "legacy", "rest"):
            assert (await session.get(Card, f"{identity}-test")).spec_id == identity
