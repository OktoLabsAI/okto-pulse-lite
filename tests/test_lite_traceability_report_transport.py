from datetime import datetime, timezone
import json

import pytest
from sqlalchemy import select

from core.domain.code_traceability import RefinementSourceContextManifestV2, build_source_context_summary_v2
from core.domain.delivery_inventory import COLLECTIONS
from core.domain.enums import BugSeverity, CardType, IdeationStatus, RefinementStatus
from core.domain.realm import RealmScope
from core.mcp import server as legacy_mcp
from pulse_lite.adapters import sqlalchemy_traceability_read_model
from pulse_lite.adapters.sqlalchemy_models import (
    ArchitectureDesign, Card, Ideation, Refinement, RefinementSnapshot, Spec, SpecKnowledgeBase, Story, StoryIdeationLink, Topic,
)

from test_lite_mcp_spec_children import _draft_spec
from test_lite_validation_transport import validation_transports  # noqa: F401


def _native(response):
    if isinstance(response, str):
        return json.loads(response)
    return response.payload or response.structured_content()


async def _seed(factory, actor):
    scope = {"board_id": "work", "created_by": actor.actor_id}
    async with factory.begin() as session:
        session.info["realm_scope"] = RealmScope.local()
        session.add(Topic(id="topic", name="Result delivery", **scope))
        await session.flush()
        session.add_all([
            Story(id="story", topic_id="topic", title="A saved result", description="Keep the result available", **scope),
            Ideation(id="idea", title="Result delivery", status=IdeationStatus.DONE, **scope),
        ])
        await session.flush()
        snapshot = RefinementSourceContextManifestV2(
            refinement_id="refinement", refinement_version=1,
            summary=build_source_context_summary_v2(
                delivery_context=None, delivery_context_provenance=None, current_investigation_outcomes=(), evidence=(),
            ),
            current_receipts=(),
        )
        session.add_all([
            RefinementSnapshot(refinement_id="refinement", title="Refine results", version=1,
                               source_context_manifest=snapshot.as_dict(), source_context_sha256=snapshot.payload_sha256,
                               code_evidence_manifest=[], created_by=actor.actor_id),
            StoryIdeationLink(story_id="story", ideation_id="idea", **scope),
            Refinement(id="refinement", ideation_id="idea", title="Refine results", status=RefinementStatus.DONE, **scope),
        ])
        await session.flush()
        session.add_all([
            _draft_spec(actor, "direct", ideation_id="idea"),
            _draft_spec(actor, "nested", ideation_id="idea", refinement_id="refinement",
                        **{field: [] for _, field in COLLECTIONS if field not in
                           {"functional_requirements", "acceptance_criteria", "decisions"}},
                        functional_requirements=[{
                            "id": "fr_report", "text": "Expose the saved result", "linked_task_ids": ["work-card"],
                            "verification": {"mode": "explicit", "required_profiles": ["functional"]},
                            "implementation_plan": {"contributions": [{"card_id": "work-card", "scope": "whole_requirement"}]},
                        }],
                        decisions=[{"id": "dec_local", "title": "Use local store", "rationale": "Work offline", "status": "active"}],
                        acceptance_criteria=[{
                            "id": "ac_report", "text": "Display the result", "verification_profile": "functional",
                            "linked_task_ids": ["work-card"],
                            "requirement_links": [{"requirement_type": "functional_requirement", "requirement_id": "fr_report"}],
                        }],
                        test_scenarios=[{
                            "id": "ts_report", "title": "Result is retained", "status": "ready",
                            "verification_method": "automated_test", "scenario_type": "e2e",
                            "given": "A saved result", "when": "The report opens", "then": "The result appears",
                            "linked_criteria": ["ac_report"], "linked_task_ids": ["check"],
                        }],
                        screen_mockups=[{"id": "spec-preview", "title": "Spec view", "html_content": "<p>Result</p>"}]),
        ])
        await session.flush()
        session.add_all([
            Card(id="work-card", title="Implement results", spec_id="nested", **scope),
            Card(id="check", title="Check results", card_type=CardType.TEST, spec_id="nested",
                 test_scenario_ids=["ts_report"], **scope),
            Card(id="bug", title="Fix a blank result", card_type=CardType.BUG, spec_id="nested",
                 origin_task_id="work-card", linked_test_task_ids=["check"], expected_behavior="Result appears",
                 observed_behavior="Empty response", severity=BugSeverity.MAJOR,
                 created_at=datetime(2026, 10, 12, tzinfo=timezone.utc), **scope),
            SpecKnowledgeBase(id="spec-kb", spec_id="nested", title="Result storage", content="Knowledge body", created_by=actor.actor_id),
            ArchitectureDesign(id="spec-architecture", parent_type="spec", spec_id="nested",
                               title="Result architecture", global_description="Persist one record", **scope),
        ])


