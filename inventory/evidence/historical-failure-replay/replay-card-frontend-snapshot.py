from importlib.metadata import version
from io import BytesIO
import json, os, subprocess, sys, tarfile
from pathlib import Path
from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_inventory import historical_run_records
lab=Path(os.environ['PULSE_R5_HISTORICAL_LAB'])
support=Path(os.environ['PULSE_R5_PROBE_ASSETS'])
report=json.loads(Path('inventory/r5-current-historical-failure-replay.json').read_bytes())
name='community-card-final'
record,=historical_run_records(report,name)
selector=record['selector']
source_file=selector.partition('::')[0]
commit=report['candidate']
archive_files=['frontend','pyproject.toml', source_file, 'docs/CARD_STATUS_LIFECYCLE.md']
raw=subprocess.check_output(['git','archive',commit,*archive_files])
snapshot=lab/'card-frontend-snapshot'
if not snapshot.is_dir():
    snapshot.mkdir()
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        archive.extractall(snapshot,filter='data')
assert (snapshot/source_file).read_bytes().splitlines()==subprocess.check_output(['git','show',f'{commit}:{source_file}']).splitlines()
output=lab/'replay'/name
data=output/'data'
data.mkdir(parents=True)
write(output/'selection.json',{'source_commit':commit,'original_stores_used':False,'selectors':[selector],
    'marker_expression':report['marker_expression'],'pytest':version('pytest'),'pytest_asyncio':version('pytest-asyncio')})
launch='''from pathlib import Path
import pytest
import sys
class Fixture:
    def pytest_collection_finish(self, session):
        for item in session.items:
            item.module._DEPENDENCIES = Path(sys.argv[1])
raise SystemExit(pytest.main(sys.argv[2:], plugins=[Fixture()]))
'''
launcher=output/'pytest-launcher.py'
launcher.write_text(launch,encoding='utf-8',newline='\n')
command=[sys.executable,'-B',str(launcher),str(support/'source/frontend/node_modules'),'-p','no:cacheprovider','-v','--tb=short',
         '-m',report['marker_expression'],'--basetemp',str(data/'pytest'),'--junitxml',str(output/'junit.xml'),selector]
with (output/'pytest.log').open('wb') as log:
    result=subprocess.run(command,cwd=snapshot,env=isolated_environment(data),stdout=log,stderr=subprocess.STDOUT,timeout=240)
write(output/'exit.json',{'exit_code':result.returncode})
print(f'{name}: pytest exit {result.returncode}')
raise SystemExit(result.returncode)