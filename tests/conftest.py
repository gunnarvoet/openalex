"""Shared pytest fixtures for openalex-cli tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture()
def work_fixture() -> dict:
    """Load a single work API response fixture."""
    return json.loads((FIXTURES_DIR / "work.json").read_text())


@pytest.fixture()
def works_search_fixture() -> dict:
    """Load a works search API response fixture."""
    return json.loads((FIXTURES_DIR / "works_search.json").read_text())


@pytest.fixture()
def author_fixture() -> dict:
    """Load an author search API response fixture."""
    return json.loads((FIXTURES_DIR / "author.json").read_text())


@pytest.fixture()
def author_works_fixture() -> dict:
    """Load an author works API response fixture."""
    return json.loads((FIXTURES_DIR / "author_works.json").read_text())
