"""Workspace use cases shared by the Pulse interface and MCP."""
import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from jsonschema import ValidationError

from core.contracts import json_bytes, registry, validator
from core.domain import lifecycle, progress
from core.storage import transaction
from . import knowledge, reading

COLLECTIONS = {
    "project": "projects", "discovery": "discoveries", "spec": "specs", "requirement": "requirements",
    "criterion": "criteria", "scenario": "scenarios", "card": "cards", "resource": "resources",
    "relation": "relations", "message": "messages", "decision": "decisions", "knowledge_proposal": "proposals",
    "progress_report": "progress_reports",
}
DEFAULTS = {
    "project": {"repository_paths": [], "rules": []},
    "discovery": {"approach": None, "scope": None, "source_id": None},
    "spec": {"out_of_scope": [], "source_id": None},
    "criterion": {"card_id": None, "implementation_status": "not_started", "last_report_ref": None},
    "scenario": {"validation_status": "not_run", "last_report_ref": None, "last_reported_status": None},
    "card": {"defect": None, "blocked_reason": None},
    "resource": {"source_refs": [], "content_revision": 1},
    "message": {"reply_to": None, "answered": False},
    "decision": {"context": None, "alternatives": [], "requirement_ids": []},
    "knowledge_proposal": {"supporting_refs": [], "disposition_note": None},
}
STATES = {"discovery": "draft", "spec": "draft", "card": "not_started", "knowledge_proposal": "open",
          "progress_report": "recorded"}
READS = {"pulse_list", "pulse_read", "pulse_next", "pulse_knowledge_search"}
LEAVES = {"requirement", "criterion", "scenario", "resource", "relation", "decision"}


class WorkspaceError(ValueError):
    def __init__(self, code, message, *, field=None, revision=None):
        self.code = code
        self.field = field
        self.revision = revision
        super().__init__(message)


def now():
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def as_status(entity):
    return dict(entity, status=entity["state"])


def summary(entity):
    keys = ("entity_type", "id", "project_id", "ref", "revision", "state", "archived")
    return {k: entity[k] for k in keys} | {"title": (
        entity.get("title") or entity.get("name") or entity.get("statement") or entity["entity_type"].replace("_", " ")
    )[:240]}


def mutation(entity):
    return {"entity": summary(entity), "revision": entity["revision"], "replayed": False,
            "metrics": None, "next_target": None}


class Workspace:
    def __init__(self, path, protocol=None):
        self.path = path
        self.protocol = protocol or {}

    def call(self, tool, args, actor="local", source="user"):
        entry = registry().get(tool)
        try:
            if not entry:
                raise WorkspaceError("not_found", "Tool not found.")
            try:
                validator(entry["input"]).validate(args)
            except ValidationError as error:
                path = ".".join(str(item) for item in error.absolute_path)
                raise WorkspaceError("invalid_arguments", error.message[:480], field=path or None) from None
            with transaction(self.path, write=tool not in READS) as store:
                actions = Actions(store, actor, source, self.protocol)
                body = {"status": "ok", "data": actions.invoke(tool, args)}
                bound = 16_384 if tool in {"pulse_read", "pulse_report_progress"} else 8_192
                if len(json_bytes(body)) > bound:
                    raise WorkspaceError("payload_too_large", "The response exceeds the byte budget. Retry with a smaller limit.")
                validator(entry["output"]).validate(body)
            return body
        except WorkspaceError as error:
            return {"status": "error", "data": None, "error": {
                "code": error.code, "message": str(error), "retryable": error.code == "revision_conflict",
                "field": error.field, "current_revision": error.revision,
            }}


