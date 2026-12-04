import ast
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from replay_lite_gate_reviews import isolated_environment, write

lab = Path(os.environ['PULSE_R5_GATE_LAB'])
checkout = lab / 'source'
output = lab / 'native-shards'
source = 'upstream/core/tests/test_readiness_native_scenarios.py'
owner = 'PersistedReadinessNativeScenarios'
tree = ast.parse((checkout / source).read_bytes())
tests = {int(method.name[7:9]): f'{source}::{owner}::{method.name}' for item in tree.body
         if isinstance(item, ast.ClassDef) and item.name == owner for method in item.body
         if isinstance(method, ast.FunctionDef) and method.name.startswith('test_sc')}
assert set(tests) == set(range(1,28))
groups = {'core-01-06': range(1,7), 'core-07-12': range(7,13), 'core-13-18': range(13,19),
          'database': (22,23,25,26,27), 'frontend': (19,20,21,24)}

def collect(name, cases):
    home = output / name / 'data'
    home.mkdir(parents=True)
    run = home.parent
    selection = [tests[index] for index in cases]
    write(run / 'selection.json', {'source_commit': '0c832d0fd1a48aec416eb844da0937e7380c94df', 'selectors': selection})
    env = isolated_environment(home)
    if name == 'frontend':
        from shutil import copyfile
        paired = home / '.okto-pulse/test-runners/artifacts'
        paired.mkdir(parents=True)
        wheel = 'previous-okto-pulse-0.4.2.whl'
        copyfile(lab / 'native-scenarios/data/.okto-pulse/test-runners/artifacts' / wheel, paired / wheel)
        env.update(PLAYWRIGHT_BROWSERS_PATH=str(Path(os.environ['LOCALAPPDATA']) / 'ms-playwright'),
                   PYTHONPATH=str(lab / 'sc24-predecessor-layout/core-overlay'))
    args = [sys.executable,'-B','-m','pytest','-p','no:cacheprovider','-v','--tb=short','--basetemp',
            str(home / 'pytest'),'--junitxml',str(run / 'junit.xml'),*selection]
    with (run / 'pytest.log').open('wb') as log:
        result = subprocess.run(args, cwd=checkout, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1500)
    write(run / 'exit.json', {'exit_code': result.returncode})
    print(f'{name}: {len(selection)} selected, pytest exit {result.returncode}', flush=True)
    return result.returncode

with ThreadPoolExecutor(max_workers=4) as pool:
    runs = {name: pool.submit(collect,name,cases) for name,cases in groups.items() if name != 'frontend'}
    results = [job.result() for job in runs.values()]
raise SystemExit(int(any(results)))