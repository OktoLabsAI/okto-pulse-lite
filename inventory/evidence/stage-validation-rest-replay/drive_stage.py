import json
from pathlib import Path
import shutil
import subprocess
import sys

from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","candidate"}
root=Path(__file__).resolve().parent/edition
sys.path.insert(0,str(root))
directory=root/edition
directory.mkdir()
home=directory/"home"
main=root/"stage_cycles.py"

def select(name):
    shutil.copyfile(root/f"stage_cycles.{name}.txt",main)

def run(name,*args):
    subprocess.run([sys.executable,"-B",str(root/name),edition,*args],cwd=root,
                   timeout=260,check=True)

with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/"ready-1.json",{"origin":origin})
    select("initial")
    run("stage_cycles.py","before")
    select("resume")
    run("stage_cycles.py","resume")
    select("qualified")
    run("qualified.py")
    select("finish")
    run("finish.py")
    run("complete.py")
    run("paired_refinement.py")
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/"ready-2.json",{"origin":origin})
    run("restart_reads.py")
assert not json.loads((directory/"errors-after-restart.json").read_bytes())
