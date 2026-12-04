from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import junit_identity, observe_junit

root = Path.cwd().resolve()
lab = Path(os.environ["PULSE_R5_KG_LAB"]).resolve(strict=True)
output = lab / "installed-delivery-qualified"
data = output / "data"
data.mkdir(parents=True)
fixture = Path("C:/Users/jpamb/AppData/Local/Temp/pulse-lite-native-delivery-current/browser-final/tests/test_inherited_br_promoted_ir_0").resolve(strict=True)
database = fixture / "candidates.sqlite"
digest = sha256(database.read_bytes()).hexdigest()
assert digest == "ce37d563cb61828ae9d8d884c52677cee4cfa2241d76a92e6b8e81363becacd5"
release = json.loads((root / "inventory/r5-stage-creation-visual-pair.json").read_bytes())
wheel = root / release["lite_wheel"]["path"]
assert sha256(wheel.read_bytes()).hexdigest() == release["lite_wheel"]["sha256"]
changed = json.loads((root / "inventory/r5-current-changed-test-verification.json").read_bytes())
node = changed["installed_opt_in"]["node"]
browser_cache = Path(os.environ["PULSE_R5_BROWSER_CACHE"]).resolve(strict=True)
assert not fixture.is_relative_to(root) and not data.is_relative_to(fixture)
assert (fixture / "partial-proof/receipt.key").is_file()
source = release["lite_source_commit"]
files = [node.partition("::")[0], "frontend/playwright.installed-delivery.config.ts", "frontend/tests/e2e/installed-delivery.spec.ts"]
blobs = {}
for relative in files:
    blob = subprocess.check_output(["git", "rev-parse", f"{source}:{relative}"], cwd=root, text=True).strip()
    assert blob == subprocess.check_output(["git", "rev-parse", f"HEAD:{relative}"], cwd=root, text=True).strip()
    blobs[relative] = blob
write(output / "selection.json", {"source_commit": source, "wheel": release["lite_wheel"], "fixture_sha256": digest,
      "test_blobs": blobs, "original_stores_used": False, "node": node})
env = isolated_environment(data)
env.update(PULSE_NATIVE_INSTALLED_PYTHON=sys.executable, PULSE_LITE_WHEEL=str(wheel),
           PULSE_NATIVE_DELIVERY_FIXTURE=str(fixture), PLAYWRIGHT_BROWSERS_PATH=str(browser_cache))
args = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-v", "--tb=short",
        "--basetemp", str(data / "pytest"), "--junitxml", str(output / "junit.xml"), node]
with (output / "pytest.log").open("wb") as log:
    process = subprocess.run(args, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=600)
write(output / "exit.json", {"exit_code": process.returncode})
assert sha256(database.read_bytes()).hexdigest() == digest
assert process.returncode == 0 and observe_junit(output / "junit.xml") == {junit_identity(node): ["passed"]}
raw = data / "pytest/test_installed_spa_preserves_n0"
report = json.loads((raw / "installed-browser-result.json").read_bytes())
assert report["prior_records_preserved"] == 4 and report["new_records"] == 1
assert observe_junit(raw / "browser.xml") == {
    ("installed-delivery.spec.ts", case): ["passed"] for case in changed["installed_opt_in"]["browser_cases"]
}
print("Installed Delivery passed with both browser cases and preserved all four evidence records.")
