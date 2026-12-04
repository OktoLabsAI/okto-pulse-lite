"""Follow public REST recovery actions against the native readiness store."""

from urllib.parse import parse_qs

from fastapi import FastAPI
import httpx
import pytest

from pulse_lite.adapters.readiness_projection_worker import ReadinessProjectionProcessor
from pulse_lite.adapters.sqlalchemy_models import ReadinessJobRow
from pulse_lite.adapters.worker_runners import TrackedBlockingExecution
from pulse_lite.api import code_traceability as api
from test_delivery_evidence_integration import SPEC_ID, ledger
from test_delivery_readiness_surfaces import surfaces, url


pytestmark = [pytest.mark.asyncio, pytest.mark.parametrize("ledger", ["native_schema"], indirect=True)]
EVIDENCE_PATH = "/api/v1" + url()
PROJECTION_PATH = EVIDENCE_PATH.replace("/delivery-evidence", "/delivery-readiness-projection")
SUMMARY_PATH = EVIDENCE_PATH.replace("/delivery-evidence", "/delivery-summary")


def client(rest):
    app = FastAPI()
    app.mount("/api/v1", rest)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def recovery(response, status, code, action, path, **query):
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    detail = response.json()["detail"]
    assert detail["code"] == code, detail
    remediation, = detail["remediation"]
    assert set(remediation) == {"action", "method", "path"}
    assert remediation["action"] == action and remediation["method"] == "GET"
    target = httpx.URL(remediation["path"])
    assert not target.is_absolute_url and target.path == path
    assert parse_qs(target.query.decode()) == {key: [str(value)] for key, value in query.items()}
    return remediation["path"]


async def test_pending_readiness_retries_same_card_and_filters_after_publication(ledger, monkeypatch):
    session, _, _ = ledger
    rest, _, uow = await surfaces(session, monkeypatch)
    query = {"view": "readiness", "card_id": "task", "phase": "verification", "limit": 1}
    async with client(rest) as http:
        pending = await http.get(EVIDENCE_PATH, params=query)
        retry = recovery(pending, 503, "readiness_assessment_unavailable", "review_readiness_query",
                         EVIDENCE_PATH, **query)
        assert pending.json()["detail"]["retryable"] is True
        assert pending.json()["detail"]["details"] == {"native_code": "readiness_projection_pending"}
        assert await ReadinessProjectionProcessor(session.bind, TrackedBlockingExecution()).process_once() == 1
        current = await http.get(retry)
    assert current.status_code == 200, current.text
    assert current.json()["scope"]["card_id"] == "task"
    uow.commit.assert_not_awaited()


async def test_stale_readiness_restarts_without_snapshot_or_issue_id(ledger, monkeypatch):
    session, _, _ = ledger
    rest, _, _ = await surfaces(session, monkeypatch)
    assert await ReadinessProjectionProcessor(session.bind, TrackedBlockingExecution()).process_once() == 1
    query = {"view": "readiness", "card_id": "task", "phase": "verification", "limit": 1}
    async with client(rest) as http:
        stale = await http.get(EVIDENCE_PATH, params={**query, "snapshot_id": "f" * 64, "issue_id": "old-issue"})
        retry = recovery(stale, 409, "readiness_cursor_stale", "restart_readiness_query", EVIDENCE_PATH, **query)
        assert stale.json()["detail"]["retryable"] is True
        current = await http.get(retry)
    assert current.status_code == 200, current.text
    assert current.json()["scope"]["card_id"] == "task"


async def test_summary_and_projection_recovery_keep_their_own_valid_filters(ledger, monkeypatch):
    session, _, _ = ledger
    rest, _, _ = await surfaces(session, monkeypatch)
    assert await ReadinessProjectionProcessor(session.bind, TrackedBlockingExecution()).process_once() == 1
    async with client(rest) as http:
        invalid = await http.get(SUMMARY_PATH, params={"group": "pending", "limit": 2, "edition": "unknown"})
        retry = recovery(invalid, 422, "readiness_query_invalid", "review_readiness_query", SUMMARY_PATH,
                         group="pending", limit=2)
        summary = await http.get(retry)
        assert summary.status_code == 200, summary.text
        invalid = await http.get(PROJECTION_PATH, params={"card_id": "task", "unit_limit": 2, "cursor": "expired"})
        retry = recovery(invalid, 422, "readiness_query_invalid", "review_readiness_query", PROJECTION_PATH,
                         card_id="task", unit_limit=2)
        projection = await http.get(retry)
    assert projection.status_code == 200, projection.text
    assert projection.json()["scope"]["card_id"] == "task"


@pytest.mark.parametrize("suffix", ["/readiness/requeue", "/delivery-readiness-projection/requeue"])
async def test_requeue_conflict_recovers_to_read_and_never_retries_post(ledger, monkeypatch, suffix):
    session, _, _ = ledger
    rest, _, uow = await surfaces(session, monkeypatch)
    rest.dependency_overrides[api.get_read_unit_of_work] = lambda: uow
    job = await session.get(ReadinessJobRow, f"{SPEC_ID}:1")
    assert job is not None
    job.state, job.error_code = "terminal", "storage_unavailable"
    revision = job.requested_revision
    await session.commit()
    path = EVIDENCE_PATH.removesuffix("/delivery-evidence") + suffix
    async with client(rest) as http:
        refused = await http.post(path, json={"edition": 1, "expected_target_revision": revision + 1,
                                             "idempotency_key": "stale-requeue", "reason": "Read current state"})
        retry = recovery(refused, 409, "readiness_requeue_conflict", "review_readiness_query", PROJECTION_PATH)
        projection = await http.get(retry)
    assert projection.status_code == 200, projection.text
    await session.refresh(job)
    assert (job.state, job.requested_revision) == ("terminal", revision)
