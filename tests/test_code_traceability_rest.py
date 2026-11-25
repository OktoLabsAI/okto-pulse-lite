"""REST parity and architectural boundary tests for Code Traceability."""

from __future__ import annotations

import ast
import base64
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
import httpx
from pydantic import SecretStr
import pytest
from sqlalchemy import select

from pulse_lite.adapters.relational_application import CommunityRelationalApplicationAdapter
from pulse_lite.adapters.sqlalchemy_models import Agent, AgentBoard, Board, CodeEvidenceRow
from pulse_lite.adapters.sqlalchemy_unit_of_work import CommunityUnitOfWorkFactory
from pulse_lite.api import boards as boards_api
from pulse_lite.api import code_traceability as api
from pulse_lite.config import CommunitySettings
from core.domain.code_traceability import (
    CodeInvestigationSubmissionLimitExceeded,
    CodeInvestigationUnavailable,
    CodeTraceabilityPageCursor,
    CodeTraceabilityRemediation,
)
from core.ports.code_traceability import (
    CodeTraceabilityRevisionConflict,
)
from core.ports.authentication import Principal
from core.ports.mcp_auth import AgentAuthSession
from core.ports.permission_policy import registered_permission_flags
from core.ports.relational_application import register_relational_application_adapter
from core.infra.config import configure_settings
from test_spec_validation_lifecycle_gate import _new_spec
from test_spec_validation_native_gate import USER_ID, db_factory  # noqa: F401


def test_transport_bodies_exclude_every_path_owned_identifier() -> None:
    expectations = {
        api.StartCodeInvestigationBody: {"board_id"},
        api.CodeInvestigationReceiptBody: {"board_id", "request_id"},
        api.CodeEvidenceBody: {"board_id"},
        api.CodeEvidenceSupersessionBody: {
            "board_id",
            "supersedes_evidence_id",
        },
        api.CodeEvidenceRevokeBody: {"board_id", "evidence_id"},
        api.CodeEvidenceSpecLinkBody: {"board_id", "spec_id"},
        api.CodeEvidenceDispositionBody: {
            "board_id",
            "spec_id",
            "evidence_id",
        },
        api.SpecCodeEvidenceRebasePreviewBody: {"board_id", "spec_id"},
        api.SpecCodeEvidenceRebaseApplyBody: {"board_id", "spec_id"},
        api.ImplementationTargetCreateBody: {"board_id", "card_id"},
        api.ImplementationTargetUpdateBody: {
            "board_id",
            "card_id",
            "target_id",
        },
        api.ImplementationTargetResolutionBody: {
            "board_id",
            "card_id",
            "target_id",
        },
        api.ImplementationTargetExecutionBody: {
            "board_id",
            "card_id",
            "target_id",
        },
        api.TargetOverlapAcknowledgementBody: {"board_id", "card_id"},
        api.CodeTraceabilityWaiverBody: {"board_id"},
    }
    for body, forbidden in expectations.items():
        assert forbidden.isdisjoint(body.model_fields)
        assert body.model_config["extra"] == "forbid"


def test_rest_error_envelope_matches_typed_core_contract() -> None:
    error = CodeInvestigationUnavailable(
        details={"reason": "agent_reported_unavailable"},
        remediation=(
            CodeTraceabilityRemediation(
                "rerun_external_agent_check",
                "okto_pulse_start_code_investigation",
            ),
        ),
    )
    projected = api._http_error(error)
    assert projected.status_code == 409
    assert projected.detail == error.to_error_dict()

    persistence_error = CodeTraceabilityRevisionConflict(
        details={"target_id": "target-1"}
    )
    projected_persistence = api._http_error(persistence_error)
    assert projected_persistence.status_code == 409
    assert projected_persistence.detail == persistence_error.to_error_dict()

    quota_error = CodeInvestigationSubmissionLimitExceeded(
        details={"reason": "open_request_limit"}
    )
    projected_quota = api._http_error(quota_error)
    assert projected_quota.status_code == 409
    assert projected_quota.detail == quota_error.to_error_dict()


def _projection_rest_app(uow: object) -> FastAPI:
    app = FastAPI()
    app.include_router(api.router)

    async def principal() -> Principal:
        return Principal(subject="rest-user", realm_id="local")

    async def unit_of_work() -> object:
        return uow

    app.dependency_overrides[api.require_principal] = principal
    app.dependency_overrides[api.get_unit_of_work] = unit_of_work
    app.dependency_overrides[api.get_code_traceability_unit_of_work] = unit_of_work
    return app


