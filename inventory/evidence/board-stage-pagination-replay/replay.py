"""Replay stage and card pagination, typeaheads and Board column windows over HTTP."""
import json
from importlib import import_module
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, uuid4, uuid5

sys.path.insert(0, r"D:/tmp/r5qa-5ff971bc/a03-coverage-02146596")
from stage_replay import Replay, serve, write_json

LAB = Path(__file__).resolve().parent
MISSING = "00000000-0000-4000-a000-000000000002"
STAGES = ("ideations", "refinements", "specs")


def seed(replay, home):
    named = {alias: identifier for identifier, alias in replay.ids.items()}
    boards = {}
    for label in ("main", "control"):
        key = f"board:{label}"
        if key not in named:
            result = replay.call(f"board.{label}", "POST", "/boards", 201, {"name": f"Pagination {label}"})
            named[key] = replay.remember(key, result["id"])
        boards[label] = named[key]
    records = {}
    for name, board_label in (("First", "main"), ("Second", "main"), ("Archived", "main"), ("Foreign", "control")):
        board = boards[board_label]
        current = records[name] = {"board": board}
        for stage in ("ideations", "specs"):
            key = f"{stage}:{name}"
            if key in named:
                current[stage] = named[key]
                continue
            data = {"title": f"Alpha {name}"}
            if stage == "specs":
                data["delivery_context"] = "greenfield"
            result = replay.call(f"seed.{stage}.{name}", "POST", f"/boards/{board}/{stage}", 201, data)
            current[stage] = replay.remember(f"{stage}:{name}", result["id"])
        key = f"refinements:{name}"
        current["refinements"] = named.get(key) or replay.remember(key, str(uuid4()))
        key = f"cards:{name}"
        if key not in named:
            data = {"title": f"Alpha {name} Card", "card_type": "normal", "spec_id": current["specs"]}
            card = replay.call(f"seed.cards.{name}", "POST", f"/boards/{board}/cards", 201, data)["card"]
            named[key] = replay.remember(key, card["id"])
        current["cards"] = named[key]
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home)
    with sqlite3.connect(database, timeout=30) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for position, (label, record) in enumerate(records.items(), 1):
            stamp = f"2026-01-{position:02} 11:00:00"
            owner, = db.execute("SELECT created_by FROM ideations WHERE id = ?", (record["ideations"],)).fetchone()
            db.execute(
                """INSERT INTO refinements
                   (id, ideation_id, board_id, title, status, edition, version, created_by, delivery_context)
                   VALUES (?, ?, ?, ?, 'draft', 1, 1, ?, 'greenfield')""",
                (record["refinements"], record["ideations"], record["board"], f"Refinement {label}", owner),
            )
            for table in (*STAGES, "cards"):
                db.execute(f"UPDATE {table} SET created_at=?, updated_at=?, archived=? WHERE id=?",
                           (stamp, stamp, label == "Archived", record[table]))
            if label == "Second":
                db.execute("UPDATE cards SET spec_id=NULL WHERE id=?", (record["cards"],))
    return boards, records


def add_window_fixtures(edition, home, records):
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home)
    source = records["First"]
    with sqlite3.connect(database, timeout=30) as db:
        package = "okto_pulse.community" if edition == "baseline" else "pulse_lite"
        verification = import_module(package + ".adapters.sqlite_verification_currentness")
        verification.install_verification_currentness_functions(db)
        db.execute("PRAGMA foreign_keys=ON")
        for index in range(25):
            stamp = f"2025-12-{index + 1:02} 11:00:00"
            new = {stage: str(uuid5(NAMESPACE_URL, f"pagination:{stage}:{index}")) for stage in (*STAGES, "cards")}
            for stage in (*STAGES, "cards"):
                patch = {"id": new[stage], "title": f"Filler {index:02}", "created_at": stamp, "updated_at": stamp}
                if stage == "refinements":
                    patch["ideation_id"] = new["ideations"]
                if stage == "cards":
                    patch.update(spec_id=new["specs"], position=index + 100)
                fields = [row[1] for row in db.execute(f"PRAGMA table_info({stage})")]
                columns = ", ".join(f'"{name}"' for name in fields)
                values = ", ".join("?" if name in patch else f'"{name}"' for name in fields)
                db.execute(f"INSERT INTO {stage} ({columns}) SELECT {values} FROM {stage} WHERE id=?",
                           (*[patch[name] for name in fields if name in patch], source[stage]))


