from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid5

from fastapi import FastAPI
from fastmcp import Client
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
import pytest

from core.domain.guideline_semantic_findings_v2 import project_semantic_metric_findings_v2
from core.infra.config import configure_settings
from core.mcp.catalog import CoreMcpCatalog
from core.models.schemas import GuidelineCreate
from core.mcp.policy_governance_tools import register_policy_governance_tools
from core.ports.mcp_resources import StaticMcpResourceCatalog, freeze_mcp_resource_catalog
from core.ports.relational_application import register_relational_application_adapter
from pulse_lite.adapters.current_relational_schema import current_schema_contract, initialize_current_schema
from pulse_lite.adapters.mcp_host import CommunityMcpHostProvider
from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.relational_effects import register_community_relational_effects
from pulse_lite.adapters.sqlalchemy_database import configure_community_database
from pulse_lite.adapters.sqlalchemy_semantic_guideline_v2 import CommunitySqlAlchemySemanticGuidelineAssessmentV2
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api.auth_deps import get_current_principal
from pulse_lite.api.router import api_router
from pulse_lite.auth import LocalAuthProvider
from pulse_lite.config import CommunitySettings

from test_skb31_semantic_pinpoint_v2_persistence import _request, _seed_semantic_authority


def test_lite_guideline_create_accepts_context_and_rejects_custom_metrics():
    payload = {"title": "Review guidance", "content": "Check the source."}
    assert GuidelineCreate.model_validate(payload).content == payload["content"]
    with pytest.raises(ValidationError, match="custom metric authoring"):
        GuidelineCreate.model_validate({**payload, "metrics": [{"code": "custom"}]})


def _policy_values(value):
    """Compare native fields across edition aliases, nullable fields and timestamp encodings."""
    if isinstance(value, list):
        return [_policy_values(item) for item in value]
    if isinstance(value, dict):
        return {
            ("subject_edition" if field == "validation_edition" else field):
            datetime.fromisoformat(item) if field.endswith("_at") and isinstance(item, str) else _policy_values(item)
            for field, item in value.items() if item is not None
        }
    return value


def _differences(left, right, path=()):
    if left == right:
        return []
    if isinstance(left, dict) and isinstance(right, dict):
        return [
            item
            for key in sorted(left.keys() | right.keys())
            for item in _differences(left.get(key), right.get(key), (*path, key))
        ]
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return [
            item
            for index, (first, second) in enumerate(zip(left, right, strict=True))
            for item in _differences(first, second, (*path, str(index)))
        ]
    return [(".".join(path), left, right)]


