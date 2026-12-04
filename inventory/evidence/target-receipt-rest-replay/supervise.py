from pathlib import Path
from time import monotonic, sleep
import subprocess, sys
root=Path(__file__).resolve().parent
edition=root/'lite'
edition.mkdir(exist_ok=True)
assert not (edition/'home').exists()
with (root/'hold.log').open('wb') as log:
    server=subprocess.Popen([sys.executable,'-B','-u','hold.py','lite'],cwd=root,stdout=log,stderr=subprocess.STDOUT)
    try:
        deadline=monotonic()+260
        while not (edition/'ready-1.json').is_file():
            if server.poll() is not None or monotonic() > deadline:
                raise RuntimeError('Isolated server did not become ready')
            sleep(.25)
        with (root/'http.log').open('wb') as capture:
            subprocess.run([sys.executable,'-B','-u','replay.py','lite','initial'],cwd=root,stdout=capture,
                           stderr=subprocess.STDOUT,timeout=420,check=True)
    finally:
        (edition/'restart').touch()
        (edition/'stop').touch()
        server.wait(timeout=300)
    if server.returncode:
        raise SystemExit(server.returncode)
