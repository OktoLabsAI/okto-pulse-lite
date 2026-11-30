"""Install the pinned historical semantic policy fixtures into disposable databases."""
import asyncio
from datetime import datetime, timedelta, timezone
import importlib
import json
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
edition = sys.argv[1]
assert edition in {"baseline", "lite"}
stage = root / edition
home = (stage / "home").resolve(strict=True)
assert home.is_relative_to(stage.resolve())
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)
workspace = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
tag = workspace.parent / "validation/repos/okto-pulse"
baseline = edition == "baseline"
assert os.environ.get("PYTHONPATH") is None or os.pathsep not in os.environ["PYTHONPATH"]
os.environ.update(DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home), KG_EMBEDDING_MODE="stub",
                  HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.path.append("C:/Users/jpamb/AppData/Roaming/Python/Python313/site-packages")
sys.path.append(str((tag if baseline else workspace) / "tests"))
from test_skb31_semantic_pinpoint_v2_persistence import _request, _seed_semantic_authority

host, core = ("okto_pulse.community", "okto_pulse.core") if baseline else ("pulse_lite", "core")
modules = {}

def installed(prefix, name):
    complete = prefix + "." + name
    if complete not in modules:
        module = importlib.import_module(complete)
        assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve() / "Lib/site-packages")
        modules[complete] = module
    return modules[complete]

async def fixture():
    database = installed(host, "adapters.sqlalchemy_database")
    if baseline:
        settings = installed(host, "config").CommunitySettings(_env_file=None)
    else:
        settings = installed(host, "config").CommunitySettings(_env_file=None)
    installed(core, "infra.config").configure_settings(settings)
    installed(core, "ports.relational_application").register_relational_application_adapter(
        installed(host, "adapters.relational_application").CommunityRelationalApplicationAdapter()
    )
    repo = installed(host, "adapters.sqlalchemy_models")
    actor_class = installed(core, "application.use_cases.base").ActorContext
    policy = installed(core, "application.use_cases.policy_governance")
    commands = installed(core, "application.use_cases.semantic_guideline_governance")
    uow_class = installed(host, "adapters.sqlalchemy_unit_of_work").CommunityUnitOfWork
    assessment_class = installed(host, "adapters.sqlalchemy_semantic_guideline_v2").CommunitySqlAlchemySemanticGuidelineAssessmentV2
    findings = installed(core, "domain.guideline_semantic_findings_v2")
    engine = database.build_community_engine("sqlite+aiosqlite:///" + db.as_posix())
    database.install_community_sqlite_pragmas(engine)
    factory = database.build_community_session_factory(engine)
    try:
        states = {}
        for label in ("skip", "history", "review", "request"):
            async with factory() as session, session.begin():
                authority = await _seed_semantic_authority(session, metric_count=1 if label in {"skip", "history"} else 2)
                board, subject, revision, binding = authority
                record = await session.get(repo.Board, board)
                record.owner_id = "local-user" if label in {"skip", "history", "request"} else "fixture-requester"
                record.name = "Policy audit " + label
                states[label] = {"board_id": board, "subject_id": subject, "guideline_id": revision.guideline_id,
                                 "guideline_revision_id": revision.revision_id, "binding_id": binding.binding_id}
                if label == "skip":
                    continue
                if label == "history":
                    domain = installed(core, "domain.guideline_semantic_exceptions")
                    policy_type = installed(core, "domain.guideline_policy").PolicyEntityType
                    canonical = installed(core, "domain.quality_canonicalization").canonical_sha256
                    adapter = installed(host, "adapters.sqlalchemy_semantic_guideline_assessment").CommunitySqlAlchemySemanticGuidelineAssessment(session)
                    stamp = datetime.now(timezone.utc)
                    snapshot = await adapter.record_semantic_subject_mutation(
                        board_id=board, entity_type=policy_type.IDEATION, subject_id=subject, actor_id="local-user",
                        idempotency_key="history-snapshot", request_digest=canonical({"history": subject}), changed_at=stamp,
                    )
                    scope = domain.SemanticPolicySkipScope.from_authority(
                        subject_snapshot=snapshot, binding=binding, revision=revision,
                    )

                    def historical(name, moment):
                        return domain.create_semantic_policy_skip(
                            skip_id=canonical({"board": board, "skip": name}),
                            event_id=canonical({"board": board, "event": name}), scope=scope, reason="Historical scoped exception.",
                            actor_id="local-user", actor_kind=domain.SemanticExceptionActorKind.HUMAN,
                            occurred_at=moment, idempotency_key=name,
                        )

                    first = historical("historic-revoked", stamp - timedelta(hours=1))
                    await adapter.save_semantic_policy_skip_mutation(mutation=first)
                    revoked = domain.revoke_semantic_policy_skip(
                        first.skip, event_id=canonical({"board": board, "event": "legacy-revoke"}), expected_skip_revision=1,
                        actor_id="local-user", actor_kind=domain.SemanticExceptionActorKind.HUMAN,
                        occurred_at=stamp - timedelta(minutes=30), reason="Historical revocation.", idempotency_key="historic-revoke",
                    )
                    await adapter.save_semantic_policy_skip_mutation(mutation=revoked)
                    active = historical("historic-active", stamp)
                    await adapter.save_semantic_policy_skip_mutation(mutation=active)
                    states[label].update(skip_id=first.skip.skip_id, replacement_skip_id=active.skip.skip_id, misc_ids={
                        first.event.event_id: "historical.create", revoked.event.event_id: "historical.revoke",
                        active.event.event_id: "historical.active",
                    })
                    continue
                sealed = await assessment_class(session).save_semantic_assessment_v2(_request(*authority))
            finding, = findings.project_semantic_metric_findings_v2(sealed.receipt)
            if label == "request":
                states[label].update(finding_id=finding.finding_id, metric_result_id=finding.metric_result_id, receipt_id=finding.receipt_id)
                continue
            actor = actor_class("fixture-requester", "rest", board_id=board, actor_kind="human",
                                permissions=(policy.WAIVER_REQUEST, "guidelines.read"))
            request = commands.RequestSemanticMetricWaiverCommand(
                board_id=board, metric_result_id=finding.metric_result_id, finding_id=finding.finding_id,
                receipt_id=finding.receipt_id, justification="Bounded fixture exception to the native assessment.",
                evidence_refs=finding.evidence_refs, expires_at=sealed.receipt.recorded_at + timedelta(days=1),
                idempotency_key="fixture-request",
            )
            async with uow_class(factory(), actor=actor) as uow:
                result = await commands.RequestSemanticMetricWaiverUseCase().execute(request, actor=actor, uow=uow)
            states[label].update(
                waiver_id=result.mutation.waiver.waiver_id,
                evidence_refs=[{
                    "source_type": ref.source_type, "source_id": ref.source_id,
                    "source_version": ref.source_version, "content_hash": ref.content_hash,
                } for ref in finding.evidence_refs],
                misc_ids={
                    finding.finding_id: label + ".finding", finding.metric_result_id: label + ".metric",
                    finding.receipt_id: label + ".receipt", result.mutation.event.event_id: label + ".requested",
                },
            )
            async with factory() as session, session.begin():
                record = await session.get(repo.Board, board)
                record.owner_id = "local-user"
        return states
    finally:
        await engine.dispose()

states = asyncio.run(fixture())
(stage / "fixture.json").write_text(json.dumps(states, indent=2) + "\n", encoding="utf8")
print(f"{edition} installed native guidelines, immutable assessment receipts and pending waivers ready")
