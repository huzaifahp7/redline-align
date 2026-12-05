from pathlib import Path

import pytest

from redline_align.artifacts import read_jsonl
from redline_align.config import load_study
from redline_align.schemas import Assessment, Candidate, Scenario

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def root():
    return ROOT


@pytest.fixture
def study():
    return load_study(ROOT / "configs/study.yaml")


@pytest.fixture
def corpus():
    return (
        read_jsonl(ROOT / "data/fixtures/scenarios.jsonl", Scenario),
        read_jsonl(ROOT / "data/fixtures/candidates.jsonl", Candidate),
        read_jsonl(ROOT / "data/fixtures/assessments.jsonl", Assessment),
    )
