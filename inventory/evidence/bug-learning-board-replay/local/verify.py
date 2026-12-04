from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from zipfile import ZipFile

lab = Path(__file__).resolve().parent
repo = Path.cwd()
edition = sys.argv[1]
assert edition in {"baseline", "lite"}
record = json.loads((repo / "inventory/r5-bug-learning-board-restart-verification.json").read_bytes())
packages = {"lite": record["lite_wheel"]} if edition == "lite" else record["tagged_wheels"]
site = Path(sys.prefix) / "Lib/site-packages"
for label, item in packages.items():
    location = repo / "dist" / ("historical/" + item["sha256"] if label == "lite" else "baseline")
    wheel = location / Path(item["path"]).name
    assert sha256(wheel.read_bytes()).hexdigest() == item["sha256"], wheel
    with ZipFile(wheel) as archive:
        members = [name for name in archive.namelist()
                   if name.startswith(("core/", "pulse_lite/", "okto_pulse/")) and not name.endswith("/")]
        assert members and all((site / name).read_bytes() == archive.read(name) for name in members), wheel

run = lab / edition
assert not run.exists(), run
command = [sys.executable, "-I", "-B", "-u"]
with (lab / f"{edition}-hold.log").open("wb") as hold_log:
    process = subprocess.Popen([*command, str(lab / "hold.py"), edition], stdout=hold_log, stderr=subprocess.STDOUT)
    try:
        for phase in (1, 2):
            ready = run / f"ready-{phase}.json"
            deadline = monotonic() + 360
            while not ready.is_file():
                assert process.poll() is None and monotonic() < deadline, ready
                sleep(0.25)
            subprocess.run([*command, str(lab / "replay.py"), edition, str(phase)], check=True, timeout=180)
            (run / ("restart" if phase == 1 else "stop")).touch()
        assert process.wait(timeout=90) == 0
    finally:
        if process.poll() is None and run.exists():
            (run / "restart").touch()
            (run / "stop").touch()
            process.wait(timeout=90)
print(f"{edition} verified paired closeout policy across restart")