async def _lite(mcp, selector, **changes):
    return await mcp.call_tool_mcp("pulse_read", {
        "board_id": "work", "target_type": "traceability", "traceability": selector, **changes,
    })


def _legacy_drilldowns(value):
    if isinstance(value, list):
        for item in value:
            _legacy_drilldowns(item)
    if isinstance(value, dict):
        if "artifact_drilldown" in value:
            drilldown = value["artifact_drilldown"]
            drilldown["tool_name"] = "okto_pulse_get_traceability_report"
            del drilldown["arguments"]
        for item in value.values():
            _legacy_drilldowns(item)


@pytest.mark.asyncio
async def test_sdlc_report_preserves_native_hierarchy_artifacts_and_scope(validation_transports, monkeypatch):
    mcp, _, actor, factory, _ = validation_transports
    await _seed(factory, actor)

    async def versions():
        async with factory() as session:
            session.info["realm_scope"] = RealmScope.local()
            return (await session.execute(select(Spec.id, Spec.version, Spec.updated_at).order_by(Spec.id))).all()

    before = await versions()
    for selectors in ({}, {"spec_id": "nested"}, {"ideation_id": "idea"}, {"spec_id": "nested", "ideation_id": "idea"}):
        for include in (False, True):
            respective = {"view": "sdlc", **selectors, **({"include_artifacts": True} if include else {})}
            response = await _lite(mcp, respective)
            assert not response.isError, response.content
            payload = response.structuredContent
            assert payload["profile"] == "traceability" and payload["view"] == "sdlc"
            assert payload["provenance"] == [{"type": "board", "id": "work"}]
            report = payload["result"]
            legacy = _native(await legacy_mcp.okto_pulse_get_traceability_report.fn(
                board_id="work", **selectors, include_artifacts=include,
            ))
            assert report["summary"]["stories"] == 1
            idea = report["ideations"][0]
            assert [story["id"] for story in idea["stories"]] == ["story"]
            assert [spec["id"] for spec in idea["direct_specs"]] == ([] if "spec_id" in selectors else ["direct"])
            spec, = idea["refinements"][0]["specs"]
            assert spec["tests"][0]["linked_task_ids"] == ["check"]
            assert spec["bugs"][0]["origin_task_id"] == "work-card"
            assert "artifact_summary" not in spec["bugs"][0]
            if include:
                assert spec["artifacts"]["knowledge_bases"][0]["id"] == "spec-kb"
                task = next(card for card in spec["cards"] if card["id"] == "work-card")
                assert task["resolved_artifacts"]["screen_mockups"][0]["html_content"] == "<p>Result</p>"
                assert task["resolved_artifacts"]["architecture_designs"][0]["id"] == "spec-architecture"
            else:
                assert "artifacts" not in spec
                assert spec["artifact_summary"]["artifact_ids"]["knowledge_bases"] == ["spec-kb"]
                drilldown = spec["artifact_summary"]["artifact_drilldown"]
                assert drilldown["tool_name"] == "pulse_read"
                details = await mcp.call_tool_mcp(drilldown["tool_name"], drilldown["arguments"])
                assert not details.isError
                assert details.structuredContent["result"]["filters"] == report["filters"]
                _legacy_drilldowns(report)
            assert report == legacy

    for selector, code in (
        ({"view": "sdlc", "spec_id": "absent"}, "NOT_FOUND"),
        ({"view": "sdlc", "include_artifacts": "true"}, "VALIDATION_ERROR"),
        ({"view": "coverage", "subject_ref": "spec:nested", "ideation_id": "idea"}, "VALIDATION_ERROR"),
    ):
        rejected = await _lite(mcp, selector)
        assert rejected.isError and rejected.structuredContent["error"]["code"] == code, rejected.content
    foreign = await _lite(mcp, {"view": "sdlc"}, board_id="other")
    assert foreign.isError and foreign.structuredContent["error"]["code"] == "NOT_FOUND"
    monkeypatch.setattr(sqlalchemy_traceability_read_model, "_CODE_TRACEABILITY_REPORT_CONTEXT_LIMIT", 2)
    oversized = await _lite(mcp, {"view": "sdlc"})
    assert oversized.isError and oversized.structuredContent["error"]["code"] == "CONFLICT"
    assert oversized.structuredContent["error"]["details"]["reason"] == "code_traceability_report_context_limit_exceeded"
    assert await versions() == before


