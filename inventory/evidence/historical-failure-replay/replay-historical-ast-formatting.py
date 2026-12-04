from importlib.metadata import version
import json, os, subprocess, sys
from pathlib import Path
from verify_lite_inventory import historical_run_records
from replay_lite_gate_reviews import isolated_environment, write
lab=Path(os.environ['PULSE_R5_HISTORY_LAB'])
source=lab/'source'
interpreter=Path(os.environ['PULSE_R5_PY312'])
formatted=subprocess.check_output([str(interpreter),'-B','-c','import sys;print(sys.version.split()[0])'],text=True).strip()
assert formatted.startswith('3.12.')
report=json.loads(Path('inventory/r5-current-historical-failure-replay.json').read_bytes())
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()==report['candidate']
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=source)
name='core-06'
selectors=sorted({row['selector'] for row in historical_run_records(report,name)})
output=lab/'fidelity'/name
data=output/'data'
data.mkdir(parents=True)
write(output/'selection.json',{'source_commit':report['candidate'],'original_stores_used':False,'selectors':selectors,
   'marker_expression':report['marker_expression'],'pytest':version('pytest'),'pytest_asyncio':version('pytest-asyncio'),
   'ast_unparser_interpreter':formatted})
launch='''from inspect import getsource
from pathlib import Path
import subprocess
import sys
import pytest

class Fixture:
    def pytest_collection_finish(self, session):
        modules = {item.module for item in session.items
                   if item.nodeid.startswith('upstream/core/tests/test_validation_gates_unchanged.py::')}
        for module in modules:
            original = getsource(module._function_source)
            program = 'import ast, sys\\nfrom pathlib import Path\\n' + original + '\\nprint(_function_source(Path(sys.argv[1]), sys.argv[2]), end="")'
            def source(path, symbol):
                return subprocess.check_output([sys.argv[1], '-B', '-X', 'utf8', '-c', program, str(path), symbol], text=True, encoding='utf-8')
            module._function_source = source
raise SystemExit(pytest.main(sys.argv[2:], plugins=[Fixture()]))
'''
launcher=output/'pytest-launcher.py'
launcher.write_text(launch,encoding='utf-8',newline='\n')
command=[sys.executable,'-B',str(launcher),str(interpreter.resolve()),'-p','no:cacheprovider','-v','--tb=short',
         '-m',report['marker_expression'],'--basetemp',str(data/'pytest'),'--junitxml',str(output/'junit.xml'),*selectors]
with (output/'pytest.log').open('wb') as log:
    result=subprocess.run(command,cwd=source,env=isolated_environment(data),stdout=log,stderr=subprocess.STDOUT,timeout=240)
write(output/'exit.json',{'exit_code':result.returncode})
print(f'{name} with the Python {formatted} AST formatter: pytest exit {result.returncode}')
raise SystemExit(result.returncode)