from concurrent.futures import ThreadPoolExecutor
import json, os, runpy, subprocess
from pathlib import Path
lab=Path(os.environ['PULSE_R5_HISTORICAL_LAB'])
support=Path(os.environ['PULSE_R5_PROBE_ASSETS'])
run=runpy.run_path(str(lab/'replay-historical-failures.py'))['replay']
report=json.loads(Path('inventory/r5-current-historical-failure-replay.json').read_bytes())
current=json.loads(Path('inventory/r5-stage-creation-visual-pair.json').read_bytes())['lite_source_commit']
selection=sorted({case['selector'] for case in report['separate_traceability_e2e']['declarations'].values()})
old, qualified=lab/'source', support/'source'
for source, sha in ((old,report['candidate']), (qualified,current)):
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()==sha
    assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=source)
source_tests='upstream/core/tests/test_spec_takedown_ts1_ts8.py'
with ThreadPoolExecutor(max_workers=2) as pool:
    historical=pool.submit(run,'community-traceability-e2e',selection,old,lab/'replay/community-traceability-e2e',support,{**report,'marker_expression':'e2e'})
    takedown=pool.submit(run,'current-takedown',[source_tests],qualified,lab/'replay/current-takedown',support,{**report,'candidate':current})
    results=[historical.result(),takedown.result()]
raise SystemExit(int(any(results)))