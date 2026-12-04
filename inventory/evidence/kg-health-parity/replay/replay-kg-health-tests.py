from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
import json, os, subprocess, sys
from pathlib import Path
from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit

root=Path.cwd()
lab=Path(os.environ['PULSE_R5_KG_LAB'])
source=Path(os.environ['PULSE_R5_KG_CURRENT']).resolve(strict=True)
release=json.loads((root/'inventory/r5-stage-creation-visual-pair.json').read_bytes())
report=json.loads((root/'inventory/r5-kg-health-parity-probe-verification.json').read_bytes())
changed=json.loads((root/'inventory/r5-current-changed-test-verification.json').read_bytes())
commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
assert source != root and commit==release['lite_source_commit']
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=source)
for path,oid in report['current_source_recheck']['source_blobs'].items():
    assert subprocess.check_output(['git','rev-parse',f'{commit}:{path}'],cwd=source,text=True).strip()==oid
focused = [
    'upstream/core/tests/test_kg_health.py::test_each_blocking_health_probe_respects_endpoint_budget',
    report['current_source_recheck']['resolved_standard_node'],
    'upstream/core/tests/test_kg_r1_imp2.py::test_mismatch_does_not_override_canonical_debt',
]

def run(name, selectors):
    output=lab/name
    data=output/'data'
    data.mkdir(parents=True)
    marker=changed['marker_expression']
    files=sorted({selector.partition('::')[0] for selector in selectors})
    blobs={file:subprocess.check_output(['git','rev-parse',f'{commit}:{file}'],cwd=source,text=True).strip() for file in files}
    write(output/'selection.json',{'source_commit':commit,'original_stores_used':False,'selectors':selectors,'test_blobs':blobs,
          'pytest':version('pytest'),'pytest_asyncio':version('pytest-asyncio'),'marker_expression':marker})
    args=[sys.executable,'-B','-m','pytest','-p','no:cacheprovider','-v','--tb=short','-m',marker,
          '--basetemp',str(data/'pytest'),'--junitxml',str(output/'junit.xml'),*selectors]
    with (output/'pytest.log').open('wb') as log:
        result=subprocess.run(args,cwd=source,env=isolated_environment(data),stdout=log,stderr=subprocess.STDOUT,timeout=900)
    write(output/'exit.json',{'exit_code':result.returncode})
    outcomes=observe_junit(output/'junit.xml')
    print(f'{name}: {len(outcomes)} cases, exit {result.returncode}',flush=True)
    return result.returncode

with ThreadPoolExecutor(max_workers=2) as jobs:
    runs=[jobs.submit(run,'focused',focused),jobs.submit(run,'core-boundaries',changed['runs']['core-boundaries']['files'])]
    results=[job.result() for job in runs]
raise SystemExit(int(any(results)))