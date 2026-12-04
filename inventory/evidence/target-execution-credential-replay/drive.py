from pathlib import Path
import subprocess
import sys

from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {"baseline","lite"}
directory=Path(__file__).resolve().parent/edition
directory.mkdir()
home=directory/"home"
for index,phase in ((1,"initial"),(2,"restart")):
    with serve(edition,directory,home,index,[]) as origin:
        write_json(directory/f"ready-{index}.json",{"origin":origin})
        subprocess.run([sys.executable,"-B",str(directory.parent/"replay.py"),edition,phase],
                       cwd=directory.parent,timeout=240,check=True)
