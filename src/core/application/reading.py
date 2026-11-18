"""Bound and version the read views used by browsers and local agents."""
from hashlib import sha256

from core.contracts import json_bytes

READ_LIMIT = 16_384


def progress_summary(report):
    note = report.get("summary") or ""
    return {"id": report["id"], "ref": report["ref"], "card_id": report["card_id"],
            "recorded_at": report["created_at"], "source": report["source"],
            "implementation_updates": len(report["implementation"]), "validation_updates": len(report["validation"]),
            "summary_excerpt": note[:240] or None, "summary_has_more": len(note) > 240}


def partition(text, args, make_result, error, *, metadata=None):
    fingerprint = sha256(text.encode()).hexdigest()
    cursor_key = sha256(json_bytes([args["ref"], metadata, fingerprint])).hexdigest()
    start = 0
    if encoded := args.get("cursor"):
        prefix, separator, position = encoded.rpartition(":")
        if (not separator or prefix != "content:" + cursor_key or not position.isdecimal()
                or len(position) > 10 or int(position) > len(text)):
            raise error("cursor_expired", "The document changed. Read its first page again.")
        start = int(position)

    def data(end):
        more = end < len(text)
        return make_result({"text": text[start:end], "unit": "unicode_codepoint", "start": start, "end": end,
                            "total": len(text), "has_more": more,
                            "next_cursor": f"content:{cursor_key}:{end}" if more else None}, fingerprint)

    end = min(len(text), start + 12000)
    low, high = start, end
    while low < high:
        middle = (low + high + 1) // 2
        if len(json_bytes({"status": "ok", "data": data(middle)})) <= READ_LIMIT:
            low = middle
        else:
            high = middle - 1
    if low == start and start < len(text):
        raise error("payload_too_large", "The document metadata exceeds the reading budget.")
    return data(low)


def content(item, args, error):
    direct = {"view": "content", "entity": item}
    if not args.get("cursor") and len(json_bytes({"status": "ok", "data": direct})) <= READ_LIMIT:
        return direct
    if item["entity_type"] == "resource":
        resource = {key: value for key, value in item.items() if key != "content"}
        factory = lambda chunk, _: {"view": "resource_content", "resource": resource, "chunk": chunk}
        return partition(item["content"], args, factory, error, metadata=resource)
    document = json_bytes(item).decode()
    factory = lambda chunk, digest: {
        "view": "content_chunk", "ref": args["ref"], "document_kind": "entity", "format": "json",
        "revision": item["revision"], "document_hash": digest, "chunk": chunk,
    }
    return partition(document, args, factory, error)


def history(actions, item, args, summary_mode=True):
    revisions = list(reversed(actions.store.history(item["id"])))
    events = []
    for index, after in enumerate(revisions):
        before = revisions[index - 1] if index else {}
        action = "created"
        if before:
            if after["state"] == "retired":
                action = "retired"
            elif before["archived"] and not after["archived"]:
                action = "restored"
            elif before["state"] != after["state"] or before["archived"] != after["archived"]:
                action = "transitioned"
            else:
                action = "updated"
        events.append({
            "id": f"{item['id']}-{after['revision']}", "subject_ref": item["ref"],
            "at": after["updated_at"], "actor_id": after["created_by"], "action": action,
            "before_revision": before.get("revision"), "after_revision": after["revision"],
            "changed_fields": sorted(key for key, value in after.items()
                                     if key not in {"revision", "updated_at"} and value != before.get(key))[:10],
            "note": None,
        })
    if not summary_mode:
        return next((event for event in events if event["after_revision"] == args["event_revision"]), None)
    entries = []
    for event in reversed(events):
        entry = {key: value for key, value in event.items() if key != "note"}
        entries.append(entry | {"note_excerpt": None, "note_has_more": False,
                                "detail_ref": f"{item['ref']}/history/{event['after_revision']}"})
    page, rows = actions.page(entries, args, limit=10, budget=15_500)
    return {"view": "history", "subject_ref": item["ref"], "entries": rows, "page": page}
