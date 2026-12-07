from pathlib import Path

import pytest
from helpers import decided

from redline_align.config import load_yaml
from redline_align.v2.config import load_v2_study

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def v2_study():
    return load_v2_study(ROOT / "configs/v2/study.yaml")


@pytest.fixture
def collection_config():
    return load_yaml(ROOT / "configs/v2/collection.yaml")


@pytest.fixture
def decided_study(v2_study):
    return decided(v2_study)
