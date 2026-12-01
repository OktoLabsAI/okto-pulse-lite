from pathlib import Path
import subprocess, sys
from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {'baseline','lite'}
root=Path(__file__).resolve().parent
directory=root/edition
directory.mkdir()
home=directory/'home'

def run(phase):
    subprocess.run([sys.executable,'-B',str(root/'replay.py'),edition,phase],
                   cwd=directory,timeout=180,check=True)

with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/'ready-1.json',{'origin':origin})
    for phase in ('prepare','initial','health'):
        run(phase)
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/'ready-2.json',{'origin':origin})
    for phase in ('restart','inventory'):
        run(phase)
