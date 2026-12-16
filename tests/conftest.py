from __future__ import annotations

from pathlib import Path

import pytest

from indiadcf import load_inputs

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def example_inputs():
    return load_inputs(ROOT / "examples" / "inputs" / "example_co.yaml")


@pytest.fixture
def peers_path():
    return ROOT / "data" / "sample" / "peers.csv"
