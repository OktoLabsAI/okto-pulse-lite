"""Full MCP investigation on an isolated project. No running board is used."""
from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastmcp import Client

from core.application.use_cases.base import ActorContext
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.lite_mcp_host import build_lite_mcp_host
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, Ideation, Refinement
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.config import CommunitySettings
from pulse_lite.inbound import lite_mcp_evidence
from pulse_lite.inbound.lite_mcp_access import _BOARD_OPERATIONS


@pytest.mark.asyncio
async def test_investigation_receipt_and_evidence_round_trip(tmp_path, monkeypatch):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'observations.db'}")
    settings = CommunitySettings(data_dir=str(tmp_path), kg_base_dir=str(tmp_path / "kg"), kg_embedding_mode="stub")
    register_community_relational_effects(settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter(enable_lite_progress_completion=True))
    monkeypatch.setattr(lite_mcp_evidence, "get_settings",
                        lambda: SimpleNamespace(guideline_policy_cursor_signing_key="test-only-" * 5))
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    actor = ActorContext("agent", "mcp", actor_kind="agent", board_id="work", realm_id="local",
                         permissions=_BOARD_OPERATIONS)

    async def resolve(board_id):
        return actor if board_id == actor.board_id else None

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            session.add(Agent(id="agent", name="Agent", created_by="owner", api_key="fixture", api_key_hash="fixture"))
            session.add(Board(id="work", name="Work", owner_id="owner", realm_id="local"))
            await session.flush()
            session.add(AgentBoard(board_id="work", agent_id="agent", granted_by="owner"))
            session.add(Ideation(id="idea", board_id="work", title="Idea", created_by="owner"))
            await session.flush()
            session.add(Refinement(id="refine", board_id="work", ideation_id="idea", title="Design",
                                   delivery_context="brownfield", created_by="owner"))
        host = build_lite_mcp_host(resolve, lambda resolved: uows(actor=resolved))
        async with Client(host) as client:
            async def save(request_id, **data):
                response = await client.call_tool_mcp("pulse_resource_save", dict(
                    board_id="work", resource_type="code_evidence", request_id=request_id, **data,
                ))
                assert not response.isError, response.content
                return response.structuredContent["result"]

            async def read(kind, identity):
                result = await client.call_tool_mcp("pulse_read", dict(
                    board_id="work", target_type=kind, target_id=identity,
                ))
                assert not result.isError, result.content
                return result.structuredContent["result"]

            target = dict(subject_type="refinement", subject_id="refine", expected_subject_version=1)
            start = await save("inspect", start_investigation=target)
            assert start == await save("inspect", start_investigation=target)
            request = start["request"]
            revision = "a" * 40
            observation = dict(
                request_id=request["id"], challenge_token=start["challenge_token"], contract_version=2,
                outcome="evidence_applicable", capabilities=request["required_capabilities"],
                declared_revision=revision, source_identity_digest="a" * 64,
                workspace_state=dict(workspace_state_id="workspace", declared_dirty=False,
                                     reproducibility_claim="committed", fingerprint_algorithm="sha256",
                                     manifest_digest=sha256(revision.encode()).hexdigest(), manifest_entry_count=1),
                tooling=dict(tool_id="fixture-agent", tool_version="1", method_id="fixture"),
                observed_at=datetime.now(timezone.utc).isoformat(),
            )
            receipt = (await save("capture", submit_receipt=observation))["receipt"]
            assert (await read("investigation_receipt", receipt["id"]))["receipt"]["id"] == receipt["id"]
            proof = dict(
                contract_version=2, investigation_receipt_id=receipt["id"], parent_type="refinement",
                parent_id="refine", evidence_type="structure", claim="The module owns the adapter.",
                selector=dict(kind="file", relative_path="src/module.py"), declared_source_content_sha256="b" * 64,
                source_role="existing_constraint", relevance_summary="Reuse the module boundary.",
                scope_relation="Constrains the adapter.", source_origin="Committed source baseline.",
                baseline_provenance=dict(presence="committed_snapshot", workspace_state_id="workspace"),
            )
            evidence = (await save("capture-proof", submit_evidence=proof))["evidence"]
            assert (await read("code_evidence", evidence["id"]))["id"] == evidence["id"]
    finally:
        await runtime.engine.dispose()
