"""Seed synthetic stage state and seal snapshots through the installed native service."""
from contextlib import asynccontextmanager
from importlib import import_module
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
workspace = Path("D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5")
ref_id = "00000000-0000-4000-a000-000000000171"

def namespaces(edition):
    assert edition in {"baseline", "lite"}
    return ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")

@asynccontextmanager
async def fixture_session(edition):
    home = (root / edition / "home").resolve(strict=True)
    assert home.is_relative_to(root.resolve())
    db, = home.rglob("pulse.db")
    assert db.resolve().is_relative_to(home)
    host, core = namespaces(edition)
    for key in ("DATABASE_URL", "KG_BASE_DIR", "API_KEY", "UPLOAD_DIR", "METRICS_DIR"):
        os.environ.pop(key, None)
    os.environ.update(DATA_DIR=str(home), OKTO_PULSE_DATA_HOME=str(home), KG_EMBEDDING_MODE="stub")
    packages = Path(sys.prefix).resolve() / "Lib/site-packages"
    for prefix in (host, core):
        assert Path(import_module(prefix).__file__).resolve().is_relative_to(packages)
    install = import_module(host + ".adapters.relational_application")
    import_module(core + ".ports.relational_application").register_relational_application_adapter(
        install.CommunityRelationalApplicationAdapter()
    )
    persistence = import_module(host + ".adapters.sqlalchemy_application_persistence")
    import_module(core + ".ports.application_persistence").register_application_persistence_port(
        persistence.CommunitySqlAlchemyApplicationPersistence())
    cfg = import_module(host + ".config").CommunitySettings(_env_file=None)
    import_module(core + ".infra.config").configure_settings(cfg)
    database = import_module(host + ".adapters.sqlalchemy_database")
    engine = database.build_community_engine("sqlite+aiosqlite:///" + db.as_posix())
    database.install_community_sqlite_pragmas(engine)
    factory = database.build_community_session_factory(engine)
    try:
        async with factory() as session, session.begin():
            yield session, import_module(host + ".adapters.sqlalchemy_models"), core
    finally:
        await engine.dispose()

async def refinement(edition, action, board):
    async with fixture_session(edition) as (session, models, core):
        realm = import_module(core + ".domain.realm").RealmScope.local()
        session.info["realm_scope"] = realm
        types = import_module(core + ".domain.enums")
        service = import_module(core + ".services.main").RefinementService
        if action == "first":
            idea_id = "00000000-0000-4000-a000-000000000172"
            session.add(models.Ideation(id=idea_id, board_id=board, title="Source note",
                                       status="done", created_by="local-user"))
            await session.flush()
            ref = models.Refinement(id=ref_id, ideation_id=idea_id, board_id=board, title="Source refinement",
                                    analysis="The note records the original boundary.", in_scope=["Read note"],
                                    status=types.RefinementStatus.DONE, version=1, created_by="local-user",
                                    delivery_context="brownfield")
            session.add(ref)
        else:
            ref = await session.get(models.Refinement, ref_id)
            assert ref.board_id == board and ref.version in (1, 2)
            if action == "advance":
                ref.version = 2
                ref.delivery_context = "hybrid"
                ref.status = types.RefinementStatus.DRAFT
                ref.analysis = "Retain the boundary and add a second format."
                return None
            assert action == "seal" and ref.version == 2
            ref.status = types.RefinementStatus.DONE
        await session.flush()
        await session.refresh(ref, ["qa_items"])
        snap = await service(session)._create_snapshot(ref, "local-user")
        await session.flush()
        return {"snapshot_id": snap.id, "version": snap.version, "manifest": snap.source_context_manifest,
                "sha256": snap.source_context_sha256, "evidence": snap.code_evidence_manifest}

async def activate_card(edition, board, card):
    async with fixture_session(edition) as (session, models, core):
        current = await session.get(models.Card, card)
        assert current.board_id == board and current.status == "not_started"
        current.status = import_module(core + ".domain.enums").CardStatus.IN_PROGRESS

