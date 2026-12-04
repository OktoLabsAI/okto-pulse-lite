from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from importlib.metadata import version

from replay_lite_gate_reviews import isolated_environment, write
from verify_lite_standard_qualification import observe_junit

ROOT = Path.cwd()
REPORT = ROOT / 'inventory/r5-current-historical-failure-replay.json'
REFERENCE_GROUPS = ('community-01', 'community-02', 'core-01', 'core-02', 'core-03', 'core-04', 'core-05', 'core-06', 'replacements')


def selection(report):
    selected = defaultdict(set)
    for declaration in report['declarations'].values():
        for row in declaration['selection']:
            if row['run'] in REFERENCE_GROUPS:
                selected[row['run']].add(row['selector'])
    assert set(selected) == set(REFERENCE_GROUPS)
    return {group: sorted(selectors) for group, selectors in selected.items()}


def replay(name, selectors, source, output, support, report):
    data = output / 'data'
    data.mkdir(parents=True)
    environment = isolated_environment(data)
    environment.update(PYTHONPATH=os.pathsep.join(str(support / part) for part in (
        'scenario-dependency-overlay', 'sc24-predecessor-layout/core-overlay',
    )), PLAYWRIGHT_BROWSERS_PATH=str(Path(os.environ['LOCALAPPDATA']) / 'ms-playwright'))
    if name == 'core-04':
        original = support / 'sc24-predecessor-layout/data/.okto-pulse/test-runners/artifacts/previous-okto-pulse-0.4.2.whl'
        assert sha256(original.read_bytes()).hexdigest() == report['sc24_predecessor_pair']['community_wheel_sha256']
        destination = data / '.okto-pulse/test-runners/artifacts' / original.name
        destination.parent.mkdir(parents=True)
        copyfile(original, destination)
    write(output / 'selection.json', {'source_commit': report['candidate'], 'original_stores_used': False,
          'pytest': version('pytest'), 'pytest_asyncio': version('pytest-asyncio'),
          'marker_expression': report['marker_expression'], 'selectors': selectors})
    command = [sys.executable, '-B', '-m', 'pytest', '-p', 'no:cacheprovider', '-v', '--tb=short',
               '-m', report['marker_expression'], '--basetemp', str(data / 'pytest'),
               '--junitxml', str(output / 'junit.xml'), *selectors]
    with (output / 'pytest.log').open('wb') as log:
        result = subprocess.run(command, cwd=source, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=1500)
    write(output / 'exit.json', {'exit_code': result.returncode})
    if not (output / 'junit.xml').is_file():
        raise RuntimeError(f'No JUnit results written for {name}')
    seen = observe_junit(output / 'junit.xml')
    print(f'{name}: {len(selectors)} selectors and {len(seen)} outcomes, pytest exit {result.returncode}', flush=True)
    return result.returncode


def main():
    parser = ArgumentParser(description='Replay exact selectors from the historical failure inventory.')
    parser.add_argument('groups', nargs='*', choices=REFERENCE_GROUPS)
    args = parser.parse_args()
    lab = Path(os.environ['PULSE_R5_HISTORICAL_LAB'])
    support = Path(os.environ['PULSE_R5_PROBE_ASSETS'])
    source = (lab / 'source').resolve(strict=True)
    report = json.loads(REPORT.read_bytes())
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    diff = subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=source)
    if source == ROOT or commit != report['candidate'] or diff:
        raise ValueError('Historical failure replay requires the clean recorded Git revision')
    selectors = selection(report)
    output = lab / 'replay'
    groups = args.groups or REFERENCE_GROUPS
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(replay, name, selectors[name], source, output / name, support, report) for name in groups]
        results = [job.result() for job in jobs]
    return int(any(results))


if __name__ == '__main__':
    raise SystemExit(main())