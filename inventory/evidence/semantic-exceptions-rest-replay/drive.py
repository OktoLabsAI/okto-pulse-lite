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
    subprocess.run([sys.executable,'-I','-B','-u',str(root/script),edition,*args],
                   cwd=directory,timeout=180,check=True)
with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/'ready-1.json',{'origin':origin})
    run('seed.py')
    run('replay.py','initial')
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/'ready-2.json',{'origin':origin})
    run('replay.py','restart')
    run('faults.py')
