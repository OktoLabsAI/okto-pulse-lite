"""Record the installed store signature mismatch behind failed rebase application."""
import inspect
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys

edition = sys.argv[1]
assert edition in {"baseline", "lite"}
stage = Path(__file__).resolve().parent / edition
home = (stage / "home").resolve(strict=True)
assert home.is_relative_to(stage.resolve())
state = json.loads((stage / "state.json").read_bytes())
host, core = ("okto_pulse.community", "okto_pulse.core") if edition == "baseline" else ("pulse_lite", "core")
adapter = import_module(host + ".adapters.sqlalchemy_code_traceability")
contract = import_module(core + ".ports.code_traceability")
packages = Path(sys.prefix).resolve() / "Lib/site-packages"
assert all(Path(mod.__file__).resolve().is_relative_to(packages) for mod in (adapter, contract))
api = inspect.signature(contract.CodeTraceabilityStore.apply_spec_evidence_rebase)
concrete = inspect.signature(adapter.CommunitySqlAlchemyCodeTraceabilityStore.apply_spec_evidence_rebase)
missing_keys = sorted(api.parameters.keys() - concrete.parameters.keys())
message = "TypeError: CommunitySqlAlchemyCodeTraceabilityStore.apply_spec_evidence_rebase() got an unexpected keyword argument 'expected_delivery_context'"
log = (stage / "serve-1.log").read_text(encoding="utf-8", errors="replace")
assert message in log
db, = home.rglob("pulse.db")
assert db.resolve().is_relative_to(home)
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
    spec = conn.execute("SELECT version, delivery_context, source_refinement_snapshot_id, source_refinement_version, "
                        "source_context_sha256 FROM specs WHERE id=? AND board_id=?",
                        (state["spec_id"], state["board_id"])).fetchone()
    target = conn.execute("SELECT version, source_context_sha256 FROM refinement_snapshots WHERE id=?",
                          (state["target"]["snapshot_id"],)).fetchone()
out = {"missing_adapter_parameters": missing_keys, "live_exception": message,
       "persisted_spec": spec, "target_snapshot": target}
(stage / "faults.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf8")
print(edition, missing_keys)

