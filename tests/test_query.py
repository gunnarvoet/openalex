"""Tests for the query module."""

from __future__ import annotations

import pytest

from openalex_cli.client import OpenAlexClient
from openalex_cli.query import (
    _batch_fetch_works,
    _normalize_doi,
    get_author_works,
    get_work_by_doi,
    resolve_work_id,
    search_works,
)


@pytest.fixture()
def mock_client(monkeypatch):
    """Create an OpenAlexClient with a monkeypatched get method.

    Returns a tuple of (client, calls_log) where calls_log records each call
    as a dict of {"endpoint": ..., "params": ...}.
    """
    client = OpenAlexClient.__new__(OpenAlexClient)
    calls: list[dict] = []

    def fake_get(endpoint, params=None):
        calls.append({"endpoint": endpoint, "params": params})
        return {}

    monkeypatch.setattr(client, "get", fake_get)
    return client, calls


def test_search_works_returns_results(monkeypatch, works_search_fixture):
    client = OpenAlexClient.__new__(OpenAlexClient)
    monkeypatch.setattr(client, "get", lambda *a, **kw: works_search_fixture)
    results = search_works(client, "ocean mixing")
    assert len(results) == 2
    assert results[0]["title"] == "Turbulent mixing in a fjord"


def test_search_works_year_filter(mock_client):
    client, calls = mock_client
    search_works(client, "ocean mixing", year=2020)
    assert len(calls) == 1
    assert "publication_year:2020" in calls[0]["params"]["filter"]


def test_get_author_works_two_step(monkeypatch, author_fixture, author_works_fixture):
    client = OpenAlexClient.__new__(OpenAlexClient)
    responses = [author_fixture, author_works_fixture]
    call_count = {"n": 0}

    def fake_get(endpoint, params=None):
        idx = call_count["n"]
        call_count["n"] += 1
        return responses[idx]

    monkeypatch.setattr(client, "get", fake_get)
    author_info, works = get_author_works(client, "Gunnar Voet")
    assert author_info["display_name"] == "Gunnar Voet"
    assert len(works) == 1
    assert call_count["n"] == 2


def test_get_work_by_doi_normalizes(mock_client):
    client, calls = mock_client
    get_work_by_doi(client, "https://doi.org/10.1175/JPO-D-19-0123.1")
    assert len(calls) == 1
    assert calls[0]["endpoint"] == "/works/doi:10.1175/jpo-d-19-0123.1"


def test_resolve_work_id_doi(monkeypatch, work_fixture):
    client = OpenAlexClient.__new__(OpenAlexClient)
    monkeypatch.setattr(client, "get", lambda *a, **kw: work_fixture)
    resolved = resolve_work_id(client, "10.1175/jpo-d-19-0123.1")
    assert resolved == "W2741809807"


def test_resolve_work_id_openalex_id(monkeypatch, work_fixture):
    client = OpenAlexClient.__new__(OpenAlexClient)
    monkeypatch.setattr(client, "get", lambda *a, **kw: work_fixture)
    resolved = resolve_work_id(client, "W2741809807")
    assert resolved == "W2741809807"


def test_normalize_doi_internal():
    assert _normalize_doi("https://doi.org/10.1175/JPO-D-19-0123.1") == "10.1175/jpo-d-19-0123.1"
    assert _normalize_doi("10.1175/JPO-D-19-0123.1") == "10.1175/jpo-d-19-0123.1"


def test_batch_fetch_works_splits_batches(monkeypatch):
    client = OpenAlexClient.__new__(OpenAlexClient)
    calls: list[dict] = []

    def fake_get(_endpoint, params=None):
        calls.append({"endpoint": _endpoint, "params": params})
        # Return a fake work for each ID in the batch
        assert params is not None
        ids_in_filter = params["filter"].replace("openalex_id:", "").split("|")
        return {"results": [{"id": f"https://openalex.org/{wid}"} for wid in ids_in_filter]}

    monkeypatch.setattr(client, "get", fake_get)

    # Create 120 fake IDs to force 3 batches (50+50+20)
    work_ids = [f"W{i:010d}" for i in range(120)]
    results = _batch_fetch_works(client, work_ids)
    assert len(calls) == 3
    assert len(results) == 120
