"""The test suite must be runnable with the bare `pytest` console script."""

import sys
from pathlib import Path

_REPOSITORY_ROOT = Path(__file__).resolve().parent.parent


def test_the_repository_root_is_on_the_import_path():
    assert str(_REPOSITORY_ROOT) in sys.path