@pytest.mark.asyncio
async def test_projection_route_maps_detail_gate_contract_error_to_409(
    monkeypatch,
) -> None:
    calls: list[object] = []

    class ProjectionUseCaseSpy:
        async def execute(self, command, **_kwargs):
            calls.append(command)
            raise AssertionError("invalid query must not reach the use case")

    monkeypatch.setattr(
        api,
        "GetCodeTraceabilityProjectionUseCase",
        ProjectionUseCaseSpy,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_projection_rest_app(object())),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/boards/board-1/code-traceability-projection",
            params={
                "subject_type": "spec",
                "subject_id": "spec-1",
                "subject_version": 7,
                "profile": "detail",
                "context_scope": "gate",
            },
        )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == (
        "code_traceability_gate_profile_full_required"
    )
    assert calls == []


@pytest.mark.asyncio
async def test_projection_route_accepts_full_gate_and_executes_use_case(
    monkeypatch,
) -> None:
    calls: list[tuple[object, object, object]] = []
    uow = object()

    class ProjectionUseCaseSpy:
        async def execute(self, command, *, actor, uow):
            calls.append((command, actor, uow))
            return {
                "profile": command.profile,
                "context_scope": command.context_scope,
            }

    monkeypatch.setattr(
        api,
        "GetCodeTraceabilityProjectionUseCase",
        ProjectionUseCaseSpy,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_projection_rest_app(uow)),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/boards/board-1/code-traceability-projection",
            params={
                "subject_type": "spec",
                "subject_id": "spec-1",
                "subject_version": 7,
                "profile": "full",
                "context_scope": "gate",
            },
        )

    assert response.status_code == 200
    assert response.json() == {"profile": "full", "context_scope": "gate"}
    assert len(calls) == 1
    command, actor, received_uow = calls[0]
    assert command.profile.value == "full"
    assert command.context_scope.value == "gate"
    assert actor.board_id == "board-1"
    assert received_uow is uow




def test_cursor_is_signed_and_bound_to_board_and_filters(monkeypatch) -> None:
    monkeypatch.setattr(
        api,
        "get_settings",
        lambda: SimpleNamespace(
            guideline_policy_cursor_signing_key=SecretStr("k" * 64)
        ),
    )
    cursor = CodeTraceabilityPageCursor(
        created_at=datetime(2026, 8, 9, tzinfo=timezone.utc),
        item_id="evidence-1",
    )
    binding = api._cursor_binding(
        "code_evidence",
        "board-1",
        parent_type="spec",
    )
    encoded = api._encode_cursor(cursor, binding=binding)
    assert encoded is not None
    assert api._decode_cursor(encoded, binding=binding) == cursor

    replacement = "A" if encoded[-1] != "A" else "B"
    with pytest.raises(HTTPException) as tampered:
        api._decode_cursor(encoded[:-1] + replacement, binding=binding)
    assert tampered.value.status_code == 400

    with pytest.raises(HTTPException) as cross_scope:
        api._decode_cursor(
            encoded,
            binding=api._cursor_binding(
                "code_evidence",
                "board-2",
                parent_type="spec",
            ),
        )
    assert cross_scope.value.status_code == 400


def test_cursor_decode_uses_fixed_signature_boundary(monkeypatch) -> None:
    monkeypatch.setattr(
        api,
        "get_settings",
        lambda: SimpleNamespace(
            guideline_policy_cursor_signing_key=SecretStr("k" * 64)
        ),
    )
    binding = api._cursor_binding("code_evidence", "board-1")
    for index in range(1_000):
        cursor = CodeTraceabilityPageCursor(
            created_at=datetime(2026, 8, 9, tzinfo=timezone.utc),
            item_id=f"evidence-{index}",
        )
        encoded = api._encode_cursor(cursor, binding=binding)
        assert encoded is not None
        decoded = base64.urlsafe_b64decode(
            (encoded + "=" * (-len(encoded) % 4)).encode("ascii")
        )
        if b"." in decoded[-32:]:
            assert api._decode_cursor(encoded, binding=binding) == cursor
            break
    else:
        pytest.fail("fixture did not produce a signature containing the delimiter byte")


