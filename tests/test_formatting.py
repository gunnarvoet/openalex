"""Tests for the formatting module."""

from __future__ import annotations

import pytest

from openalex_cli.formatting import (
    format_author,
    format_work,
    format_work_list,
    normalize_doi,
    reconstruct_abstract,
)


# --- reconstruct_abstract ---


def test_reconstruct_abstract_normal():
    inverted_index = {
        "Turbulent": [0],
        "mixing": [1, 15],
        "in": [2, 10],
        "a": [3],
        "fjord": [4],
        "is": [5],
        "driven": [6],
        "by": [7],
        "internal": [8],
        "waves": [9],
        "the": [11],
        "deep": [12],
        "ocean": [13],
        "interior.": [14],
    }
    result = reconstruct_abstract(inverted_index)
    assert result == (
        "Turbulent mixing in a fjord is driven by internal waves "
        "in the deep ocean interior. mixing"
    )


def test_reconstruct_abstract_none_returns_empty():
    assert reconstruct_abstract(None) == ""


def test_reconstruct_abstract_empty_dict_returns_empty():
    assert reconstruct_abstract({}) == ""


# --- normalize_doi ---


def test_normalize_doi_strips_https_prefix():
    assert normalize_doi("https://doi.org/10.1175/JPO-D-19-0123.1") == "10.1175/jpo-d-19-0123.1"


def test_normalize_doi_strips_http_prefix():
    assert normalize_doi("http://doi.org/10.1175/JPO-D-19-0123.1") == "10.1175/jpo-d-19-0123.1"


def test_normalize_doi_none_returns_none():
    assert normalize_doi(None) is None


def test_normalize_doi_lowercases():
    assert normalize_doi("10.1175/JPO-D-19-0123.1") == "10.1175/jpo-d-19-0123.1"


# --- format_work ---


def test_format_work_includes_title_year(work_fixture):
    result = format_work(work_fixture)
    assert "Turbulent mixing in a fjord" in result
    assert "2020" in result


def test_format_work_includes_authors(work_fixture):
    result = format_work(work_fixture)
    assert "Gunnar Voet" in result
    assert "Matthew Alford" in result


def test_format_work_includes_zotero_status(work_fixture):
    result = format_work(work_fixture, zotero_status="[in Zotero as @voet2020]")
    assert "[in Zotero as @voet2020]" in result


# --- format_work_list ---


def test_format_work_list_numbers_entries(works_search_fixture):
    works = works_search_fixture["results"]
    result = format_work_list(works)
    assert "**1.**" in result
    assert "**2.**" in result


def test_format_work_list_empty_returns_message():
    assert format_work_list([]) == "_No works found._"


# --- format_author ---


def test_format_author_includes_name_and_stats(author_fixture):
    author = author_fixture["results"][0]
    result = format_author(author)
    assert "Gunnar Voet" in result
    assert "h-index" in result
    assert "18" in result
    assert "45" in result
