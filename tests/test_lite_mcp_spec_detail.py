from datetime import datetime, timezone
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastmcp import Client
import pytest
from sqlalchemy import update

from core.application.use_cases.base import ActorContext
from core.application.use_cases.spec_crud import GetSpecUseCase
from core.domain.project_structure import canonical_project_structure_digest
from core.domain.realm import RealmScope
from core.mcp import server as native_mcp
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Board, Card
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWork, CommunityUnitOfWorkFactory
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS

from test_lite_mcp_spec_children import _draft_spec
from test_skm_spec_dependency_persistence import _database, _register_effect_ports


@pytest.mark.asyncio
async def test_spec_detail_preserves_native_families_cards_and_policy_with_legacy_storage(tmp_path, monkeypatch):
    engine, factory = await _database(tmp_path / "spec-detail.db")
    _register_effect_ports()
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(factory)
    actor = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)
    current = actor

    async def authorize(board_id):
        return current if board_id == "work" else None

    async def native_context(board_id):
        if await authorize(board_id):
            return SimpleNamespace(agent_id=current.actor_id, agent_name="Reader",
                                   realm_id="local", permissions=current.permissions)
        return None

    monkeypatch.setattr(native_mcp, "_get_agent_ctx", native_context)
    monkeypatch.setattr(native_mcp, "get_unit_of_work_factory_for_mcp", lambda: uows)
    forbid_commit = AsyncMock(side_effect=AssertionError("Spec reads must not commit"))
    monkeypatch.setattr(CommunityUnitOfWork, "commit", forbid_commit)
    structure = [{"id": "psn_record_01", "position": 0, "kind": "file", "name": "records.py",
                  "classification": "as_is", "state": "existing"}]
    archived = _draft_spec(
        actor, "legacy", archived=True, pre_archive_status="draft",
        functional_requirements=[{"id": "fr_read", "text": "Read the record"}],
        technical_requirements=[{"id": "tr_ledger", "text": "Persist the ledger"}],
        acceptance_criteria=[{"id": "ac_read", "text": "Return the requested record"}],
        business_rules=[{"id": "br_read", "title": "Read rule", "rule": "Keep the source",
                         "when": "A record is requested", "then": "Return its source"}],
        test_scenarios=[{"id": "sc_legacy", "title": "Read one record", "status": "ready", "scenario_type": "unit"}],
        api_contracts=[{"id": "api_read", "contract_type": "http", "method": "GET", "path": "/records"}],
        integration_requirements=[{"id": "ir_save", "title": "Store", "integration_type": "queue"}],
        observability_requirements=[{"id": "or_count", "title": "Count", "signal_type": "metric"}],
        decisions=[{"id": "dec_store", "title": "Storage", "rationale": "Record continuity"}],
        project_structure=structure, project_structure_revision=4,
        project_structure_digest=canonical_project_structure_digest(structure),
        created_at=datetime(2026, 11, 20, 11, tzinfo=timezone.utc),
    )
    archived.execution_contract = None
    try:
        async with factory.begin() as session:
            session.info["realm_scope"] = RealmScope.local()
            session.add_all([
                Board(id="work", name="Work", owner_id="operator", realm_id="local",
                      settings={"skip_code_evidence_coverage_global": True}),
                Board(id="outside", name="Outside", owner_id="other", realm_id="local"),
            ])
            await session.flush()
            session.add_all([
                archived, _draft_spec(actor, "active", skip_code_evidence_coverage=True),
                _draft_spec(ActorContext("other", "mcp", board_id="outside"), "foreign"),
            ])
            await session.flush()
            session.add(Card(id="derived", board_id="work", spec_id="legacy", title="Derived task", created_by="reader"))

        legacy = await native_mcp.mcp.get_tool("okto_pulse_get_spec")
        async with Client(build_lite_mcp_host(authorize, lambda principal: uows(actor=principal))) as mcp:
            async def read(identity, **options):
                arguments = {"board_id": "work", "target_type": "spec", "profile": "detail", "target_id": identity}
                return await mcp.call_tool_mcp("pulse_read", arguments | options)

            result = await read("legacy")
            assert not result.isError, result.content
            detail = result.structuredContent
            expected = json.loads(await legacy.fn(board_id="work", spec_id="legacy"))
            assert detail["result"] == expected
            assert detail["profile"] == "detail"
            assert detail["provenance"] == [{"type": "spec", "id": "legacy"}]
            assert expected["archived"] and expected["pre_archive_status"] == "draft"
            assert expected["project_structure_revision"] == 4
            assert expected["project_structure_digest"] == canonical_project_structure_digest(structure)
            assert expected["skip_code_evidence_coverage_global"] and expected["skip_code_evidence_coverage_effective"]
            assert expected["skip_code_evidence_coverage"] is False
            assert [row["id"] for row in expected["cards"]] == ["derived"]
            assert expected["functional_requirements"][0]["id"] == "fr_read"
            assert expected["test_scenarios"][0]["id"] == "sc_legacy"
            assert expected["business_rules"][0]["id"] == "br_read"
            assert expected["api_contracts"][0]["id"] == "api_read"
            assert expected["decisions"][0]["id"] == "dec_store"

            for identity in ("legacy", "active"):
                full = await read(identity, profile="full")
                assert not full.isError, full.content
                contract = full.structuredContent["result"]["execution_contract"]
                if identity == "legacy":
                    assert contract is None
                else:
                    assert contract["spec_id"] == "active"
                summary = await read(identity, profile="summary")
                assert not summary.isError and summary.structuredContent["result"]["id"] == identity

            current = ActorContext("reader", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                                   permissions=("board.read", "spec.entity.read", "spec.integration_requirements.read"))
            limited = await read("legacy")
            assert not limited.isError, limited.content
            projected = limited.structuredContent["result"]
            assert projected == json.loads(await legacy.fn(board_id="work", spec_id="legacy"))
            assert projected["integration_requirements"][0]["id"] == "ir_save"
            assert "observability_requirements" not in projected
            assert limited.structuredContent["revision"] != detail["revision"]
            current = actor

            load_spec = GetSpecUseCase.execute

            async def change_after_board_lookup(use_case, command, **kwargs):
                async with factory.begin() as writer:
                    await writer.execute(update(Board).where(Board.id == "work").values(
                        settings={"skip_code_evidence_coverage_global": False},
                    ))
                    await writer.execute(update(Card).where(Card.id == "derived").values(title="Updated task"))
                return await load_spec(use_case, command, **kwargs)

            with monkeypatch.context() as snapshot:
                snapshot.setattr(GetSpecUseCase, "execute", change_after_board_lookup)
                in_progress = await read("legacy")
            assert not in_progress.isError, in_progress.content
            assert in_progress.structuredContent == detail
            changed = (await read("legacy")).structuredContent
            assert changed["result"]["skip_code_evidence_coverage_effective"] is False
            assert changed["result"]["cards"][0]["title"] == "Updated task"
            assert changed["revision"] != detail["revision"]
            covered_by_spec = (await read("active")).structuredContent["result"]
            assert covered_by_spec["skip_code_evidence_coverage"] and covered_by_spec["skip_code_evidence_coverage_effective"]

            for refused, code in (
                (await read("foreign"), "NOT_FOUND"),
                (await read("legacy", board_id="outside"), "NOT_FOUND"),
                (await read("legacy", limit=1), "VALIDATION_ERROR"),
                (await read("legacy", cursor="next"), "VALIDATION_ERROR"),
                (await read("legacy", target_type="ideation"), "VALIDATION_ERROR"),
            ):
                assert refused.isError and refused.structuredContent["error"]["code"] == code
        forbid_commit.assert_not_awaited()
    finally:
        await engine.dispose()