def test_routes_are_board_scoped_and_overlap_ack_is_card_scoped() -> None:
    paths = {route.path for route in api.router.routes}
    assert paths
    assert all(path.startswith("/boards/{board_id}/") for path in paths)
    assert (
        "/boards/{board_id}/cards/{card_id}/implementation-overlaps/acknowledgements"
        in paths
    )
    assert "/boards/{board_id}/code-evidence/{evidence_id}/revoke" in paths
    assert "/boards/{board_id}/code-evidence/legacy-classifications" not in paths
    assert "/boards/{board_id}/specs/{spec_id}/code-evidence/rebase/preview" in paths
    assert "/boards/{board_id}/specs/{spec_id}/code-evidence/rebase" in paths
    assert "/boards/{board_id}/implementation-overlap-acknowledgements" not in paths




def _write_rest_app(
    *,
    actor_kind: str,
    uow: object,
) -> FastAPI:
    app = FastAPI()
    app.include_router(api.router)

    async def principal() -> Principal:
        return Principal(
            subject="reviewer-1",
            realm_id="local",
            actor_kind=actor_kind,
        )

    async def unit_of_work() -> object:
        return uow

    app.dependency_overrides[api.require_principal] = principal
    app.dependency_overrides[api.get_unit_of_work] = unit_of_work
    app.dependency_overrides[api.get_code_traceability_unit_of_work] = unit_of_work
    return app


@pytest.mark.asyncio
async def test_code_evidence_rest_authenticates_active_agent_and_checks_board(monkeypatch) -> None:
    from pulse_lite.api import deps

    app = FastAPI()
    app.include_router(api.router)
    actors = []

    async def local_principal() -> Principal:
        return Principal(subject="local-user", realm_id="local", actor_kind="human")

    async def authenticate(credential):
        if credential.value in {"valid-key", "inactive-key"}:
            return AgentAuthSession(
                agent_id="agent-1",
                agent_name="Test Agent",
                is_active=credential.value == "valid-key",
                metadata={"realm_id": "local"},
            )
        return None

    async def agent_has_board_access(agent_id, board_id):
        return (agent_id, board_id) == ("agent-1", "assigned")

    class Factory:
        def resolve_realm_scope(self):
            return None

        @asynccontextmanager
        async def __call__(self, *, realm_scope, actor):
            actors.append(actor)
            yield SimpleNamespace(services=SimpleNamespace(agent_authentication=SimpleNamespace(
                agent_has_board_access=agent_has_board_access,
            )))

    class ReadEvidence:
        async def execute(self, command, *, actor, uow):
            assert actor.board_id == command.query.board_id
            return {"actor": actor.actor_id}

    app.state.code_traceability_authenticator = SimpleNamespace(authenticate=authenticate)
    app.dependency_overrides[api.require_principal] = local_principal
    monkeypatch.setattr(deps, "get_unit_of_work_factory", lambda request: Factory())
    monkeypatch.setattr(api, "ListCodeEvidenceUseCase", ReadEvidence)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
    ) as client:
        path = "/boards/assigned/code-evidence"
        local = await client.get(path)
        assert local.json() == {"actor": "local-user"}
        auth = {"Authorization": "Bearer valid-key"}
        agent = await client.get(path, headers=auth)
        assert agent.json() == {"actor": "agent-1"}
        denied = await client.get("/boards/unassigned/code-evidence", headers=auth)
        assert denied.status_code == 404
        assert denied.json()["detail"]["code"] == "not_found"
        for invalid in ("Bearer bad-key", "Bearer inactive-key", "Basic valid-key", ""):
            response = await client.get(path, headers={"Authorization": invalid})
            assert response.status_code == 401
            assert response.headers["WWW-Authenticate"] == "Bearer"

    assert [(actor.actor_id, actor.board_id) for actor in actors] == [
        ("local-user", "assigned"), ("agent-1", "assigned"), ("agent-1", "unassigned"),
    ]










def _contextual_evidence_payload() -> dict[str, object]:
    return {
        "contract_version": 2,
        "investigation_receipt_id": "receipt-1",
        "parent_type": "spec",
        "parent_id": "spec-1",
        "evidence_type": "structure",
        "claim": "The existing boundary constrains this delivery.",
        "selector": {
            "kind": "file",
            "relative_path": "src/module.py",
        },
        "declared_source_content_sha256": "b" * 64,
        "idempotency_key": "contextual-evidence-1",
        "source_role": "existing_constraint",
        "relevance_summary": "This boundary is directly relevant.",
        "scope_relation": "It constrains the target adapter.",
        "source_origin": "Committed source baseline.",
        "baseline_provenance": {
            "presence": "committed_snapshot",
            "workspace_state_id": "workspace-1",
        },
    }


