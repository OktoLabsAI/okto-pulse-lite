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
    subprocess.run([sys.executable,'-B','-u',str(root/script),edition,*args],
                   cwd=directory,timeout=220,check=True)
with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/'ready-1.json',{'origin':origin})
    run('replay.py','initial')
    run('replay.py','failed-read')
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/'ready-2.json',{'origin':origin})
    run('replay.py','restart')
    run('faults.py')