def exercise(replay, boards, records, restarted=False):
    board = boards["main"]
    control = boards["control"]
    stage_uri = f"/boards/{board}"
    stage_template = "/api/v1/boards/{board_id}"

    def call(label, uri, template, params=None, status=200):
        query = "?" + urlencode(params) if params else ""
        return replay.call(label, "GET", uri + query, status, route=template)

    def ids(payload):
        return [row["id"] for row in payload["items"]]

    def result(payload, stage, names, *, total, overall, limit, offset=0):
        expected = {records[name][stage] for name in names}
        assert set(ids(payload)) == expected and len(ids(payload)) == len(expected), payload
        assert (payload["total_filtered"], payload["total_overall"], payload["limit"], payload["offset"]) == (
            total, overall, limit, offset,
        ), payload

    for stage in (*STAGES, "cards"):
        uri, route = f"{stage_uri}/{stage}", f"{stage_template}/{stage}"
        first = call(f"{stage}.first", uri, route, {"limit": 25})
        second = call(f"{stage}.second", uri, route, {"limit": 25, "offset": 25})
        all_ids = ids(first) + ids(second)
        expected = {records[name][stage] for name in ("First", "Second")}
        expected |= {str(uuid5(NAMESPACE_URL, f"pagination:{stage}:{index}")) for index in range(25)}
        assert len(ids(first)) == 25 and len(ids(second)) == 2 and set(all_ids) == expected
        assert all((p["total_filtered"], p["total_overall"], p["limit"], p["offset"]) == (27, 27, 25, index * 25)
                   for index, p in enumerate((first, second))), (first, second)

        if restarted:
            continue
        result(call(f"{stage}.control", f"/boards/{control}/{stage}", route), stage, ["Foreign"],
               total=1, overall=1, limit=25)
        archived = call(f"{stage}.archived", uri, route, {"include_archived": "true", "limit": 50})
        assert set(ids(archived)) == expected | {records["Archived"][stage]}
        assert archived["total_filtered"] == archived["total_overall"] == len(ids(archived)) == 28
        result(call(f"{stage}.search", uri, route, {"search": "aLpHa FiRsT"}), stage, ["First"],
               total=1, overall=27, limit=25)
        result(call(f"{stage}.empty_window", uri, route, {"limit": 25, "offset": 27}), stage, [],
               total=27, overall=27, limit=25, offset=27)
        call(f"{stage}.missing", f"/boards/{MISSING}/{stage}", route, status=404)

    refinement_route = "/api/v1/ideations/{ideation_id}/refinements"
    for label in ("First", "Second"):
        parent = records[label]["ideations"]
        result(call(f"nested.{label}", f"/ideations/{parent}/refinements", refinement_route),
               "refinements", [label], total=1, overall=1, limit=25)

    for stage in ("ideations", "specs"):
        uri, route = f"{stage_uri}/{stage}/lookup", f"{stage_template}/{stage}/lookup"
        found = call(f"{stage}.lookup.search", uri, route, {"search": "aLpHa FiRsT", "status": "draft"})
        assert ids(found) == [records["First"][stage]] and found["total"] == 1
        assert set(found["items"][0]) == {"id", "title", "status"}
        if restarted:
            continue
        first = call(f"{stage}.lookup.first", uri, route, {"limit": 1, "status": "draft,review", "search": "alpha"})
        second = call(f"{stage}.lookup.second", uri, route, {"limit": 1, "offset": 1, "status": "draft,review", "search": "alpha"})
        assert set(ids(first) + ids(second)) == {records[name][stage] for name in ("First", "Second")}
        assert all(p["total"] == 2 and p["offset"] == index and p["limit"] == 1
                   for index, p in enumerate((first, second)))
        call(f"{stage}.lookup.invalid", uri, route, {"limit": 0}, status=400)

    columns_uri, columns_route = f"{stage_uri}/columns", f"{stage_template}/columns"
    columns = call("columns.batch", columns_uri, columns_route, {"per_column_limit": 1, "search": "alpha"})
    not_started = columns["columns_meta"]["columns"]["not_started"]
    assert (not_started["total_filtered"], not_started["total_overall"]) == (2, 27)
    assert not_started["has_more"] is True
    assert not_started["facets"]["card_type"] == {"normal": 2}
    if restarted:
        return
    first = call("columns.first", columns_uri, columns_route, {"column": "not_started", "per_column_limit": 1, "search": "alpha"})
    second = call("columns.second", columns_uri, columns_route,
                  {"column": "not_started", "per_column_limit": 1, "offset": 1, "search": "alpha"})
    assert first["next_offset"] == 1 and second["next_offset"] is None
    assert set(ids(first) + ids(second)) == {records[name]["cards"] for name in ("First", "Second")}
    assert [row["id"] for row in columns["columns"]["not_started"]] == ids(first)
    call("columns.invalid", columns_uri, columns_route, {"offset": 1}, status=400)
    call("nested.missing", f"/ideations/{MISSING}/refinements", refinement_route, status=404)
    linked = f"{stage_uri}/specs/lookup"
    template = f"{stage_template}/specs/lookup"
    found = call("specs.lookup.linked", linked, template, {"linked_to_cards": "true", "search": "alpha"})
    assert ids(found) == [records["First"]["specs"]] and found["total"] == 1
    cards = f"{stage_uri}/cards"
    template = f"{stage_template}/cards"
    result(call("cards.linked", cards, template, {"spec_ids": records["First"]["specs"]}), "cards", ["First"],
           total=1, overall=27, limit=25)
    result(call("cards.unlinked", cards, template, {"spec_ids": "__unlinked__"}), "cards", ["Second"],
           total=1, overall=27, limit=25)


