from pathlib import Path
import os, sys
source = Path(os.environ["R5_PINNED_TEST_WORKSPACE"]) / "src"
sys.path.insert(0, str(source))
import pytest
from core import __file__ as origin
assert Path(origin).resolve().is_relative_to(source.resolve())
raise SystemExit(pytest.main(sys.argv[1:]))