@pytest.mark.asyncio
async def test_saved_board_receipt_content_controls_real_evidence_writes(db_factory):
    board_id, spec_id, agent_id = "board-1", "spec-1", "agent-1"
    configure_settings(CommunitySettings(
        guideline_policy_cursor_signing_key="traceability-policy-fixture-key-000000",
    ))
    register_relational_application_adapter(CommunityRelationalApplicationAdapter())
    async with db_factory.begin() as db:
        db.add(Board(id=board_id, name="Receipt policy", owner_id=USER_ID, realm_id="local"))
        await db.flush()
        db.add_all([
            _new_spec(id=spec_id, board_id=board_id, title="Evidence subject", created_by=USER_ID),
            Agent(id=agent_id, name="Fixture attestor", api_key="fixture-marker",
                  api_key_hash="a" * 64, created_by=USER_ID),
        ])
        await db.flush()
        db.add(AgentBoard(agent_id=agent_id, board_id=board_id, granted_by=USER_ID))

    app = FastAPI()
    app.include_router(boards_api.router, prefix="/boards")
    app.include_router(api.router)
    app.state.runtime_composition = SimpleNamespace(uow_factory=CommunityUnitOfWorkFactory(db_factory))
    claims = {"permissions": registered_permission_flags()}
    app.dependency_overrides[boards_api.require_principal] = lambda: Principal(
        subject=USER_ID, realm_id="local", actor_kind="human", claims=claims,
    )
    app.dependency_overrides[api.require_code_traceability_principal] = lambda: Principal(
        subject=agent_id, realm_id="local", actor_kind="agent", claims=claims,
    )
    board_route = f"/boards/{board_id}"
    requests_route = f"{board_route}/code-investigations"
    evidence_route = f"{board_route}/code-evidence"
    excerpt = "return value"
    excerpt_digest = sha256(excerpt.encode("utf-8")).hexdigest()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def save_policy(mode):
            patched = await client.patch(board_route, json={"settings": {"code_traceability": {
                "receipt_content": mode,
            }}})
            assert patched.status_code == 200, patched.text
            assert patched.json()["settings"]["code_traceability"]["receipt_content"] == mode
            async with db_factory() as db:
                board = await db.get(Board, board_id)
                assert board.settings["code_traceability"]["receipt_content"] == mode

        async def capture(mode, *, revision, source_ref=None):
            started = await client.post(requests_route, json={
                "subject_type": "spec", "subject_id": spec_id, "expected_subject_version": 1,
                "idempotency_key": f"start-{mode}", "source_ref": source_ref,
            })
            assert started.status_code == 201, started.text
            request = started.json()["request"]
            capabilities = request["required_capabilities"]
            assert ("safe_excerpt" in capabilities) is (mode == "safe_excerpt")
            submitted = await client.post(f"{requests_route}/{request['id']}/receipts", json={
                "contract_version": 2,
                "challenge_token": started.json()["challenge_token"],
                "outcome": "evidence_applicable",
                "capabilities": capabilities,
                "declared_revision": revision,
                "source_identity_digest": "a" * 64,
                "workspace_state": {
                    "workspace_state_id": f"workspace-{revision}", "declared_dirty": False,
                    "reproducibility_claim": "committed", "fingerprint_algorithm": "sha256",
                    "manifest_digest": sha256(revision.encode("utf-8")).hexdigest(),
                    "manifest_entry_count": 1,
                },
                "tooling": {"tool_id": "fixture-agent", "tool_version": "1", "method_id": "fixture"},
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "idempotency_key": f"capture-{mode}",
            })
            assert submitted.status_code == 201, submitted.text
            return submitted.json()["receipt"]

        await save_policy("safe_excerpt")
        receipt = await capture("safe_excerpt", revision="revision-1")
        payload = {
            **_contextual_evidence_payload(), "investigation_receipt_id": receipt["id"],
            "excerpt": excerpt, "excerpt_sha256": excerpt_digest,
            "baseline_provenance": {
                "presence": "committed_snapshot", "workspace_state_id": "workspace-revision-1",
            },
        }
        saved = await client.post(evidence_route, json=payload)
        assert saved.status_code == 201, saved.text
        evidence_id = saved.json()["evidence"]["id"]
        detail_route = f"{evidence_route}/{evidence_id}"
        before = await client.get(detail_route)
        assert before.status_code == 200, before.text
        assert before.json()["excerpt"] == excerpt
        assert before.json()["excerpt_sha256"] == excerpt_digest

        await save_policy("metadata_only")
        for route, body in (
            (evidence_route, payload),
            (evidence_route, {**payload, "idempotency_key": "new-excerpt"}),
            (f"{detail_route}/supersede", {**payload, "idempotency_key": "replace-excerpt",
                                          "supersession_reason": "Update the evidence."}),
        ):
            refused = await client.post(route, json=body)
            assert refused.status_code == 409, refused.text
            detail = refused.json()["detail"]
            assert detail["code"] == "code_evidence_submission_failed"
            assert detail["details"] == {
                "reason": "excerpt_forbidden_by_receipt_content", "receipt_content": "metadata_only",
            }
        async with db_factory() as db:
            rows = (await db.scalars(select(CodeEvidenceRow).where(CodeEvidenceRow.board_id == board_id))).all()
            assert [(row.id, row.excerpt, row.lifecycle_status) for row in rows] == [
                (evidence_id, excerpt, "active"),
            ]

        async def save_metadata(receipt, key):
            metadata_body = {
                **_contextual_evidence_payload(), "investigation_receipt_id": receipt["id"],
                "idempotency_key": key,
                "baseline_provenance": {
                    "presence": "committed_snapshot",
                    "workspace_state_id": receipt["workspace_state"]["workspace_state_id"],
                },
            }
            accepted = await client.post(evidence_route, json=metadata_body)
            assert accepted.status_code == 201, accepted.text
            evidence_id = accepted.json()["evidence"]["id"]
            readback = await client.get(f"{evidence_route}/{evidence_id}")
            assert readback.status_code == 200, readback.text
            assert readback.json().get("excerpt") is None
            assert readback.json()["excerpt_omitted_reason"] == "not_submitted"
            return evidence_id

        reused_receipt_evidence = await save_metadata(receipt, "new-excerpt")
        metadata_receipt = await capture("metadata_only", revision="revision-2", source_ref=receipt["source_ref"])
        assert metadata_receipt["source_ref"] == receipt["source_ref"]
        assert metadata_receipt["generation"] == receipt["generation"] + 1
        assert set(metadata_receipt["capabilities"]) == set(receipt["capabilities"]) - {"safe_excerpt"}
        new_receipt_evidence = await save_metadata(metadata_receipt, "new-revision-metadata")
        historical = await client.get(detail_route)
        assert historical.status_code == 200, historical.text
        assert historical.json() == before.json()
        async with db_factory() as db:
            rows = (await db.scalars(select(CodeEvidenceRow).where(CodeEvidenceRow.board_id == board_id))).all()
            assert {row.id: (row.excerpt, row.excerpt_sha256) for row in rows} == {
                evidence_id: (excerpt, excerpt_digest),
                reused_receipt_evidence: (None, None),
                new_receipt_evidence: (None, None),
            }