def _stable_query(result):
    # This timestamp describes when the query was evaluated. Cursors are
    # scoped to each transport's principal and compared through their pages.
    freshness = result["projection_freshness"]
    return {**result, "projection_freshness": {key: value for key, value in freshness.items() if key != "checked_at"},
            "next_cursor": bool(result["next_cursor"])}


@pytest.mark.asyncio
async def test_traceability_queries_reuse_native_rest_and_mcp_semantics(validation_transports):
    mcp, rest, actor, factory, _ = validation_transports
    await _seed(factory, actor)
    prefix = "/api/v1/boards/work"
    queries = (
        ({"view": "bugs", "group_by": "severity", "date_from": "2026-10-01", "date_to": "2026-10-15"},
         "/analytics/bug-clusters", {"group_by": "severity", "from": "2026-10-01", "to": "2026-10-15"}),
        ({"view": "coverage", "subject_ref": "spec:nested", "graph_mode": "detail"},
         "/specs/nested/coverage", {"graph_mode": "detail"}),
        ({"view": "impact", "subject_ref": "spec:nested:decision:dec_local", "max_depth": 2},
         "/specs/nested/decisions/dec_local/impact", {"max_depth": 2}),
        ({"view": "lineage", "subject_ref": "spec:nested", "max_depth": 2},
         "/lineage", {"subject_ref": "spec:nested", "max_depth": 2}),
    )
    for selector, path, params in queries:
        selector = {**selector, "limit": 1, "timeout_ms": 10000}
        params = {**params, "limit": 1, "timeout_ms": 10000}
        lite = await _lite(mcp, selector)
        assert not lite.isError, (selector, lite.content)
        result = lite.structuredContent["result"]
        assert lite.structuredContent["view"] == result["view"] == selector["view"]
        http = await rest.get(prefix + path, params=params)
        assert http.status_code == 200, http.text
        legacy = _native(await legacy_mcp.okto_pulse_get_traceability_report.fn(board_id="work", query=selector))
        assert _stable_query(result) == _stable_query(legacy) == _stable_query(http.json()), selector
        if cursor := result["next_cursor"]:
            next_lite = await _lite(mcp, {**selector, "cursor": cursor})
            next_http = await rest.get(prefix + path, params={**params, "cursor": http.json()["next_cursor"]})
            assert not next_lite.isError and next_http.status_code == 200
            assert _stable_query(next_lite.structuredContent["result"]) == _stable_query(next_http.json())

    invalid = await _lite(mcp, {"view": "bugs", "cursor": "no-window"})
    assert invalid.isError and invalid.structuredContent["error"]["details"]["reason"] == "bug_clusters_cursor_window_required"
    actor.permissions = tuple(flag for flag in actor.permissions if flag != "kg.query.related_context")
    blocked = await _lite(mcp, {"view": "impact", "subject_ref": "spec:nested:decision:dec_local"})
    assert blocked.isError and blocked.structuredContent["error"]["code"] == "POLICY_BLOCKED"
