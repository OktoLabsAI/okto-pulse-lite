import os,sys
from pathlib import Path
import pytest
mode = sys.argv.pop(1)
origin = Path(os.environ['R5_PRESET_TEST_SOURCE']) / 'src' if mode == 'source' else Path(sys.prefix) / 'Lib/site-packages'
if mode == 'source': sys.path.insert(0,str(origin))
from core.domain import permissions
assert Path(permissions.__file__).resolve().is_relative_to(origin.resolve())
raise SystemExit(pytest.main(sys.argv[1:]))
