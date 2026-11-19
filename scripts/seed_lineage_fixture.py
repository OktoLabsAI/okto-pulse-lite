"""Seed or inspect a disposable runtime for installed-lineage.spec.ts."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from importlib import import_module
import json
from pathlib import Path
import sqlite3


async def seed(community: str, core: str, database_url: str) -> str:
    from sqlalchemy import select

    database = import_module(f"{community}.adapters.sqlalchemy_database")
    models = import_module(f"{community}.adapters.sqlalchemy_models")
    enums = import_module(f"{core}.domain.enums")
    adoption = import_module(f"{core}.domain.architecture_adoption")
    execution = import_module(f"{core}.domain.execution_contract")
    runtime = database.configure_community_database(database_url)
    now = datetime.now(timezone.utc)
    try:
        async with runtime.session_factory.begin() as session:
            board, = await session.scalars(select(models.Board).where(models.Board.realm_id == "local"))
            if await session.scalar(select(models.Spec.id).limit(1)) is not None:
                raise ValueError("Initialize an empty disposable workspace for the fixture")
            board_id, owner = board.id, board.owner_id
            session.add_all(
                models.Ideation(id=f"lineage-{idea}-idea", board_id=board_id,
                                 title=f"Lineage {idea.title()} Idea", created_by=owner)
                for idea in ("diamond", "cycle")
            )
            await session.flush()
            for suffix in ("a", "b", "c", "d", "cycle"):
                spec_id = f"lineage-spec-{suffix}"
                idea = "cycle" if suffix == "cycle" else "diamond"
                scope = adoption.ArchitectureAdoptionScope(
                    board_id=board_id, spec_id=spec_id, adopted_in_edition=2,
                    actor_id=owner, inherited_resource_ids=(),
                )
                session.add(models.Spec(
                    id=spec_id, board_id=board_id, ideation_id=f"lineage-{idea}-idea",
                    title=f"Lineage Spec {suffix.title()}", status=enums.SpecStatus.VALIDATED,
                    edition=2, version=3, created_by=owner,
                    architecture_adoption=scope.model_dump(mode="json"),
                    execution_contract=execution.new_execution_contract(
                        board_id=board_id, spec_id=spec_id, edition=2, actor_id=owner, origin="new_spec",
                    ),
                ))
            await session.flush()
            for prerequisite, dependent in (("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"), ("a", "d")):
                edge_id = f"lineage-{prerequisite}-{dependent}"
                session.add(models.SpecDependency(
                    id=edge_id, board_id=board_id, dependent_spec_id=f"lineage-spec-{dependent}",
                    prerequisite_spec_id=f"lineage-spec-{prerequisite}",
                    prerequisite_spec_ref=f"lineage-spec-{prerequisite}",
                    active=True, resolved_on_create=False, retrospective=False,
                    introduced_at_spec_version=2, source_version_on_create=2,
                    source_status_on_create=enums.SpecStatus.VALIDATED.value,
                    target_status_on_create=enums.SpecStatus.VALIDATED.value,
                    target_version_on_create=3, target_title_on_create=f"Lineage Spec {prerequisite.upper()}",
                    target_edition_on_create=2, target_ideation_id_on_create="lineage-diamond-idea",
                    add_idempotency_key=f"seed-{edge_id}", add_request_digest="a" * 64,
                    created_at=now, created_by_id=owner, created_by_type="user", created_by_name="Owner",
                ))
            for name, suffix, card_type, status in (
                ("Task", "a", enums.CardType.NORMAL, enums.CardStatus.STARTED),
                ("Test", "d", enums.CardType.TEST, enums.CardStatus.NOT_STARTED),
                ("External", None, enums.CardType.NORMAL, enums.CardStatus.DONE),
                ("Cycle Left", "cycle", enums.CardType.NORMAL, enums.CardStatus.NOT_STARTED),
                ("Cycle Right", "cycle", enums.CardType.NORMAL, enums.CardStatus.NOT_STARTED),
            ):
                session.add(models.Card(
                    id=f"lineage-{name.lower().replace(' ', '-')}", board_id=board_id,
                    title=f"Lineage {name}", status=status, card_type=card_type,
                    spec_id=f"lineage-spec-{suffix}" if suffix else None, created_by=owner,
                ))
            await session.flush()
            session.add(models.Card(
                id="lineage-bug", board_id=board_id, title="Lineage Bug", spec_id="lineage-spec-a",
                card_type=enums.CardType.BUG, status=enums.CardStatus.NOT_STARTED,
                origin_task_id="lineage-task", created_by=owner,
            ))
            # The disconnected cycle represents legacy invalid data. The regular graph
            # and the write-path cycle guard are tested independently.
            for name, prerequisite, dependent in (
                ("external-task", "external", "task"),
                ("task-test", "task", "test"),
                ("cycle-forward", "cycle-left", "cycle-right"),
                ("cycle-back", "cycle-right", "cycle-left"),
            ):
                session.add(models.CardDependency(
                    id=f"lineage-{name}", card_id=f"lineage-{dependent}", depends_on_id=f"lineage-{prerequisite}",
                ))
        return board_id
    finally:
        await runtime.engine.dispose()


def snapshot(path: Path) -> dict[str, list]:
    with sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True) as connection:
        return {
            table: connection.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            for table in ("ideations", "specs", "cards", "spec_dependencies", "card_dependencies")
        }


def main() -> None:
    from sqlalchemy.engine import make_url

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path, help="Dedicated initialized disposable workspace")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--snapshot", action="store_true", help="Read the disposable source tables without writing")
    args = parser.parse_args()
    community = "okto_pulse.community" if args.baseline else "pulse_lite"
    core = "okto_pulse.core" if args.baseline else "core"
    settings = import_module(f"{community}.config").CommunitySettings(_env_file=None)
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise ValueError("Use SQLite in a disposable workspace")
    path = Path(url.database).resolve(strict=True)
    if args.home.resolve(strict=True) not in path.parents:
        raise ValueError("Database must be inside the explicitly provided disposable home")
    result = snapshot(path) if args.snapshot else {"board_id": asyncio.run(seed(community, core, settings.database_url))}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
