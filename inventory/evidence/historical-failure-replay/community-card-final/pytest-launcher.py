from pathlib import Path
import pytest
import sys
class Fixture:
    def pytest_collection_finish(self, session):
        for item in session.items:
            item.module._DEPENDENCIES = Path(sys.argv[1])
raise SystemExit(pytest.main(sys.argv[2:], plugins=[Fixture()]))
