from pathlib import Path

import pytest

from detective.data import Workspace

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(scope="session")
def ws(tmp_path_factory):
    w = Workspace(tmp_path_factory.mktemp("ws") / "bd.duckdb")
    w.load_sample(SAMPLES)
    return w
