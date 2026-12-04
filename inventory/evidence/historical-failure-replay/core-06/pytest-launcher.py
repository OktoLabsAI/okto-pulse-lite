from inspect import getsource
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
            program = 'import ast, sys\nfrom pathlib import Path\n' + original + '\nprint(_function_source(Path(sys.argv[1]), sys.argv[2]), end="")'
            def source(path, symbol):
                return subprocess.check_output([sys.argv[1], '-B', '-X', 'utf8', '-c', program, str(path), symbol], text=True, encoding='utf-8')
            module._function_source = source
raise SystemExit(pytest.main(sys.argv[2:], plugins=[Fixture()]))