class Actions:
    def __init__(self, store, actor, source, protocol):
        self.store = store
        self.actor = actor
        self.source = source
        self.protocol = protocol

    def invoke(self, tool, args):
        request_id = args.get("request_id")
        if not request_id or tool in READS:
            return self.dispatch(tool, args)
        scope = args.get("project_id") or args.get("id") or "workspace"
        identity = (scope, tool, request_id)
        serialized = json_bytes(args).decode()
        previous = self.store.db.execute(
            "SELECT request,response FROM replay WHERE scope=? AND tool=? AND request_id=?", identity
        ).fetchone()
        if previous:
            if previous[0] != serialized:
                raise WorkspaceError("request_id_conflict", "This request ID was used for a different mutation.")
            return json.loads(previous[1]) | {"replayed": True}
        result = self.dispatch(tool, args)
        self.store.db.execute("INSERT INTO replay VALUES(?,?,?,?,?)", (*identity, serialized, json_bytes(result).decode()))
        return result

    def dispatch(self, tool, args):
        if tool.endswith("_save"):
            return self.save(tool.removeprefix("pulse_").removesuffix("_save"), args)
        return {
            "pulse_list": self.list, "pulse_read": self.read, "pulse_transition": self.transition,
            "pulse_message_post": lambda a: self.save("message", a),
            "pulse_knowledge_propose": lambda a: self.save("knowledge_proposal", a),
            "pulse_next": self.next, "pulse_report_progress": self.report, "pulse_retire": self.retire,
            "pulse_knowledge_search": self.search,
        }[tool](args)

    def entity(self, key, *, kind=None, project=None, ref=False):
        result = self.resolve_ref(key) if ref else self.store.get(key)
        if not result or (kind and result["entity_type"] != kind):
            raise WorkspaceError("not_found", "The item does not exist in this workspace.")
        if project and result["project_id"] != project:
            raise WorkspaceError("scope_mismatch", "The item belongs to a different board.")
        return result

    def resolve_ref(self, ref):
        entity = self.store.ref(ref)
        if entity:
            return entity
        base, sep, rev = ref.rpartition("/revisions/")
        if sep and rev.isdecimal() and (entity := self.store.ref(base)):
            return self.store.version(entity["id"], int(rev), resource=entity["entity_type"] == "resource")
        return None

    @staticmethod
    def revision(entity, expected):
        if entity and entity["revision"] != expected:
            raise WorkspaceError("revision_conflict", "This item changed. Reload it before saving.",
                                 revision=entity["revision"])

    def write(self, entity, changes):
        changed = {key: val for key, val in changes.items() if entity.get(key) != val}
        if not changed:
            return entity
        return self.persist(entity | changed | {"revision": entity["revision"] + 1, "updated_at": now()})

    def touch(self, entity):
        if entity:
            return self.store.save(entity | {"revision": entity["revision"] + 1, "updated_at": now()})

    def persist(self, entity):
        saved = self.store.save(entity)
        knowledge.index_entity(self.store.db, saved)
        return saved

    def validate_scope(self, kind, value):
        project_id = value["project_id"]
        spec_id = value.get("spec_id")
        if kind != "project":
            self.entity(project_id, kind="project")
        if kind == "criterion":
            parent = self.entity(value["requirement_id"], kind="requirement", project=project_id)
            if parent["state"] == "retired":
                raise WorkspaceError("inactive_target", "This requirement is retired.")
            value["spec_id"] = spec_id = parent["spec_id"]
        if spec_id:
            self.entity(spec_id, kind="spec", project=project_id)
        if value.get("source_id"):
            origin = self.entity(value["source_id"], kind="discovery", project=project_id)
            if kind == "discovery" and origin["kind"] != "ideation":
                raise WorkspaceError("scope_mismatch", "A refinement starts from an ideation.")
        for key, target_kind in (("criterion_ids", "criterion"), ("requirement_ids", "requirement")):
            for target_id in value.get(key, []):
                target = self.entity(target_id, kind=target_kind, project=project_id)
                if target["spec_id"] != spec_id or target["state"] != "active":
                    raise WorkspaceError("scope_mismatch", "Link this item to active members of the same Spec.")
        if kind in {"relation", "resource", "knowledge_proposal", "message"}:
            for key in ("source_ref", "target_ref", "owner_ref", "subject_ref"):
                if key in value:
                    self.entity(value[key], project=project_id, ref=True)
        if kind == "relation":
            self.validate_relation(value)
        for key in ("source_refs", "supporting_refs"):
            for ref in value.get(key, []):
                self.entity(ref, project=project_id, ref=True)
        if kind == "resource":
            value["format"] = {"knowledge": "markdown", "mockup": "html", "architecture_diagram": "mermaid"}[value["kind"]]
        if kind == "message" and (value["kind"] == "answer" or value.get("reply_to")):
            question = self.store.get(value.get("reply_to"))
            self.domain_call(lifecycle.validate_message_reply, question, value)

    @staticmethod
    def domain_call(handler, *args, **kwargs):
        try:
            return handler(*args, **kwargs)
        except (lifecycle.LifecycleConflict, progress.ProgressConflict, ValueError) as error:
            code, _, detail = str(error).partition(": ")
            code = {"empty_report": "invalid_arguments", "duplicate_subject": "duplicate_item",
                    "card_not_found": "not_found", "cursor_out_of_range": "cursor_expired",
                    "criterion_not_owned": "item_not_in_card_scope", "scenario_outside_card": "item_not_in_card_scope"}.get(code, code)
            message = {
                "revise_before_material_edit": "Revise the item to return to draft before making a material edit.",
                "start_spec_before_execution": "Start the Spec before reporting execution.",
                "reopen_before_material_edit": "Reopen the item before making a material edit.",
                "reopen_ancestor_before_material_edit": "Reopen the Spec before making a material edit.",
                "reopen_before_material_implementation": "Reopen the Card before changing completed implementation.",
            }.get(detail, str(error).replace("_", " ").capitalize() + ".")
            raise WorkspaceError(code, message) from None

    def validate_relation(self, value):
        source = self.entity(value["source_ref"], ref=True, project=value["project_id"])
        target = self.entity(value["target_ref"], ref=True, project=value["project_id"])
        pair = (source["entity_type"], target["entity_type"])
        relation = value["relation"]
        valid = {
            "implements": pair == ("card", "criterion"),
            "corrects": pair == ("card", "criterion") and source.get("kind") == "bug",
            "depends_on": pair in {("card", "card"), ("spec", "spec")},
            "uses_resource": target["entity_type"] == "resource" and "/revisions/" in value["target_ref"],
            "constrains": pair in {("decision", "criterion"), ("decision", "requirement")},
        }
        if not valid[relation] or source["id"] == target["id"]:
            raise WorkspaceError("scope_mismatch", "The selected items cannot be linked this way.")
        if relation in {"implements", "corrects", "constrains"} and source.get("spec_id") != target.get("spec_id"):
            raise WorkspaceError("scope_mismatch", "These items must belong to the same Spec.")
        if relation == "implements" and target.get("card_id") not in (None, source["id"]):
            prior = self.store.get(value["id"])
            if not prior or prior["target_ref"] != value["target_ref"]:
                raise WorkspaceError("criterion_already_assigned", "This criterion already has an implementing card.")
        active = self.store.list(project=value["project_id"], kind="relation")
        if any(r["id"] != value["id"] and r["state"] == "active" and r["relation"] == relation
               and r["source_ref"] == value["source_ref"] and r["target_ref"] == value["target_ref"] for r in active):
            raise WorkspaceError("duplicate_item", "This relationship already exists.")
        if relation == "depends_on":
            queue, seen = [target["ref"]], set()
            while queue:
                current = queue.pop()
                if current == source["ref"]:
                    raise WorkspaceError("dependency_cycle", "This dependency would create a cycle.")
                if current in seen:
                    continue
                seen.add(current)
                queue += [r["target_ref"] for r in active if r["id"] != value["id"] and r["state"] == "active"
                          and r["relation"] == "depends_on" and r["source_ref"] == current]

    def save(self, kind, args):
        entity_id = args.get("id")
        old = self.entity(entity_id, kind=kind, project=args.get("project_id")) if entity_id else None
        self.revision(old, args.get("expected_revision"))
        values = {key: val for key, val in args.items()
                  if key not in {"id", "project_id", "request_id", "expected_revision"}}
        if old:
            immutable = {"card": ("spec_id", "kind"), "discovery": ("kind",),
                         "requirement": ("spec_id",), "criterion": ("requirement_id",), "scenario": ("spec_id",),
                         "decision": ("spec_id",), "resource": ("kind", "owner_ref"), "relation": ("relation",)}
            if any(key in values and old[key] != values[key] for key in immutable.get(kind, ())):
                raise WorkspaceError("scope_mismatch", "This edit would change the kind or parent of the item.")
            item = old | values
        else:
            entity_id = f"{kind}-{uuid4().hex[:16]}"
            project_id = args.get("project_id", entity_id)
            ref = f"pulse-lite://projects/{project_id}"
            if kind != "project":
                ref += f"/{COLLECTIONS[kind]}/{entity_id}"
            item = DEFAULTS.get(kind, {}) | values | {
                "entity_type": kind, "id": entity_id, "project_id": project_id, "ref": ref,
                "state": STATES.get(kind, "active"), "archived": False, "revision": 1,
                "created_at": now(), "updated_at": now(), "created_by": self.actor,
            }
        self.validate_scope(kind, item)
        spec = self.parent_spec(item)
        project = self.store.get(item["project_id"])
        material = not old or any(k not in {"title", "name"} and old.get(k) != v for k, v in values.items())
        if kind not in {"message", "knowledge_proposal"}:
            owner = self.resolve_ref(item["owner_ref"]) if kind == "resource" else None
            self.domain_call(lifecycle.validate_material_edit, as_status(old or item), target_type=kind,
                             material=material, ancestors=[as_status(a) for a in (owner, spec, project) if a and a != old])
        if old:
            if kind == "resource" and any(old.get(key) != item.get(key) for key in ("content", "title", "kind", "source_refs")):
                item["content_revision"] += 1
            saved = self.write(old, item)
        else:
            saved = self.persist(item)
        if saved == old:
            return mutation(saved)
        if kind == "message" and item.get("reply_to"):
            self.write(self.entity(item["reply_to"]), {"answered": True})
        if kind == "relation" and item["relation"] == "implements":
            target = self.entity(item["target_ref"], ref=True)
            card = self.entity(item["source_ref"], ref=True)
            if old and old["target_ref"] != item["target_ref"]:
                prior = self.entity(old["target_ref"], ref=True)
                self.write(prior, {"card_id": None})
            self.write(target, {"card_id": card["id"],
                                **({"implementation_status": "not_started"} if target["card_id"] != card["id"] else {})})
            spec = self.store.get(card["spec_id"])
        if spec and kind != "knowledge_proposal":
            self.update_scope(spec, saved, old, material)
        elif kind == "project" and old and old.get("rules") != saved.get("rules"):
            for spec in self.store.list(project=saved["id"], kind="spec"):
                self.update_scope(spec, saved, old, True)
        return mutation(self.store.get(saved["id"]))

    def parent_spec(self, item):
        if item.get("spec_id"):
            return self.store.get(item["spec_id"])
        for key in ("owner_ref", "source_ref", "subject_ref"):
            if (ref := item.get(key)) and (parent := self.resolve_ref(ref)):
                if parent["entity_type"] == "spec":
                    return parent
                if parent.get("spec_id"):
                    return self.store.get(parent["spec_id"])
        return None

    def update_scope(self, spec, item, old, material):
        snapshot = self.snapshot(spec)
        kind = item["entity_type"]
        cards = {row["id"]: self.store.get(row["id"]) for row in snapshot["cards"]}
        criteria = snapshot["criteria"]
        scenarios = snapshot["scenarios"]
        changed_criteria = set()
        changed_scenarios = set()
        affected = set()
        if kind == "criterion" and old and material:
            changed_criteria.add(item["id"])
        if kind == "requirement" and old and material:
            changed_criteria.update(row["id"] for row in criteria if row["requirement_id"] == item["id"])
        if kind == "scenario":
            changed_scenarios.add(item["id"])
            ids = set(item["criterion_ids"]) | set(old["criterion_ids"] if old else ())
            affected.update(row["card_id"] for row in criteria if row["id"] in ids)
        if kind == "relation":
            source = self.resolve_ref(item["source_ref"])
            target = self.resolve_ref(item["target_ref"])
            if source and source["entity_type"] == "card":
                affected.add(source["id"])
            if target and target["entity_type"] == "criterion":
                affected.add(target["card_id"])
                if item["relation"] == "implements":
                    changed_criteria.add(target["id"])
            if old and old["source_ref"] != item["source_ref"]:
                previous = self.resolve_ref(old["source_ref"])
                if previous:
                    affected.add(previous["id"])
            if item["relation"] in {"uses_resource", "constrains"} and material:
                changed_scenarios.update(row["id"] for row in scenarios)
        if kind == "project":
            changed_scenarios.update(row["id"] for row in scenarios)
        for row in criteria:
            if row["id"] in changed_criteria:
                affected.add(row["card_id"])
                self.write(self.store.get(row["id"]), {"implementation_status": "not_started"})
        for row in scenarios:
            changed = row["id"] in changed_scenarios or bool(changed_criteria.intersection(row["criterion_ids"]))
            if changed:
                affected.update(member["card_id"] for member in criteria if member["id"] in row["criterion_ids"])
                if row["last_reported_status"] is not None and material:
                    self.write(self.store.get(row["id"]), {"validation_status": "stale"})
        for card_id in sorted(set(cards) & affected):
            if card_id != item["id"]:
                self.touch(cards[card_id])
        self.touch(self.store.get(spec["id"]))

    def list(self, args):
        kind = next((key for key, val in COLLECTIONS.items() if val == args["kind"]), None)
        if not kind and args["kind"] == "progress":
            kind = "progress_report"
        scope = args["scope_ref"]
        parent = None if scope == "pulse-lite://workspace" else self.entity(scope, ref=True)
        rows = self.store.list(project=parent["project_id"] if parent else None, kind=kind)
        if not parent and kind != "project":
            rows = []
        if parent and parent["entity_type"] == "spec":
            rows = [row for row in rows if row.get("spec_id") == parent["id"] or row.get("owner_ref") == scope]
        if parent and parent["entity_type"] == "card":
            rows = [row for row in rows if row.get("card_id") == parent["id"] or row.get("owner_ref") == scope]
        if parent and kind == "message":
            rows = [row for row in self.store.list(project=parent["project_id"], kind=kind)
                    if row["subject_ref"] == scope]
        page, view = self.page([summary(x) for x in rows], args, budget=6_800)
        return {"scope_ref": scope, "items": view, "page": page}

    @staticmethod
    def page(rows, args, *, limit=20, budget=None):
        limit = args.get("limit", limit)
        scope = {key: val for key, val in args.items() if key != "cursor"}
        scope["effective_limit"] = limit
        fingerprint = sha256(json_bytes([scope, rows])).hexdigest()[:32]
        offset = 0
        if cursor := args.get("cursor"):
            prefix, separator, position = cursor.rpartition(":")
            if not separator or prefix != fingerprint or not position.isdecimal() or len(position) > 10:
                raise WorkspaceError("cursor_expired", "The listed items changed. Start from the first page.")
            offset = int(position)
        if offset < 0 or offset > len(rows):
            raise WorkspaceError("cursor_expired", "Start from the first page.")
        view = rows[offset:offset + limit]
        if budget:
            while len(view) > 1 and len(json_bytes(view)) > budget:
                view.pop()
        more = offset + len(view) < len(rows)
        return {"returned": len(view), "total": len(rows), "has_more": more, "total_is_exact": True,
                "next_cursor": f"{fingerprint}:{offset + len(view)}" if more else None}, view

    def read(self, args):
        if item := self.protocol.get(args["ref"]):
            return {"view": "protocol", "ref": item["uri"], "version": item["version"],
                    "content_hash": item["sha256"], "content": item["content"]}
        ref = args["ref"]
        base, _, revision = ref.rpartition("/history/")
        if base and revision.isdecimal():
            item = self.entity(base, ref=True)
            event = reading.history(self, item, {"event_revision": int(revision)}, summary_mode=False)
            if not event:
                raise WorkspaceError("not_found", "This revision does not exist.")
            return {"view": "history_event", "event": event}
        item = self.entity(ref, ref=True)
        section = args.get("section", "content")
        if section == "content":
            return reading.content(item, args, WorkspaceError)
        if section == "history":
            return reading.history(self, item, args)
        kind, project_id = item["entity_type"], item["project_id"]
        project = self.entity(project_id, kind="project")
        spec = item if kind == "spec" else self.parent_spec(item)
        relations = [row for row in self.store.list(project=project_id, kind="relation")
                     if item["ref"] in (row["source_ref"], row["target_ref"])]
        if section == "relations":
            page, view = self.page(relations, args, limit=10, budget=15_500)
            return {"view": "relations", "subject_ref": ref, "relations": view, "page": page}
        if section == "progress":
            cards = {item["id"]} if kind == "card" else {
                row["id"] for row in self.store.list(project=project_id, kind="card", spec=spec["id"] if spec else None)}
            reports = [reading.progress_summary(row) for row in self.store.list(project=project_id, kind="progress_report")
                       if row["card_id"] in cards]
            page, view = self.page(reports, args, limit=10, budget=15_500)
            return {"view": "progress", "subject_ref": ref, "reports": view, "page": page}
        refs = list(dict.fromkeys(ref for row in relations for ref in (row["source_ref"], row["target_ref"])
                                 if row["state"] == "active" and ref != item["ref"]))
        if section == "summary":
            metrics = None
            if kind in {"spec", "card"}:
                guide = self.next({"project_id": project_id, "target_type": kind, "target_id": item["id"]})
                metrics = {key: guide[key] for key in ("implementation", "validation")}
            return {"view": "summary", "entity": summary(item), "metrics": metrics,
                    "related_refs": refs[:12], "full_content": "read_content"}
        targets = [self.resolve_ref(ref) for ref in refs]
        members = self.store.list(project=project_id, spec=spec["id"]) if spec else []
        eligible = {row["id"]: row for row in [*members, *filter(None, targets)] if row["state"] != "retired"}
        page, view = self.page([summary(row) for row in eligible.values()], args, limit=10, budget=13_000)
        activity = "execution" if kind == "card" else "specification" if spec else "discovery"
        protocol = [item["uri"] for item in self.protocol.values() if item["topic"] in {"bootstrap", activity}]
        return {"view": "context", "target": summary(item), "project": summary(project),
                "spec": summary(spec) if spec else None, "context_revision": spec["revision"] if spec else item["revision"],
                "items": view, "page": page, "protocol_refs": protocol, "detail_policy": "read_all_obligations_before_execution"}

    def snapshot(self, spec):
        scope = self.store.list(project=spec["project_id"], spec=spec["id"])
        rows = {}
        for kind in ("requirement", "criterion", "scenario", "card"):
            rows[COLLECTIONS[kind]] = [as_status(row) for row in scope if row["entity_type"] == kind]
        relations = self.store.list(project=spec["project_id"], kind="relation")
        rows["relations"] = [as_status(row) | {"kind": row["relation"]} for row in relations]
        rows["dependencies"] = {}
        sources = {row["ref"]: row["id"] for row in [spec, *rows["cards"]]}
        for relation in relations:
            if relation["state"] != "active" or relation["relation"] != "depends_on":
                continue
            if subject := sources.get(relation["source_ref"]):
                if target := self.resolve_ref(relation["target_ref"]):
                    if target["state"] != "done" or target["archived"]:
                        rows["dependencies"].setdefault(subject, []).append(target)
        for criterion in rows["criteria"]:
            criterion["implementation"] = criterion["implementation_status"]
        for scenario in rows["scenarios"]:
            scenario["result"] = scenario["last_reported_status"]
            scenario["stale"] = scenario["validation_status"] == "stale"
        return rows | {"spec": as_status(spec), "project": as_status(self.entity(spec["project_id"], kind="project"))}

    def next(self, args):
        target = self.entity(args["target_id"], kind=args["target_type"], project=args["project_id"])
        spec = target if target["entity_type"] == "spec" else self.entity(target["spec_id"], kind="spec")
        limit = args.get("limit", 5)
        offset = 0
        if cursor := args.get("cursor"):
            parts = cursor.split(":")
            if len(parts) != 5 or parts[:3] != ["guide", target["id"], str(spec["revision"])] \
                    or not parts[3].isdigit() or parts[4] != str(limit):
                raise WorkspaceError("cursor_expired", "The guide changed. Start from the first page.")
            offset = int(parts[3])
        guide = self.domain_call(progress.build_guide, self.snapshot(spec), target_type=target["entity_type"],
                                 target_id=target["id"], limit=limit, offset=offset)
        if guide["page"]["has_more"]:
            guide["page"]["next_cursor"] = f"guide:{target['id']}:{spec['revision']}:{offset + guide['page']['returned']}:{limit}"
        return guide

    def transition(self, args):
        kind = args["target_type"]
        entity = self.entity(args["target_id"], kind=kind, project=args["project_id"])
        self.revision(entity, args["expected_revision"])
        action = args["action"]
        parent = self.store.get(entity["spec_id"]) if entity.get("spec_id") else None
        guide = self.next(args) if action == "complete" and kind in {"card", "spec"} else None
        project = self.store.get(entity["project_id"]) if kind != "project" else None
        ancestors_inactive = any(ancestor and (ancestor["archived"] or ancestor["state"] == "cancelled")
                                 for ancestor in (project, parent))
        updated = self.domain_call(lifecycle.transition, as_status(entity), target_type=kind, action=action,
                                   expected_revision=entity["revision"], reason=args.get("reason"), guide=guide,
                                   spec_status=parent["state"] if parent else None, ancestors_inactive=ancestors_inactive)
        changes = {"state": updated["status"], "archived": updated["archived"]}
        if kind == "card":
            changes["blocked_reason"] = updated["blocked_reason"]
        if kind == "knowledge_proposal":
            changes["disposition_note"] = args.get("reason")
        saved = self.write(entity, changes)
        if parent and saved != entity:
            self.touch(parent)
        if saved != entity and kind in {"card", "spec"}:
            self.touch_dependents(saved)
        if kind == "spec" and action == "complete":
            knowledge.publish(self.store, saved)
        return mutation(saved)

    def touch_dependents(self, entity):
        refs = {row["source_ref"] for row in self.store.list(project=entity["project_id"], kind="relation")
                if row["state"] == "active" and row["relation"] == "depends_on" and row["target_ref"] == entity["ref"]}
        dependents = {row["id"]: row for ref in refs if (row := self.resolve_ref(ref))}
        for row in list(dependents.values()):
            if parent := self.parent_spec(row):
                dependents.setdefault(parent["id"], parent)
        for row in dependents.values():
            self.touch(self.store.get(row["id"]))

    def report(self, args):
        from .reports import record
        return record(self, args)

    def retire(self, args):
        kind = args["target_type"]
        if kind not in LEAVES:
            raise WorkspaceError("invalid_transition", "Use archive for that item.")
        item = self.entity(args["target_id"], kind=kind, project=args["project_id"])
        self.revision(item, args["expected_revision"])
        if item["state"] == "retired":
            return mutation(item)
        spec = self.parent_spec(item)
        project = self.entity(item["project_id"], kind="project")
        self.domain_call(lifecycle.validate_material_edit, as_status(item), target_type=kind,
                         material=True, ancestors=[as_status(row) for row in (spec, project) if row])
        siblings = self.store.list(project=project["id"], spec=spec["id"]) if spec else []
        if kind == "requirement" and any(row.get("requirement_id") == item["id"] and row["state"] == "active" for row in siblings):
            raise WorkspaceError("pending_work", "Retire or reassign the active criteria before retiring their requirement.")
        if kind == "criterion" and any(item["id"] in row.get("criterion_ids", []) and row["state"] == "active" for row in siblings):
            raise WorkspaceError("pending_work", "Update the active scenarios before retiring this criterion.")
        if kind == "relation" and item["relation"] == "implements":
            target = self.entity(item["target_ref"], ref=True)
            self.write(target, {"card_id": None})
        saved = self.write(item, {"state": "retired"})
        if spec:
            self.update_scope(spec, saved, item, True)
        return mutation(saved)

    def search(self, args):
        project = self.entity(args["project_id"], kind="project")
        layer = args["layer"]
        query = args["query"]
        proposals = self.store.list(project=project["id"], kind="knowledge_proposal")
        hits = []
        for ref, hit_layer, excerpt, ranking in knowledge.search(self.store, project["id"], query, layer):
            item = self.resolve_ref(ref)
            if not item:
                continue
            related = [row["target_ref"] for row in proposals
                       if row["state"] == "applied" and row["source_ref"] == item["ref"]]
            hits.append({"source": summary(item | {"ref": ref}), "layer": hit_layer, "excerpt": excerpt[:620],
                         "score": max(0, -ranking), "related_refs": list(dict.fromkeys(related))[:8]})
        page, view = self.page(hits, args, limit=10, budget=6_700)
        return {"project_id": project["id"], "query": query, "layer": layer, "hits": view, "page": page,
                "projection": {"status": "current", "revision": project["revision"], "source_revision": project["revision"]}}