@pytest.mark.asyncio
async def test_legacy_guideline_retirement_and_nullable_waiver_expiry_replay_over_rest(tmp_path):
    runtime = configure_community_database(f"sqlite+aiosqlite:///{tmp_path / 'guideline-migration.db'}")
    settings = CommunitySettings(
        data_dir=str(tmp_path / "data"), kg_base_dir=str(tmp_path / "kg"), kg_embedding_mode="stub",
        guideline_policy_cursor_signing_key="migration-fixture-signing-key-0123456789",
    )
    configure_settings(settings)
    register_community_relational_effects(settings=settings)
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    uows = CommunityUnitOfWorkFactory(runtime.session_factory)
    principal = replace(await LocalAuthProvider().authenticate(None), subject="board-owner")

    app = FastAPI()
    app.include_router(api_router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=uows)
    app.dependency_overrides[get_current_principal] = lambda: principal

    try:
        await initialize_current_schema(runtime.engine, current_schema_contract())
        async with runtime.session_factory.begin() as session:
            authority = await _seed_semantic_authority(session)
            sealed = await CommunitySqlAlchemySemanticGuidelineAssessmentV2(session).save_semantic_assessment_v2(
                _request(*authority),
            )
        board_id, subject_id, revision, binding = authority
        finding, = project_semantic_metric_findings_v2(sealed.receipt)

        async def authorize(candidate):
            if candidate == board_id:
                return SimpleNamespace(agent_id=principal.subject, agent_name="Board owner", realm_id="local",
                                       permissions=principal.claims["permissions"])

        catalog = CoreMcpCatalog(name="native-guideline-migration", version="0.4.3")
        register_policy_governance_tools(catalog, get_board_agent=authorize, get_uow=lambda: uows,
                                         get_settings=lambda: settings)
        resources = freeze_mcp_resource_catalog(StaticMcpResourceCatalog("guideline-migration", (), precedence=1))
        native_server = CommunityMcpHostProvider().materialize_catalog(
            catalog, resource_catalog=resources, projection_identity=resources.identity,
        )
        async with (
            Client(native_server) as native,
            AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/") as rest,
        ):
            async def legacy(name, **arguments):
                result = await native.call_tool_mcp(f"okto_pulse_{name}", {"board_id": board_id, **arguments})
                assert not result.isError, result.content
                outcome = result.structuredContent
                assert outcome["outcome"] == "success", outcome
                return _policy_values(outcome["data"])

            async def request(method, path, status=200, **kwargs):
                result = await rest.request(method, path, **kwargs)
                assert result.status_code == status, result.text
                return result.json()

            board_path = f"boards/{board_id}"
            guide = await request("POST", "guidelines", 201, json={
                "title": "Retiring guidance", "content": "Keep records of each planned change.",
                "tags": ["migration"], "scope": "global",
            })
            guideline_path = f"{board_path}/guidelines/{guide['id']}"
            retirement = {"status": "retired", "reason": "Policy consolidated", "idempotency_key": "retire-default"}
            retired = await request("POST", f"{guideline_path}/retire", json=retirement)
            expected_id = str(uuid5(UUID("dd3e22d4-c700-5e18-a5f6-ce7fa2ff27ad"),
                                    f"guideline-retirement:{board_id}:retire-default"))
            assert retired["retirement"]["retirement_id"] == expected_id
            assert await request("POST", f"{guideline_path}/retire", json={**retirement, "retirement_id": expected_id}) == retired
            assert await legacy("retire_guideline", guideline_id=guide["id"], **retirement) == _policy_values(retired)

            assessments = f"{board_path}/semantic-guideline-assessments"
            current = await request("GET", f"{assessments}/current", params={
                "subject_type": "ideation", "subject_id": subject_id, "binding_id": binding.binding_id,
            })
            native_current = await legacy("get_current_semantic_guideline_assessment", entity_type="ideation",
                                          subject_id=subject_id, binding_id=binding.binding_id)
            assert native_current == _policy_values(current)
            archived = await request("GET", f"{assessments}/{finding.receipt_id}")
            native_archived = await legacy("get_semantic_guideline_assessment", receipt_id=finding.receipt_id)
            assert native_archived == _policy_values(archived), _differences(native_archived, _policy_values(archived))
            filters = {"subject_id": subject_id, "binding_id": binding.binding_id, "guideline_id": revision.guideline_id}
            for tool, path, extra in (
                ("list_semantic_guideline_assessments", assessments, {}),
                ("list_semantic_guideline_findings", f"{board_path}/semantic-guideline-findings",
                 {"receipt_id": finding.receipt_id, "metric_id": finding.metric_id}),
            ):
                native_page = await legacy(tool, entity_type="ideation", profile="summary", limit=1, **filters, **extra)
                page = await request("GET", path, params={
                    "subject_type": "ideation", "projection": "summary", "limit": 1, **filters, **extra,
                })
                assert _policy_values({"limit": 1, **page}) == native_page
                assert len(page["items"]) == 1

            waivers = f"{board_path}/policy-waivers"
            waiver = {
                "metric_result_id": finding.metric_result_id, "finding_id": finding.finding_id,
                "receipt_id": finding.receipt_id, "justification": "Documented exception",
                "evidence_refs": [{
                    "source_type": ref.source_type, "source_id": ref.source_id,
                    "source_version": ref.source_version, "content_hash": ref.content_hash,
                } for ref in finding.evidence_refs],
                "idempotency_key": "waiver-default-expiry",
            }
            await request("POST", waivers, 400, json=waiver)
            rest_waiver = {**waiver, "expires_at": None}
            created = await request("POST", waivers, 201, json=rest_waiver)
            assert await request("POST", waivers, 201, json=rest_waiver) == created
            replayed = await legacy("request_semantic_guideline_waiver", **waiver)
            assert replayed["replayed"]
            assert {field: replayed["mutation"]["waiver"][field] for field in created} == created

            evaluated_at = datetime.now(timezone.utc).isoformat()
            waiver_path = f"{waivers}/{created['waiver_id']}"
            view = await request("GET", waiver_path, params={"evaluated_at": evaluated_at})
            assert view["waiver"].get("expires_at") is None
            assert await legacy("get_semantic_guideline_waiver", waiver_id=created["waiver_id"],
                                evaluated_at=evaluated_at) == _policy_values(view)
            page = await request("GET", waivers, params={
                "evaluated_at": evaluated_at, "subject_type": "ideation", "finding_id": finding.finding_id, "limit": 1,
            })
            assert await legacy("list_semantic_guideline_waivers", evaluated_at=evaluated_at, entity_type="ideation",
                                finding_id=finding.finding_id, limit=1) == _policy_values({"limit": 1, **page})
            events = await request("GET", f"{waiver_path}/events")
            assert await legacy("list_semantic_guideline_waiver_events", waiver_id=created["waiver_id"]) == _policy_values(events)
    finally:
        await runtime.engine.dispose()
