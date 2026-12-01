import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

root = Path(__file__).resolve().parent
edition = sys.argv[1]
assert edition in {"baseline", "candidate"}
runtime = Path(sys.argv[2])
run = root / edition
run.mkdir()
def call(script, *arguments):
    subprocess.run([sys.executable, "-B", str(root / script), edition, *arguments], cwd=root, timeout=180, check=True)
def ready(phase):
    path = run / f"ready-{phase}.json"
    deadline = time.monotonic() + 260
    while not path.is_file():
        if server.poll() is not None:
            raise RuntimeError(f"Server runner exited with {server.returncode}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Phase {phase} startup timed out")
        time.sleep(0.25)
    print(edition, "ready", phase, flush=True)
with (run / "hold.log").open("wb") as log:
    server = subprocess.Popen([str(runtime), "-B", str(root / "hold.py"), edition], cwd=root, stdout=log, stderr=subprocess.STDOUT)
    try:
        ready(1)
        call("catalog_replay.py", "1")
        call("resume_resource.py")
        shutil.copyfile(run / "raw-1-complete.json", run / "raw-1.json")
        (run / "restart").touch()
        ready(2)
        call("catalog_replay.py", "2")
        call("gate_effects.py")
    finally:
        for name in ("restart", "stop"):
            (run / name).touch()
        server.wait(timeout=280)
    if server.returncode:
        raise RuntimeError(f"Hold runner exited {server.returncode}")
