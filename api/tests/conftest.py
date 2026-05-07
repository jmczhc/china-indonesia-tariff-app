"""Shared pytest fixtures."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def sample_tariffs() -> list[dict]:
    return json.loads((FIXTURES / "sample_tariffs.json").read_text())


@pytest.fixture(scope="session")
def golden_queries() -> list[dict]:
    return json.loads((FIXTURES / "golden_queries.json").read_text())
