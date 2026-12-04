from pathlib import Path
import subprocess,sys
from stage_replay import serve, write_json

edition=sys.argv[1]
assert edition in {'baseline','lite'}
root=Path(__file__).resolve().parent
directory=root/edition
directory.mkdir()
home=directory/'home'

def run(script,*args):
    subprocess.run([sys.executable,'-I','-B',str(root/script),edition,*args],
                   cwd=directory,timeout=240,check=True)

with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/'ready-1.json',{'origin':origin})
    run('probe.py','1')
    run('legacy.py')
    run('qualify.py','1')
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/'ready-2.json',{'origin':origin})
    run('qualify.py','2')