@pytest.mark.parametrize(
    ("path", "use_case_name", "payload", "expected_command"),
    (
        pytest.param(
            "/boards/board-1/code-investigations/request-1/receipts",
            "SubmitCodeInvestigationReceiptUseCase",
            {
                "contract_version": 2,
                "challenge_token": "challenge",
                "outcome": "evidence_applicable",
                "capabilities": [],
                "tooling": {
                    "tool_id": "external-agent",
                    "tool_version": "2",
                    "method_id": "source-preflight/v2",
                },
                "observed_at": "2026-08-22T00:00:00Z",
                "idempotency_key": "contextual-receipt-1",
            },
            "CodeInvestigationReceiptSubmission",
            id="contextual-investigation-receipt",
        ),
        pytest.param(
            "/boards/board-1/code-evidence",
            "SubmitCodeEvidenceUseCase",
            _contextual_evidence_payload(),
            "CodeEvidenceSubmission",
            id="contextual-evidence",
        ),
        pytest.param(
            "/boards/board-1/code-evidence/evidence-1/supersede",
            "SupersedeCodeEvidenceUseCase",
            {
                **_contextual_evidence_payload(),
                "idempotency_key": "contextual-supersession-1",
                "supersession_reason": "The baseline meaning was refined.",
            },
            "CodeEvidenceSupersessionSubmission",
            id="contextual-evidence-supersession",
        ),
    ),
)
@pytest.mark.asyncio
async def test_rest_selects_explicit_v2_command_without_adapter_semantics(
    monkeypatch,
    path: str,
    use_case_name: str,
    payload: dict[str, object],
    expected_command: str,
) -> None:
    calls: list[object] = []

    class UseCaseSpy:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def execute(self, command, **_kwargs):
            calls.append(command)
            return {"command_type": type(command).__name__}

    monkeypatch.setattr(api, use_case_name, UseCaseSpy)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=_write_rest_app(actor_kind="agent", uow=object())
        ),
        base_url="http://test",
    ) as client:
        response = await client.post(path, json=payload)

    assert response.status_code in {200, 201}, response.text
    assert response.json()["command_type"] == expected_command
    assert len(calls) == 1
    assert type(calls[0]).__name__ == expected_command
    assert getattr(calls[0], "contract_version") == 2


