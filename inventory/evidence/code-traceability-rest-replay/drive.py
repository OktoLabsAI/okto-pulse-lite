from pathlib import Path
import subprocess
import sys

from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","lite"}
root=Path(__file__).resolve().parent
directory=root/edition
directory.mkdir()
home=directory/"home"
def run(name,phase):
    subprocess.run([sys.executable,"-B",str(root/name),edition,phase],cwd=root,timeout=240,check=True)
with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/"ready-1.json",{"origin":origin})
    run("seed.py","initial")
    run("replay.py","initial")
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/"ready-2.json",{"origin":origin})
    run("replay.py","restart")
