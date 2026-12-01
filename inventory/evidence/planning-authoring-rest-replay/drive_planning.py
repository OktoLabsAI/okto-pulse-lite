from pathlib import Path
import json
import subprocess
import sys

from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","candidate"}
root=Path(__file__).resolve().parent
directory=root/edition
directory.mkdir()
home=directory/"home"
def run(name,*args):
    subprocess.run([sys.executable,"-B",str(root/name),edition,*args],cwd=root,timeout=280,check=True)
with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/"ready-1.json",{"origin":origin})
    run("authoring_before.py","before")
    run("complete.py")
    run("legacy.py")
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/"ready-2.json",{"origin":origin})
    run("authoring.py","restart")
assert not json.loads((directory/"errors-restart.json").read_bytes())
