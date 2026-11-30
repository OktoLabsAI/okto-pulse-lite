from hashlib import sha256
from importlib.metadata import version
import json, os, subprocess, sys
from pathlib import Path
from xml.etree import ElementTree
from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import junit_identity, observe_junit

root=Path.cwd()
lab=Path(os.environ['PULSE_R5_KG_LAB'])
report=json.loads((root/'inventory/r5-kg-health-parity-probe-verification.json').read_bytes())
release=json.loads((root/'inventory/r5-stage-creation-visual-pair.json').read_bytes())
before=subprocess.check_output(['git','rev-parse',report['candidate_commit']+'^'],cwd=root,text=True).strip()
source=lab/'before-source'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()==before
assert source.resolve().is_relative_to(lab.resolve()) and not source.resolve().is_relative_to(root)
file='upstream/core/tests/test_kg_health.py'
base='src/core/services/kg_health_service.py'
qualified=release['lite_source_commit']
test=subprocess.check_output(['git','show',f'{qualified}:{file}'],cwd=root)
(source/file).write_bytes(test)
assert subprocess.check_output(['git','diff','--name-only'],cwd=source,text=True).splitlines()==[file]
selector=file+'::test_each_blocking_health_probe_respects_endpoint_budget'
selectors=[selector+'[graph_metrics-graph_snapshot]',selector+'[digest_layer_parity-parity_snapshot]']
output=lab/'before-diagnostic'; data=output/'data'; data.mkdir(parents=True)
write(output/'selection.json',{'source_commit':before,'original_stores_used':False,'selectors':selectors,
    'service_blob':subprocess.check_output(['git','rev-parse',f'{before}:{base}'],cwd=source,text=True).strip(),
    'test_overlay':{'source_commit':qualified,'path':file,'sha256':sha256(test).hexdigest()},
    'pytest':version('pytest'),'pytest_asyncio':version('pytest-asyncio')})
cmd=[sys.executable,'-B','-m','pytest','-p','no:cacheprovider','-v','--tb=short','--basetemp',str(data/'pytest'),
     '--junitxml',str(output/'junit.xml'),*selectors]
with (output/'pytest.log').open('wb') as log:
    result=subprocess.run(cmd,cwd=source,env=isolated_environment(data),stdout=log,stderr=subprocess.STDOUT,timeout=240)
write(output/'exit.json',{'exit_code':result.returncode})
observed=observe_junit(output/'junit.xml')
assert result.returncode==1 and observed=={junit_identity(selectors[0]):['failure'],junit_identity(selectors[1]):['passed']},observed
failure = ElementTree.parse(output/'junit.xml').find('.//failure')
assert failure is not None and ('assert digest_status == "available"' in failure.text or 'assert mismatch_counts == [1]' in failure.text), failure.text if failure is not None else None
print('Previous service loses the evaluated mismatch when graph metrics time out; the parity-timeout control passes.')