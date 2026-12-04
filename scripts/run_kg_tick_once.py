"""Run the native daily Knowledge Graph tick on an initialized Lite home.

Usage: uv run --locked python scripts/run_kg_tick_once.py
Select the data home through the same settings as pulse-lite serve.
"""

from __future__ import annotations

import asyncio
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4


def _require_initialized_store(database: Path) -> None:
    from pulse_lite.adapters.current_relational_schema import (
        StorageFormatError,
        _read_without_side_effects,
        current_schema_contract,
        inspect_current_schema,
    )

    with _read_without_side_effects(database) as connection, closing(connection.cursor()) as cursor:
        if inspect_current_schema(cursor, current_schema_contract()):
            raise StorageFormatError("database_uninitialized")


async def _run_tick(settings) -> dict:
    from core import configure_settings
    from core.application.kg_tick import require_kg_tick_admission
    from core.events.handlers.kg_decay_tick import _run_daily_tick
    from pulse_lite.adapters.composition import configure_community_kg_registry
    from pulse_lite.adapters.coordination import register_community_coordination_providers
    from pulse_lite.adapters.kg_shutdown import close_all_graphs_on_shutdown
    from pulse_lite.adapters.sqlalchemy_database import close_db, get_session_factory
    from pulse_lite.cli import _configure_community_relational_runtime

    configure_settings(settings)
    _configure_community_relational_runtime(settings)
    try:
        session_factory = get_session_factory()
        register_community_coordination_providers()
        configure_community_kg_registry(session_factory, settings=settings)
        try:
            tick_id = str(uuid4())
            print(f"Triggering tick {tick_id} ...")
            async with session_factory.begin() as session:
                await require_kg_tick_admission(session, trigger="manual_tick")
                return await _run_daily_tick(tick_id=tick_id, session=session)
        finally:
            await asyncio.to_thread(close_all_graphs_on_shutdown)
    finally:
        await close_db()


def main() -> int:
    from sqlalchemy.engine import make_url

    from core.application.kg_tick import KGTickAdmissionDeferred
    from pulse_lite.adapters.current_relational_schema import StorageFormatError
    from pulse_lite.config import CommunitySettings
    from pulse_lite.data_home import IncompatibleDataHomeError, assert_serve_data_home_ready
    from pulse_lite.serve_lock import (
        LOCK_FILENAME,
        ServeAlreadyRunningError,
        acquire_serve_lock,
        assert_no_live_server,
    )

    settings = CommunitySettings()
    try:
        if (Path(settings.data_dir) / LOCK_FILENAME).exists():
            assert_no_live_server(settings.data_dir, operation="run_kg_tick_once")
        assert_serve_data_home_ready(settings)
        database = Path(make_url(settings.database_url).database).resolve()
        if not database.is_file():
            print(f"ERROR: initialized Pulse Lite database not found at {database}", file=sys.stderr)
            return 1
        with acquire_serve_lock(settings):
            assert_serve_data_home_ready(settings)
            _require_initialized_store(database)
            summary = asyncio.run(_run_tick(settings))
    except ServeAlreadyRunningError as exc:
        print(f"ERROR [serve-lock]: {exc}", file=sys.stderr)
        return 2
    except (IncompatibleDataHomeError, StorageFormatError, sqlite3.DatabaseError, KGTickAdmissionDeferred) as exc:
        print(f"Cannot run Knowledge Graph tick: {exc}", file=sys.stderr)
        return 1

    print("Tick completed:")
    for name, value in summary.items():
        print(f"  {name} = {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