def run(edition, label, seeded=None, incomplete=False, ids_from=None):
    directory = LAB / label
    directory.mkdir()
    home = (LAB / seeded if seeded else directory) / "home"
    replay = Replay(directory)
    try:
        with serve(edition, directory, home, 3 if seeded else 1, []) as replay.origin:
            if seeded:
                replay.ids = json.loads((LAB / (ids_from or seeded) / "ids.json").read_bytes())
            if not seeded or incomplete == "complete-seeding":
                boards, records = seed(replay, home)
            else:
                named = {alias: identifier for identifier, alias in replay.ids.items()}
                boards = {role: named[f"board:{role}"] for role in ("main", "control")}
                records = {name: {stage: named[f"{stage}:{name}"] for stage in (*STAGES, "cards")}
                           for name in ("First", "Second", "Archived", "Foreign")}
            if incomplete == "add-window":
                add_window_fixtures(edition, home, records)
            exercise(replay, boards, records)
        before = {name: case for name, case in replay.cases.items() if case["route"] is not None}
        replay.cases = {}
        try:
            with serve(edition, directory, home, 2, []) as replay.origin:
                exercise(replay, boards, records, restarted=True)
            assert set(replay.cases) <= set(before)
            for name, case in replay.cases.items():
                assert case == before[name], name
        finally:
            replay.cases = {**before, **{f"{name}.restart": case for name, case in replay.cases.items()}}
        write_json(directory / "normalized.json", replay.normalize(replay.cases))
        print(f"{label}: {len(replay.cases)} cases")
    finally:
        write_json(directory / "raw.json", replay.cases)
        write_json(directory / "ids.json", replay.ids)


if __name__ == "__main__":
    run(*sys.argv[1:])

