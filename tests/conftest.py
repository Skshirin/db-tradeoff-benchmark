import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bench import generator  # noqa: E402
from bench.designs import DESIGNS  # noqa: E402


@pytest.fixture(scope="session")
def baseline():
    return generator.load("baseline")


@pytest.fixture(scope="session")
def loaded(baseline):
    """All three designs loaded with the same baseline tier (needs both containers running)."""
    ds = {n: cls() for n, cls in DESIGNS.items()}
    for d in ds.values():
        d.load(baseline)
    return ds
