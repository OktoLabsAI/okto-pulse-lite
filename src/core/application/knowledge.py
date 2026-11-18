"""Project the relational workspace into Working and Canonical search."""
import json
import re

from core.contracts import json_bytes


SEARCHABLE = {
    "project": ("name", "purpose", "rules"),
    "discovery": ("title", "problem", "approach", "scope"),
    "spec": ("title", "purpose", "scope", "delivery_context"),
    "requirement": ("statement",),
    "criterion": ("statement",),
    "scenario": ("title", "given", "when", "then"),
    "card": ("title", "objective", "defect"),
    "resource": ("title", "content"),
    "decision": ("title", "choice", "rationale"),
}


def index_entity(db, item):
    source = item["ref"]
    db.execute("DELETE FROM knowledge_fts WHERE project_id=? AND layer='working' AND source=?",
               (item["project_id"], source))
    if not item["archived"] and item["state"] not in {"retired", "cancelled"}:
        _add(db, item, "working", source)


def _add(db, item, layer, source):
    fields = SEARCHABLE.get(item["entity_type"])
    if fields is None:
        return
    text = "\n".join(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                     for field in fields if (value := item.get(field)))
    db.execute("INSERT INTO knowledge_fts VALUES(?,?,?,?)", (item["project_id"], layer, source, text))


def publish(store, spec):
    rows = [spec, *store.list(project=spec["project_id"], spec=spec["id"])]
    associated = set()
    for relation in store.list(project=spec["project_id"], kind="relation"):
        if relation["relation"] == "uses_resource" and relation["state"] == "active":
            if any(row["ref"] == relation["source_ref"] for row in rows):
                associated.add(relation["target_ref"])
    previous = store.db.execute("SELECT snapshot FROM canonical WHERE spec_id=?", (spec["id"],)).fetchall()
    for saved in previous:
        store.db.executemany("DELETE FROM knowledge_fts WHERE project_id=? AND layer='canonical' AND source=?",
                             [(spec["project_id"], ref) for ref in json.loads(saved[0])])
    contents = {}
    for item in rows:
        if item["entity_type"] not in SEARCHABLE or item["archived"] or item["state"] in {"retired", "cancelled"}:
            continue
        pinned = f"{item['ref']}/revisions/{item['revision']}"
        contents[pinned] = item | {"ref": pinned}
    for ref in associated:
        resource_ref, _, version = ref.rpartition("/revisions/")
        if (item := store.ref(resource_ref)) and version.isdecimal():
            saved = store.version(item["id"], int(version), resource=True)
            if saved:
                contents[ref] = saved | {"ref": ref}
    store.db.execute("INSERT INTO canonical VALUES(?,?,?)",
                     (spec["id"], spec["revision"], json_bytes(contents).decode()))
    for ref, item in contents.items():
        _add(store.db, item, "canonical", ref)


def search(store, project_id, query, layer):
    tokens = re.findall(r"[^\W_]+", query, re.UNICODE)
    if not tokens:
        return []
    match = " AND ".join(f'"{token}"' for token in tokens)
    sql = """SELECT source, layer, snippet(knowledge_fts, 3, '', '', ' … ', 32), bm25(knowledge_fts)
             FROM knowledge_fts WHERE knowledge_fts MATCH ? AND project_id=?"""
    parameters = [match, project_id]
    if layer != "both":
        sql += " AND layer=?"
        parameters.append(layer)
    return store.db.execute(sql + " ORDER BY bm25(knowledge_fts), layer, source", parameters).fetchall()
