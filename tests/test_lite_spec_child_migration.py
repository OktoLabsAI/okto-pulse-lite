import json

import pytest

from core.domain.decision_verification import DecisionVerification
from core.domain.realm import RealmScope
from core.mcp import server as legacy
from pulse_lite.adapters.sqlalchemy_models import Card, Spec

from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports  # noqa: F401


def _payload(result):
    if isinstance(result, str):
        return json.loads(result)
    return result.payload or result.structured_content()


def _version(spec_id, **extras):
    return {"board_id": "work", "spec_id": spec_id, **extras}


@pytest.mark.asyncio
async def test_legacy_spec_child_creates_and_api_update_preserve_authored_values(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add_all([
            _draft_spec(
                actor, spec_id,
                functional_requirements=[{"id": "fr_delivery", "text": "Return a saved record", "status": "active"}],
                acceptance_criteria=[{"id": "ac_delivery", "text": "The saved record appears", "status": "active"}],
            )
            for spec_id in ("authored-old", "authored-lite")
        ])
        await session.flush()
        session.add_all([
            Card(id="old-card", board_id="work", spec_id="authored-old", title="Read the record", created_by=actor.actor_id),
            Card(id="lite-card", board_id="work", spec_id="authored-lite", title="Read the record", created_by=actor.actor_id),
        ])

    revision = 1

    async def lite(tool, key, patch, **scope):
        nonlocal revision
        request = {"board_id": "work", "request_id": key, "expected_revision": revision, "patch": patch, **scope}
        response = await mcp.call_tool_mcp(tool, request)
        assert not response.isError, (key, response.content)
        result = response.structuredContent
        assert (await mcp.call_tool_mcp(tool, request)).structuredContent == result
        revision = result["revision"]
        return result

    id_aliases = {}
    linked_fields = {"linked_rules", "linked_api_contracts", "linked_integration_requirements"}

    async def requirement(kind, old_tool, old_key, patch, rewrites=None):
        rewrites = rewrites or {}
        old_patch = {rewrites.get(field, field): value for field, value in patch.items()}
        for field in linked_fields.intersection(old_patch):
            old_patch[field] = [id_aliases[identity] for identity in old_patch[field]]
        result = _payload(await old_tool.fn(**_version("authored-old"), **old_patch))
        assert result.get("success"), result
        new = await lite("pulse_requirement_save", kind, patch, spec_id="authored-lite", kind=kind)
        assert new["saturation"] == result["saturation"]
        item_old, item_new = result[old_key], new["requirement"]
        for field in patch.keys() - linked_fields:
            assert item_old[field] == item_new[field], (kind, field)
        id_aliases[item_new["id"]] = item_old["id"]
        return item_old["id"], item_new["id"]

    br, br_lite = await requirement("business_rule", legacy.okto_pulse_add_business_rule, "business_rule", {
        "title": "Read saved records", "rule": "Return only records in the current Board",
        "when": "A record is requested", "then": "The response follows Board scope",
        "notes": "Apply throughout the workflow", "linked_requirements": ["fr_delivery"],
    })
    api, api_lite = await requirement("api_contract", legacy.okto_pulse_add_api_contract, "api_contract", {
        "method": "POST", "path": "/records", "description": "Read a record",
        "contract_type": "http", "request_body": {"id": "record-7"},
        "response_success": {"result": "visible"}, "response_errors": [{"status": 404, "code": "missing"}],
        "notes": "Return structured data", "linked_requirements": ["fr_delivery"], "linked_rules": [br_lite],
    }, {"request_body": "request_body_json", "response_success": "response_success_json",
        "response_errors": "response_errors_json"})
    ir, ir_lite = await requirement("integration", legacy.okto_pulse_add_integration_requirement, "integration_requirement", {
        "title": "Board record events", "integration_type": "event", "description": "Emit a record read event",
        "provider": "Board service", "consumer": "Audit service", "contract_ref": "record-events-v1",
        "endpoint": "/record-events", "method": "POST", "data_contract": {"event": "record_read"},
        "linked_api_contracts": [api_lite], "linked_requirements": ["fr_delivery"], "notes": "Keep local provenance",
    }, {"data_contract": "data_contract_json"})
    observation, observation_lite = await requirement(
        "observability", legacy.okto_pulse_add_observability_requirement, "observability_requirement", {
            "title": "Successful reads", "signal_type": "metric", "description": "Report reads per Board",
            "target": "Board service", "metric_name": "record_reads", "threshold": "95%", "severity": "warning",
            "owner": "Operations", "linked_requirements": ["fr_delivery"],
            "linked_integration_requirements": [ir_lite], "notes": "Report the local count",
        },
    )

    patch = {"title": "Read the saved record", "given": "A record exists", "when": "A user reads it",
             "then": "The record appears", "notes": "Verify Board scope", "linked_criteria": ["ac_delivery"],
             "scenario_type": "negative", "verification_method": "automated_test"}
    previous = _payload(await legacy.okto_pulse_add_test_scenario.fn(**_version("authored-old"), **patch))
    assert previous.get("success"), previous
    current = await lite("pulse_scenario_save", "scenario", patch, spec_id="authored-lite")
    assert previous["saturation"] == current["saturation"]
    assert {field: previous["scenario"][field] for field in patch} == {
        field: current["scenario"][field] for field in patch
    }

    verification = DecisionVerification(obligation_refs=["fr:fr_delivery"])
    first = {"title": "Use local storage", "rationale": "Keep the data near the Board", "context": "Offline use",
             "alternatives_considered": ["Remote storage"], "linked_requirements": ["fr_delivery"],
             "notes": "Preserve current data"}
    old_decision = new_decision = None
    for title in ("Use local storage", "Use the native database"):
        authored = {**first, "title": title}
        old_scope = {} if old_decision is None else {"supersedes_decision_id": old_decision}
        new_scope = {} if new_decision is None else {"supersedes_decision_id": new_decision}
        previous = _payload(await legacy.okto_pulse_add_decision.fn(**_version("authored-old"),
                                                                    **authored, **old_scope, verification=verification))
        assert previous.get("success"), previous
        current = await lite("pulse_decision_save", title, {
            **authored, **new_scope, "verification": verification.model_dump(mode="json"),
        }, scope_ref={"type": "spec", "id": "authored-lite"})
        assert previous["decisions_total"] == current["decisions_total"]
        assert current["supersedes"] == new_decision
        for field in (*authored, "verification"):
            assert previous["decision"][field] == current["decision"][field]
        old_decision, new_decision = previous["decision"]["id"], current["decision"]["id"]

    patch = {"response_success": {"schema": "record"}, "notes": "Updated response"}
    old_edit = _payload(await legacy.okto_pulse_update_spec_api_contract.fn(
        **_version("authored-old"), contract_id=api, operation="update", payload_json=patch,
    ))
    assert old_edit["success"], old_edit
    same = await lite("pulse_requirement_save", "contract-edit", patch, spec_id="authored-lite",
                      kind="api_contract", requirement_id=api_lite)
    assert same["changed_fields"] == old_edit["changed_fields"]
    assert {field: same["requirement"][field] for field in patch} == patch

    path = f"/api/v1/specs/authored-lite/structured-entities/api_contract/{api_lite}"
    for operation in ("link_task", "unlink_task"):
        previous = _payload(await legacy.okto_pulse_update_spec_api_contract.fn(
            **_version("authored-old"), contract_id=api, operation=operation, task_id="old-card",
        ))
        native = await rest.post(path, json={"operation": operation, "task_id": "lite-card"})
        assert native.status_code == 200, native.text
        assert previous["success"] and native.json()["success"]
        assert native.json()["changed_fields"] == previous["changed_fields"]
    async with factory() as session:
        session.info["realm_scope"] = RealmScope.local()
        for side, expected_refs in (("authored-old", (br, api, ir, observation)),
                                    ("authored-lite", (br_lite, api_lite, ir_lite, observation_lite))):
            saved = await session.get(Spec, side)
            assert saved.api_contracts[0]["linked_rules"] == [expected_refs[0]]
            assert saved.integration_requirements[0]["linked_api_contracts"] == [expected_refs[1]]
            assert saved.observability_requirements[0]["linked_integration_requirements"] == [expected_refs[2]]
            assert saved.observability_requirements[0]["id"] == expected_refs[3]
            assert [row["status"] for row in saved.decisions] == ["superseded", "active"]
    preview = await rest.post(f"{path}/impact-preview", json={"operation": "revoke"})
    assert preview.status_code == 200 and preview.json()["ack_token"], preview.text
    retired = await rest.post(path, json={"operation": "revoke", "expected_spec_version": preview.json()["spec_version"],
                                         "ack_token": preview.json()["ack_token"]})
    assert retired.status_code == 200 and retired.json()["success"], retired.text


@pytest.mark.asyncio
async def test_scenario_edit_reports_legacy_evidence_invalidation(validation_transports):
    mcp, _, actor, factory, _ = validation_transports
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add_all([
            _draft_spec(actor, f"edit-{channel}", test_scenarios=[{
                "id": f"ts_{channel}", "title": "Read the record", "given": "A saved record",
                "when": "The record is requested", "then": "The record appears", "notes": "Original observation",
                "scenario_type": "integration", "status": "passed",
                "evidence": {
                    "evidence_class": "automated_test_pointer",
                    "test_file_path": "tests/test_lite_spec_child_migration.py",
                    "test_function": "test_scenario_edit_reports_legacy_evidence_invalidation",
                    "last_run_at": "2026-05-30T00:00:00",
                    "output_snippet": "The title was visible",
                },
            }]) for channel in ("old", "lite")
        ])
    revision = 1
    for key, patch, invalidated in (
        ("title", {"title": "Read the current record", "clear": ["notes"]}, False),
        ("semantic", {"then": "The record and its revision appear"}, True),
    ):
        patch = {"scenario_type": "integration", **patch}
        previous = _payload(await legacy.okto_pulse_update_test_scenario.fn(
            **_version("edit-old"), scenario_id="ts_old", expected_spec_version=revision, **patch,
        ))
        assert previous.get("success"), previous
        response = await mcp.call_tool_mcp("pulse_scenario_save", {
            **_version("edit-lite"), "scenario_id": "ts_lite", "request_id": key,
            "expected_revision": revision, "patch": patch,
        })
        assert not response.isError, response.content
        current = response.structuredContent
        assert current["updated_fields"] == previous["updated_fields"]
        assert current["evidence_invalidated"] is previous["evidence_invalidated"] is invalidated
        assert bool(current["scenario"]["evidence"]) is not invalidated
        assert current["scenario"]["status"] == ("ready" if invalidated else "passed")
        revision = current["revision"]
