from concurrent.futures import ThreadPoolExecutor
import json, os, runpy, subprocess
from pathlib import Path
from verify_lite_inventory import historical_run_records
lab=Path(os.environ['PULSE_R5_HISTORICAL_LAB'])
support=Path(os.environ['PULSE_R5_PROBE_ASSETS'])
emptied=lab/'without-dependency-overlays'
emptied.mkdir(exist_ok=True)
run=runpy.run_path(str(lab/'replay-historical-failures.py'))['replay']
report=json.loads(Path('inventory/r5-current-historical-failure-replay.json').read_bytes())
old=lab/'source'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=old,text=True).strip()==report['candidate']
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=old)
# These two original profiles ran before dependency support was passed to the child.
profiles = [('community-02',emptied,lab/'fidelity'), ('community-dev-deps-retake',emptied,lab/'replay'),
            ('community-child-env',support,lab/'replay'), ('core-child-env',emptied,lab/'replay'),
            ('core-sc24-predecessor-pair',support,lab/'replay'),
            ('core-ts8-isolated',support,lab/'replay'), ('core-ts8-group',support,lab/'replay')]
with ThreadPoolExecutor(max_workers=3) as pool:
    jobs=[]
    for profile, assets, output in profiles:
        selected=sorted({case['selector'] for case in historical_run_records(report,profile)})
        assert selected,profile
        runner_name='core-04' if profile=='core-sc24-predecessor-pair' else profile
        jobs.append(pool.submit(run,runner_name,selected,old,output/profile,assets,report))
    results=[job.result() for job in jobs]
print('Supplementary replay exit codes',results,flush=True)