import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest

from core.application.use_cases.base import ActorContext
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Board, Spec
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_native_spec_lists_keep_resolved_links_coverage_and_snapshot_pages(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "native-collections.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    limited = ActorContext("limited", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                           permissions=("board.read", "spec.entity.read"))
    current_actor = actor

    async def authorize(board_id):
        return current_actor if board_id == "work" else None

    ctx = SimpleNamespace(agent_id=actor.actor_id, agent_name="Reader", realm_id="local", permissions=actor.permissions)
    monkeypatch.setattr(native_mcp, "_get_agent_ctx", AsyncMock(return_value=ctx))
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    no_commit = AsyncMock(side_effect=AssertionError("Collection reads must not commit"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", no_commit)

    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="owner", realm_id="local"),
                Board(id="elsewhere", name="Elsewhere", owner_id="owner", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                _draft_spec(
                    actor, "spec",
                    functional_requirements=[{"id": "fr_access", "text": "Read the record"}],
                    technical_requirements=[{"id": "tr_ledger", "text": "Write the ledger"}],
                    business_rules=[
                        {"id": "br_active", "title": "Active rule", "rule": "Use the policy",
                         "when": "On read", "then": "Return an eligible record",
                         "linked_requirements": ["fr_access", "legacy-missing"]},
                        {"id": "br_old", "title": "Older rule", "status": "superseded"},
                    ],
                    api_contracts=[
                        {"id": "api_active", "contract_type": "http", "method": "GET", "path": "/records",
                         "linked_rules": ["br_active", "missing-rule"],
                         "linked_requirements": ["fr_access", "tr_ledger", "missing-requirement"],
                         "response_success": {"state": "open"}, "response_errors": [{"status": 409}]},
                        {"id": "api_old", "contract_type": "in_process", "status": "revoked"},
                    ],
                    integration_requirements=[
                        {"id": "ir_active", "title": "Persist record", "integration_type": "queue",
                         "data_contract_json": {"payload": {"id": "string"}}, "linked_api_contracts": ["api_active"]},
                        {"id": "ir_old", "title": "Older integration", "status": "superseded"},
                    ],
                    observability_requirements=[
                        {"id": "or_active", "title": "Measure persistence", "signal_type": "metric",
                         "linked_integration_requirements": ["ir_active"], "threshold": "99"},
                        {"id": "or_old", "title": "Older observation", "status": "revoked"},
                    ],
                    acceptance_criteria=[
                        {"id": "ac_read", "text": "Read the record"},
                        {"id": "ac_log", "text": "Write the log"},
                        {"id": "ac_open", "text": "Open the view"},
                    ],
                    test_scenarios=[
                        {"id": "sc_unit", "title": "Read record", "scenario_type": "unit", "status": "ready",
                         "linked_criteria": ["ac_read"], "linked_task_ids": ["task"]},
                        {"id": "sc_integration", "title": "Write log", "scenario_type": "integration", "status": "draft",
                         "linked_criteria": ["ac_log", 2], "linked_task_ids": []},
                        {"id": "sc_manual", "title": "Read another record", "scenario_type": "manual", "status": "ready",
                         "linked_criteria": ["ac_read"], "linked_task_ids": []},
                    ],
                ),
                _draft_spec(ActorContext("owner", "mcp", board_id="elsewhere"), "foreign-spec"),
            ])

        def open_uow(principal):
            return uows(actor=principal)

        async with Client(build_lite_mcp_host(authorize, open_uow)) as mcp:
            async def listing(entity_type, filters, **options):
                return await mcp.call_tool_mcp("pulse_list", {
                    "board_id": "work", "entity_type": entity_type,
                    "projection": "native", "filter": {"parent_id": "spec", **filters}, **options,
                })

            async def page(entity_type, filters, **options):
                reply = await listing(entity_type, filters, **options)
                assert not reply.isError, reply.content
                return reply.structuredContent

            for kind, collection in (
                ("business_rule", "business_rules"), ("api_contract", "api_contracts"),
                ("integration", "integration_requirements"), ("observability", "observability_requirements"),
            ):
                legacy = await native_mcp.mcp.get_tool(f"okto_pulse_list_{collection}")
                active = await page("requirement", {"kind": kind})
                expected = json.loads(await legacy.fn(board_id="work", spec_id="spec"))
                assert [item["detail"] for item in active["items"]] == expected[collection]
                assert active["total_hint"] == 1
                assert active["next_cursor"] is None
                filters = {"kind": kind, "include_inactive": True}
                first = await page("requirement", filters, limit=1)
                second = await page("requirement", filters, limit=1, cursor=first["next_cursor"])
                expected = json.loads(await legacy.fn(board_id="work", spec_id="spec", include_inactive=True))
                assert [item["detail"] for item in first["items"] + second["items"]] == expected[collection]
                assert first["total_hint"] == second["total_hint"] == 2
                assert second["next_cursor"] is None

            business = (await page("requirement", {"kind": "business_rule"}))["items"][0]["detail"]
            assert business["linked_requirements"] == ["fr_access"]
            assert business["resolved_requirements"] == ["[FR-0] Read the record"]
            assert business["unresolved_requirements"] == ["legacy-missing"]
            api = (await page("requirement", {"kind": "api_contract"}))["items"][0]["detail"]
            assert api["linked_requirements"] == ["fr_access", "tr_ledger"]
            assert api["resolved_rules"] == ["[br_active] Active rule", "missing-rule"]
            assert api["response_errors"] == [{"status": 409}]

            legacy = await native_mcp.mcp.get_tool("okto_pulse_list_test_scenarios")
            for filters, options in (
                ({}, {}),
                ({"status": "ready"}, {"offset": 1, "limit": 1}),
                ({"scenario_type": "unit", "linked": "linked"}, {"limit": 200}),
                ({"linked": "unlinked"}, {"offset": 9}),
            ):
                current = await page("scenario", filters, **options)
                expected = json.loads(await legacy.fn(board_id="work", spec_id="spec", **filters, **options))
                assert [item["detail"] for item in current["items"]] == expected.pop("scenarios")
                assert current["scenario_coverage"] == expected
                assert expected["coverage"]["uncovered_indices"] == [2]
                assert expected["coverage"]["details"]["0"] == ["sc_unit", "sc_manual"]
                assert expected["coverage"]["details"]["1"] == ["sc_integration"]
                assert current["total_hint"] == expected["filtered_count"]

            scenarios = await page("scenario", {}, limit=1)
            next_page = await page("scenario", {}, limit=1, cursor=scenarios["next_cursor"])
            assert next_page["items"][0]["id"] == "sc_integration"
            assert next_page["scenario_coverage"]["offset"] == 1
            for reply, expected in (
                (await listing("scenario", {}, offset=0, cursor=scenarios["next_cursor"]), "VALIDATION_ERROR"),
                (await listing("scenario", {"scenario_type": "unknown"}), "VALIDATION_ERROR"),
                (await listing("requirement", {"kind": "functional"}), "VALIDATION_ERROR"),
                (await listing("requirement", {"kind": "business_rule", "parent_id": "foreign-spec"}), "NOT_FOUND"),
            ):
                assert reply.structuredContent["error"]["code"] == expected

            current_actor = limited
            for kind in ("integration", "observability"):
                denied = await listing("requirement", {"kind": kind})
                assert denied.structuredContent["error"]["code"] == "POLICY_BLOCKED"
            current_actor = actor
            async with factory.begin() as writer:
                writer.info["realm_scope"] = RealmScope.local()
                spec = await writer.get(Spec, "spec")
                spec.acceptance_criteria = [*spec.acceptance_criteria, {"id": "ac_added", "text": "Record the revision"}]
            stale = await listing("scenario", {}, limit=1, cursor=scenarios["next_cursor"])
            assert stale.structuredContent["error"]["code"] == "CONFLICT"
        no_commit.assert_not_awaited()
    finally:
        await engine.dispose()
