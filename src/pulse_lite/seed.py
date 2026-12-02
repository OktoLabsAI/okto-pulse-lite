"""Seed only the empty My Board and its Local Agent, once per installation."""

import secrets
from types import SimpleNamespace
from typing import Callable
from uuid import uuid4

from sqlalchemy import JSON as sa_JSON
from sqlalchemy import bindparam, text as sa_text
from sqlalchemy.ext.asyncio import AsyncSession

from core.domain.realm import LOCAL_REALM_ID
from core.services.application_agents import credential_marker, hash_api_key

PrimaryCommitSink = Callable[[SimpleNamespace, SimpleNamespace, str], None]
_PENDING_GRAPH_KEY = "lite.seed.pending_board_graph"
_INITIALIZED_KEY = "lite.seed.initialized"


async def seed_community_defaults(
    db: AsyncSession,
    *,
    on_primary_committed: PrimaryCommitSink | None = None,
) -> tuple | None:
    """Create only the empty default board and agent on first boot.

    Returns (board, agent, api_key) on first boot, None if already seeded.

    ``on_primary_committed`` is a synchronous reveal-once sink.  When supplied,
    it runs in the same cancellation-drained boundary as the primary relational
    commit, before returning to the caller.  This lets CLI callers publish or reveal
    the plaintext exactly once without retaining it in durable storage.
    """
    result = await db.execute(
        sa_text(
            "SELECT EXISTS(SELECT 1 FROM app_settings WHERE key = :key), "
            "EXISTS(SELECT 1 FROM boards) OR EXISTS(SELECT 1 FROM agents)"
        ),
        {"key": _INITIALIZED_KEY},
    )
    initialized, has_existing_data = result.one()
    if initialized:
        return None

    # Persist completion of relational setup even if the user later deletes
    # every board. Recognize older installations with an existing board or agent.
    claim = await db.execute(
        sa_text(
            "INSERT INTO app_settings (key, value) VALUES (:key, '1') "
            "ON CONFLICT (key) DO NOTHING RETURNING key"
        ),
        {"key": _INITIALIZED_KEY},
    )
    if claim.scalar_one_or_none() is None:
        return None
    if has_existing_data:
        await db.commit()
        return None

    # Create default board
    board_id = str(uuid4())
    board_name = "My Board"
    await db.execute(
        sa_text(
            "INSERT INTO boards (id, name, description, owner_id, realm_id, settings) "
            "VALUES (:id, :name, :description, :owner_id, :realm_id, :settings)"
        ).bindparams(bindparam("settings", type_=sa_JSON)),
        {
            "id": board_id,
            "name": board_name,
            "description": "Default board for the community edition",
            "owner_id": "local-user",
            "realm_id": LOCAL_REALM_ID,
            # Keep the native bootstrap policy explicit. Authored Boards use
            # their own template/default policy; no stored Board is converted.
            "settings": {"reviewer_separation_mode": "off", "skip_task_requirement_link_gate_global": True},
        },
    )

    # Create default agent with API key
    api_key = f"dash_{secrets.token_hex(24)}"
    api_key_hash = hash_api_key(api_key)
    agent_id = str(uuid4())
    agent_name = "Local Agent"
    await db.execute(
        sa_text(
            "INSERT INTO agents "
            "(id, name, description, objective, api_key, api_key_hash, "
            " is_active, created_by) "
            "VALUES "
            "(:id, :name, :description, :objective, :api_key, :api_key_hash, "
            " :is_active, :created_by)"
        ),
        {
            "id": agent_id,
            "name": agent_name,
            "description": "Default agent for local MCP integration",
            "objective": "Assist the local user with board operations",
            "api_key": credential_marker(api_key_hash),
            "api_key_hash": api_key_hash,
            "is_active": True,
            "created_by": "local-user",
        },
    )

    # Grant agent access to the board
    await db.execute(
        sa_text(
            "INSERT INTO agent_boards (id, agent_id, board_id, granted_by) "
            "VALUES (:id, :agent_id, :board_id, :granted_by)"
        ),
        {
            "id": str(uuid4()),
            "agent_id": agent_id,
            "board_id": board_id,
            "granted_by": "local-user",
        },
    )
    # Commit the startup intent alongside the Board. A lost process or an
    # interrupted native bootstrap can then retry without seeding another key.
    await db.execute(
        sa_text(
            "INSERT INTO app_settings (key, value) VALUES (:key, :board_id) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value"
        ),
        {"key": _PENDING_GRAPH_KEY, "board_id": board_id},
    )

    board = SimpleNamespace(id=board_id, name=board_name)
    agent = SimpleNamespace(id=agent_id, name=agent_name)

    async def _commit_primary_and_deliver() -> None:
        await db.commit()
        if on_primary_committed is not None:
            # Intentionally synchronous: after db.commit() returns there is no
            # cancellation point before the reveal-once value reaches its sink.
            on_primary_committed(board, agent, api_key)

    from core.kg.primitives import run_cancellation_atomic

    await run_cancellation_atomic(
        _commit_primary_and_deliver(),
        task_name="community.seed.primary_commit_and_credential_delivery",
    )

    return (
        board,
        agent,
        api_key,
    )


async def pending_seed_board_graph(db: AsyncSession) -> str | None:
    result = await db.execute(
        sa_text(
            "SELECT boards.id FROM app_settings JOIN boards ON boards.id = app_settings.value "
            "WHERE app_settings.key = :key AND boards.realm_id = :realm"
        ),
        {"key": _PENDING_GRAPH_KEY, "realm": LOCAL_REALM_ID},
    )
    return result.scalar_one_or_none()


async def complete_seed_board_graph(db: AsyncSession, board_id: str) -> None:
    await db.execute(
        sa_text("DELETE FROM app_settings WHERE key = :key AND value = :board_id"),
        {"key": _PENDING_GRAPH_KEY, "board_id": board_id},
    )
    await db.commit()
