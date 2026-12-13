"""Small disposable maintenance cursor next to the board binding, outside Grafx."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from core.kg.interfaces.graph_runtime_store import RelevanceSchedule
from core.kg.schema_contract import NODE_TYPES
from pulse_lite.adapters.filesystem_erasure import reject_filesystem_alias_ancestry
from pulse_lite.adapters.graph_backend_binding import CommunityGraphBackendBindingStore
from pulse_lite.adapters.graph_route_resolver import CommunityGraphRouteSnapshot


def _path(snapshot: CommunityGraphRouteSnapshot) -> Path:
    path = snapshot.binding_path.with_name("relevance-schedule.json")
    reject_filesystem_alias_ancestry(path)
    return path


def load_schedule(snapshot: CommunityGraphRouteSnapshot) -> RelevanceSchedule | None:
    path = _path(snapshot)
    try:
        with path.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) > 8192:
            return None
        data = json.loads(raw)
        if not isinstance(data, dict) or data["generation"] != snapshot.route_sha256:
            return None
        checked = datetime.fromisoformat(data["checked_at"])
        due = datetime.fromisoformat(data["next_due"])
        cursor = data["audit_after"]
        if (checked.tzinfo is None or due.tzinfo is None or due <= checked
                or data["audit_type"] not in NODE_TYPES
                or (cursor is not None and not isinstance(cursor, str))):
            return None
        pending = data["pending"]
        if not isinstance(pending, list) or any(
            not isinstance(item, list) or len(item) != 2 or item[0] not in NODE_TYPES
            or not isinstance(item[1], str) or not item[1] for item in pending
        ):
            return None
        return RelevanceSchedule(snapshot.route_sha256, checked, due, data["audit_type"], cursor,
                                 tuple((kind, identity) for kind, identity in pending))
    except (FileNotFoundError, ValueError, TypeError, KeyError, RecursionError):
        # Missing, invalid or superseded metadata means a complete stale pass.
        return None


def save_schedule(snapshot: CommunityGraphRouteSnapshot, schedule: RelevanceSchedule) -> None:
    if snapshot.route_sha256 != schedule.generation:
        raise RuntimeError("relevance_schedule_generation_changed")
    CommunityGraphBackendBindingStore._write_json_atomic(_path(snapshot), {
        "generation": schedule.generation,
        "checked_at": schedule.checked_at.isoformat(),
        "next_due": schedule.next_due.isoformat(),
        "audit_type": schedule.audit_type,
        "audit_after": schedule.audit_after,
        "pending": list(schedule.pending),
    })
