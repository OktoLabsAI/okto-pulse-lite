"""MCP projection of native change-history pages."""

from __future__ import annotations

from typing import Any


def project_history_page(
    kind: str, identity: str, entries: list[Any], *,
    limit: int, offset: int, total: int, has_more: bool, next_offset: int | None, truncated: bool,
) -> dict:
    return {
        f"{kind}_id": identity,
        "count": len(entries),
        "total": total,
        "offset": offset,
        "limit": limit,
        "has_more": has_more,
        "next_offset": next_offset,
        "truncated": truncated,
        "history": [
            {
                "id": entry.id,
                "action": entry.action,
                "actor_type": entry.actor_type,
                "actor_id": entry.actor_id,
                "actor_name": entry.actor_name,
                "changes": entry.changes,
                "summary": entry.summary,
                "version": entry.version,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in entries
        ],
    }
