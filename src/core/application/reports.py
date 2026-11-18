"""Record implementation and validation against the same SQLite snapshot."""
from uuid import uuid4

from core.domain import progress
from .workspace import now


def record(actions, args):
    card = actions.entity(args["card_id"], kind="card", project=args["project_id"])
    actions.revision(card, args["expected_revision"])
    spec = actions.entity(card["spec_id"], kind="spec")
    snapshot = actions.snapshot(spec)
    implementation = args.get("implementation", [])
    validation = args.get("validation", [])
    updated = actions.domain_call(progress.apply_report, snapshot, card_id=card["id"],
                                  expected_revision=card["revision"], implementation=implementation,
                                  validation=validation, summary=args.get("summary", ""))
    report_id = "progress-" + uuid4().hex[:16]
    ref = f"pulse-lite://projects/{card['project_id']}/progress/{report_id}"
    timestamp = now()
    report = {
        "entity_type": "progress_report", "id": report_id, "project_id": card["project_id"], "ref": ref,
        "revision": 1, "state": "recorded", "archived": False, "created_at": timestamp, "updated_at": timestamp,
        "created_by": actions.actor, "card_id": card["id"], "card_revision_before": card["revision"],
        "card_revision_after": card["revision"] + 1, "implementation": implementation, "validation": validation,
        "summary": args.get("summary"), "files_changed": args.get("files_changed", []), "source": actions.source,
    }
    actions.store.save(report)
    for key in ("cards", "criteria", "scenarios"):
        for old, new in zip(snapshot[key], updated[key]):
            item = actions.store.get(old["id"])
            if key == "cards" and new["revision"] != old["revision"]:
                actions.touch(item)
            elif key == "criteria" and any(entry["criterion_id"] == old["id"] for entry in implementation):
                actions.write(item, {"implementation_status": new["implementation"], "last_report_ref": ref})
            elif key == "scenarios" and any(entry["scenario_id"] == old["id"] for entry in validation):
                actions.write(item, {"validation_status": new["result"], "last_reported_status": new["result"],
                                     "last_report_ref": ref})
            elif key == "scenarios" and old["stale"] != new["stale"]:
                actions.write(item, {"validation_status": "stale"})
    actions.touch(spec)
    guide = actions.next({"project_id": card["project_id"], "target_type": "card", "target_id": card["id"]})
    return {
        "report": {"id": report_id, "ref": ref, "card_id": card["id"], "recorded_at": timestamp,
                   "source": actions.source, "implementation_updates": len(implementation),
                   "validation_updates": len(validation), "summary_excerpt": (report["summary"] or "")[:240] or None,
                   "summary_has_more": len(report["summary"] or "") > 240},
        "revision": report["card_revision_after"], "replayed": False, "guide": guide,
    }
