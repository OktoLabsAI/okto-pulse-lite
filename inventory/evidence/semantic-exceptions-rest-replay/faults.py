"""Corroborate the installed HTTP failures with the adapter and storage contracts."""
from datetime import datetime, timezone
from importlib import import_module
import inspect
import json
from pathlib import Path
import re
import sqlite3
import sys

edition = sys.argv[1]
assert edition in {"baseline", "lite"}
stage = Path(__file__).resolve().parent / edition
home = (stage / "home").resolve(strict=True)
assert home.is_relative_to(stage.resolve())
fixture = json.loads((stage / "fixture.json").read_bytes())
host, core = ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")
api = import_module(host + ".api.policy_governance")
semantic = import_module(core + ".application.use_cases.semantic_guideline_governance")
for module in (api, semantic):
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve() / "Lib/site-packages")
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as session:
    ddl, = session.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='semantic_guideline_skips'").fetchone()
    marker = re.search(r"(?i)length\(event_id\)\s*=\s*(\d+)", ddl)
    assert marker and int(marker[1]) == 64 and "ck_sg_skip_digests" in ddl
    history_board = fixture["history"]["board_id"]
    rows = session.execute("SELECT status, skip_revision, length(event_id) FROM semantic_guideline_skips "
                           "WHERE board_id=? ORDER BY skip_revision, status", (history_board,)).fetchall()
    empty = session.execute("SELECT count(*) FROM semantic_guideline_skips WHERE board_id=?",
                            (fixture["skip"]["board_id"],)).fetchone()[0]
skip = {}
for label, typ in (("create", semantic.CreateSemanticPolicySkipUseCase),
                   ("revoke", semantic.RevokeSemanticPolicySkipUseCase)):
    event = typ()._id_factory("semantic-policy-skip-event", f"{history_board}:probe-{label}")
    assert re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", event)
    skip[label] = len(event)
fields = fixture["review"]
params = {"board_id": fields["board_id"], "waiver_id": fields["waiver_id"], "expected_waiver_revision": 2,
          "evaluated_at": datetime.now(timezone.utc), "idempotency_key": "diagnostic"}
adapted = api._adapt_values("revalidate_semantic_waiver", params, codec=None, actor=None)
cmd = semantic.RevalidateSemanticMetricWaiverCommand
extra = sorted(adapted.keys() - inspect.signature(cmd).parameters.keys())
assert extra == ["evidence_refs"] and adapted["evidence_refs"] == ()
log = (stage / "serve-1.log").read_text(encoding="utf-8", errors="replace")
message = "TypeError: RevalidateSemanticMetricWaiverCommand.__init__() got an unexpected keyword argument 'evidence_refs'"
assert message in log and empty == 0
data = {
    "skip_event_id_required_length": int(marker[1]),
    "skip_default_event_id_lengths": skip,
    "skip_table_constraint": "ck_sg_skip_digests",
    "rows_after_rejected_skip_create": empty,
    "historical_rows_after_rejected_skip_revoke": rows,
    "waiver_revalidation_extra_fields": extra,
    "waiver_revalidation_live_exception": message,
}
(stage / "faults.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
print(edition, data)


