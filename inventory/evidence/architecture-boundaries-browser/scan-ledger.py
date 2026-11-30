from pathlib import Path
import json
import sqlite3
import sys

root = Path(sys.argv[1])
for edition in ("tagged", "lite"):
    work = root / edition
    assert (work / "server.exit").read_text().strip() == "0"
    home = (work / "home").resolve(strict=True)
    database, = home.rglob("pulse.db")
    assert database.resolve().is_relative_to(home)
    fixture = json.loads((work / "ready.json").read_bytes())
    assert fixture["original_stores_used"] is False
    results = {}
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        for device, subject in fixture["subjects"].items():
            params = (subject["design_id"],)
            acknowledgements = db.execute(
                "SELECT design_version, actor_type, statement FROM architecture_warning_acknowledgements "
                "WHERE design_id = ? ORDER BY design_version",
                params,
            ).fetchall()
            findings = db.execute(
                "SELECT runs.design_version, findings.warning_code, findings.lifecycle "
                "FROM architecture_finding_runs AS runs JOIN architecture_findings AS findings "
                "ON runs.design_id = findings.design_id AND runs.critic_run_id = findings.critic_run_id "
                "WHERE runs.design_id = ? AND runs.is_current = 1",
                params,
            ).fetchall()
            assert acknowledgements == [
                (subject["initial_version"], "user", "Checked fixture coverage warnings."),
                (subject["initial_version"] + 1, "user", "Reviewed in Architecture tab before save."),
            ], acknowledgements
            assert len(findings) == 1 and findings[0][:2] == (subject["initial_version"] + 1, "entity_without_diagram")
            results[device] = {"acknowledgements": acknowledgements, "current_findings": findings}
    payload = {"database_mode": "read-only disposable copy", "integrity": "ok", "cases": results}
    (work / "ledger.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(edition, results)