def test_rest_v2_openapi_contracts_are_closed_and_version_visible() -> None:
    app = FastAPI()
    app.include_router(api.router)
    schemas = app.openapi()["components"]["schemas"]
    for name in (
        "CodeInvestigationReceiptBody",
        "CodeEvidenceBody",
        "CodeEvidenceSupersessionBody",
    ):
        assert schemas[name]["additionalProperties"] is False
        assert "contract_version" in schemas[name]["properties"]
        assert "contract_version" in schemas[name]["required"]


def test_code_traceability_community_modules_have_no_source_acquisition() -> None:
    root = Path(__file__).resolve().parents[1]
    relative_paths = (
        "src/pulse_lite/adapters/sqlalchemy_code_traceability.py",
        "src/pulse_lite/adapters/sqlalchemy_code_traceability_event_effects.py",
        "src/pulse_lite/adapters/relational_application.py",
        "src/pulse_lite/api/code_traceability.py",
        "src/pulse_lite/commands/code_traceability_diagnostics.py",
    )
    forbidden_import_roots = {
        "dulwich",
        "git",
        "gitpython",
        "httpx",
        "pathlib",
        "pygit2",
        "subprocess",
    }
    forbidden_calls = {
        "clone",
        "glob",
        "open",
        "popen",
        "read_text",
        "read_bytes",
        "rglob",
        "system",
        "walk",
    }
    forbidden_identifiers = {
        "ContentIngestionResolver",
        "GitRepository",
        "RepositoryReader",
        "SourceProvider",
        "WorkspaceReader",
    }

    for relative_path in relative_paths:
        source = (root / relative_path).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=relative_path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(
                    alias.name.split(".", 1)[0].lower() not in forbidden_import_roots
                    for alias in node.names
                ), relative_path
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert (
                    node.module.split(".", 1)[0].lower() not in forbidden_import_roots
                ), relative_path
            elif isinstance(node, ast.Call):
                called = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else node.func.attr if isinstance(node.func, ast.Attribute) else ""
                )
                assert called.lower() not in forbidden_calls, (
                    relative_path,
                    called,
                )
            elif isinstance(node, ast.Name):
                assert node.id not in forbidden_identifiers, (
                    relative_path,
                    node.id,
                )

    cli_path = root / "src/pulse_lite/cli.py"
    cli_tree = ast.parse(cli_path.read_text(encoding="utf-8"), filename=str(cli_path))
    traceability_functions = [
        node
        for node in cli_tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name
        in {
            "_emit_code_traceability_diagnostics",
            "cmd_code_traceability",
        }
    ]
    assert {node.name for node in traceability_functions} == {
        "_emit_code_traceability_diagnostics",
        "cmd_code_traceability",
    }
    for function in traceability_functions:
        for node in ast.walk(function):
            if isinstance(node, ast.Import):
                assert all(
                    alias.name.split(".", 1)[0].lower() not in forbidden_import_roots
                    for alias in node.names
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert (
                    node.module.split(".", 1)[0].lower() not in forbidden_import_roots
                )
            elif isinstance(node, ast.Name):
                assert node.id not in forbidden_identifiers
