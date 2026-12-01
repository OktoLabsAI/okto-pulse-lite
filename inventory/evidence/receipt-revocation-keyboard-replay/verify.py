from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

lab = Path(__file__).resolve().parent
sys.path.insert(0, str(lab/"helper"))
from stage_replay import serve

edition = sys.argv[1]
assert edition in {"baseline", "lite"}
work = lab / (sys.argv[2] if len(sys.argv) > 2 else edition)
work.mkdir()
source = {
    "baseline": lab.parent / "card-receipt-policy/baseline-final/home",
    "lite": lab.parent / "overlap-policy/trial-verified/lite-home",
}[edition]
for wal in source.rglob("*.db-wal"):
    assert wal.stat().st_size == 0
home = work / "home"
shutil.copytree(source, home, ignore=shutil.ignore_patterns("*.db-wal","*.db-shm","*.lock"))
original_db, = source.rglob("pulse.db")
db, = home.rglob("pulse.db")
title = "Other Card" if edition == "lite" else "Receipt policy Task control"
board_name = "Installed overlap policy" if edition == "lite" else "Card receipt policy control"
with sqlite3.connect(db.as_uri()+"?mode=ro", uri=True) as con:
    board, target, receipt = con.execute("""
        SELECT c.board_id, t.id, r.investigation_receipt_id FROM cards AS c
        JOIN implementation_targets AS t ON t.card_id=c.id
        JOIN implementation_target_resolutions AS r ON r.id=t.current_resolution_id
        WHERE c.title=?
    """, (title,)).fetchone()

def receipt_state(path):
    with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True) as con:
        assert con.execute("PRAGMA quick_check").fetchone() == ("ok",)
        row, = con.execute("SELECT * FROM code_investigation_receipts WHERE id=?", (receipt,)).fetchall()
        revocations, = con.execute("SELECT count(*) FROM code_investigation_receipt_revocations").fetchone()
        return {"receipt_row_sha256": sha256(repr(row).encode()).hexdigest(), "revocations": revocations}

before = receipt_state(original_db)
assert before == receipt_state(db) and before["revocations"] == 0
folder = work / "screenshots"
folder.mkdir()
source_code = (lab / "base.js").read_text(encoding="utf-8")
source_code = source_code.replace("'Other Card'", json.dumps(title))
source_code = source_code.replace("target:target-2", "target:" + target)
source_code = source_code.replace("    else if (path.includes('/receipts/') && path.endsWith('/receipt-2')) reads.push(path);\n", "")
jroute = json.dumps('/code-investigation-receipts/' + receipt)
source_code = source_code.replace("  const focus = (locator)", f"""  page.on('response', (response) => {{
    const path = new URL(response.url()).pathname;
    if (path.endsWith({jroute}))
      reads.push({{ method: response.request().method(), status: response.status(), path }});
  }});
  const focus = (locator)""")
source_code = source_code.replace("    await revoke.waitFor();", f"""    await revoke.waitFor();
    await receipt.getByText({json.dumps(receipt)}, {{ exact: true }}).waitFor();""", 1)
source_code = source_code.replace("    const reasonFocused = await focus(reason);", f"""    const reasonFocused = await focus(reason);
    await reason.scrollIntoViewIfNeeded();
    await page.screenshot({{ path: 'screenshots/revocation-' + width + '.png' }});""", 1)
if edition == "baseline":
    source_code = source_code.replace("const card = page.getByRole('dialog', { name: " + json.dumps(title) + " });",
                                      "const card = page.getByRole('tabpanel', { name: 'Implementation Targets' });")
    source_code = source_code.replace("const tab = card.getByRole(", "const tab = page.getByRole(")
runner = work / "receipt.js"
runner.write_bytes(source_code.encode())
opener = work / "open.js"
open_code = (lab / "tagged-open.js").read_text(encoding="utf-8")
open_code = open_code.replace("Card receipt policy control", board_name).replace("Receipt policy Task control", title)
open_code = open_code.replace("implementation_target_ad5cc21b88584b138dbcde9e8d6a475c", target)
if edition == "baseline":
    role = f"page.getByRole('button', {{ name: '{title}', exact: true }})"
    open_code = open_code.replace(role, f"page.getByText('{title}', {{ exact: true }})")
    open_code = open_code.replace("await card.getByRole('tab'", "await page.getByRole('tab'")
    open_code = open_code.replace("await card.locator(", "await page.getByRole('tabpanel', { name: 'Implementation Targets' }).locator(")
    open_code = open_code.replace("return await card.ariaSnapshot();", "return await page.getByRole('tabpanel', { name: 'Implementation Targets' }).ariaSnapshot();")
opener.write_bytes(open_code.encode())

prefix = ["rtk", "proxy", "C:/Users/jpamb/AppData/Local/npm-cache/_npx/31e32ef8478fbf80/node_modules/.bin/playwright-cli.cmd",
          f"-s=r5-receipt-verify-{edition}"]
with serve(edition, work, home, 1, []) as origin:
    with (work / "browser.log").open("wb") as log:
        try:
            for step in (["open",origin,"--browser=chrome"],["snapshot"],["run-code","--filename",str(opener)]):
                subprocess.run([*prefix,*step],cwd=work,check=True,timeout=120)
            subprocess.run([*prefix,"run-code","--filename",str(runner)],cwd=work,check=True,timeout=160,
                           stdout=log,stderr=subprocess.STDOUT)
        finally:
            subprocess.run([*prefix,"close"],cwd=work,timeout=50)
after = receipt_state(db)
assert after == before == receipt_state(original_db)
path = f"/api/v1/boards/{board}/code-investigation-receipts/{receipt}"
(work / "fixture.json").write_bytes((json.dumps({"receipt_route":path,"source_store":before,"observed_store":after,
                                                "original_stores_used":False}, indent=2)+"\n").encode())
