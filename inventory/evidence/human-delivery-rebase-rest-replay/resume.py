from pathlib import Path
import subprocess,sys

from resume_server import serve, write_json

root=Path(__file__).resolve().parent
edition='baseline'
directory=root/edition
home=directory/'home'
assert (directory/'initial.json').is_file() and home.resolve().is_relative_to(directory.resolve())
def run(script,*args):
    subprocess.run([sys.executable,'-B','-u',str(root/script),edition,*args],
                   cwd=directory,timeout=220,check=True)
old_log=directory/'serve-1.log'
old_log.rename(directory/'serve-1-before-resume.log')
with serve(edition,directory,home,1,[]) as origin:
    write_json(directory/'ready-1.json',{'origin':origin})
    run('replay.py','resume')
    run('replay.py','failed-read')
with serve(edition,directory,home,2,[]) as origin:
    write_json(directory/'ready-2.json',{'origin':origin})
    run('replay.py','restart')
    run('faults.py')
