"""Tests for the zotero_xref module."""

from __future__ import annotations

import sqlite3

import pytest

from openalex_cli.zotero_xref import annotate_works, lookup_dois


def _create_zotero_db(db_path):
    """Create a minimal Zotero-schema SQLite database for testing."""
    con = sqlite3.connect(str(db_path))
    con.executescript("""
        CREATE TABLE itemTypes (itemTypeID INTEGER PRIMARY KEY, typeName TEXT);
        INSERT INTO itemTypes VALUES (1, 'journalArticle');
        INSERT INTO itemTypes VALUES (2, 'attachment');
        INSERT INTO itemTypes VALUES (3, 'note');

        CREATE TABLE items (itemID INTEGER PRIMARY KEY, itemTypeID INTEGER);
        CREATE TABLE deletedItems (itemID INTEGER PRIMARY KEY);

        CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
        INSERT INTO fields VALUES (1, 'DOI');
        INSERT INTO fields VALUES (2, 'citationKey');

        CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER);
        CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value TEXT);
    """)
    con.close()
    return db_path


def _insert_item(db_path, item_id, doi, *, citation_key=None):
    """Insert a journal article with a DOI and optional citation key."""
    con = sqlite3.connect(str(db_path))
    con.execute("INSERT INTO items VALUES (?, 1)", (item_id,))

    # DOI value
    doi_value_id = item_id * 100
    con.execute("INSERT INTO itemDataValues VALUES (?, ?)", (doi_value_id, doi))
    con.execute("INSERT INTO itemData VALUES (?, 1)", (item_id,))
    # Link itemData to itemDataValues by making valueID match
    # The real schema uses a separate valueID column; we simulate via a view-free approach.
    # Actually the code joins itemData -> itemDataValues via valueID column.
    # Let's fix the schema to match the real Zotero structure.
    con.close()

    # Need to rebuild with correct schema. Let me do this properly.
    return


def _create_full_zotero_db(db_path, items):
    """Create a Zotero database with proper schema and insert items.

    Parameters
    ----------
    db_path : Path
        Where to create the database.
    items : list[dict]
        Each dict has keys: item_id, doi, citation_key (optional).
    """
    con = sqlite3.connect(str(db_path))
    con.executescript("""
        CREATE TABLE itemTypes (itemTypeID INTEGER PRIMARY KEY, typeName TEXT);
        INSERT INTO itemTypes VALUES (1, 'journalArticle');
        INSERT INTO itemTypes VALUES (2, 'attachment');
        INSERT INTO itemTypes VALUES (3, 'note');

        CREATE TABLE items (itemID INTEGER PRIMARY KEY, itemTypeID INTEGER);
        CREATE TABLE deletedItems (itemID INTEGER PRIMARY KEY);

        CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
        INSERT INTO fields VALUES (1, 'DOI');
        INSERT INTO fields VALUES (2, 'citationKey');

        CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER, valueID INTEGER);
        CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value TEXT);
    """)

    value_id = 1
    for item in items:
        con.execute("INSERT INTO items VALUES (?, 1)", (item["item_id"],))

        # Insert DOI
        con.execute("INSERT INTO itemDataValues VALUES (?, ?)", (value_id, item["doi"]))
        con.execute(
            "INSERT INTO itemData VALUES (?, 1, ?)", (item["item_id"], value_id)
        )
        value_id += 1

        # Insert citation key if provided
        if item.get("citation_key"):
            con.execute(
                "INSERT INTO itemDataValues VALUES (?, ?)",
                (value_id, item["citation_key"]),
            )
            con.execute(
                "INSERT INTO itemData VALUES (?, 2, ?)", (item["item_id"], value_id)
            )
            value_id += 1

    con.commit()
    con.close()


def test_lookup_dois_found(tmp_path, monkeypatch):
    db_path = tmp_path / "zotero.sqlite"
    _create_full_zotero_db(
        db_path,
        [{"item_id": 1, "doi": "10.1175/jpo-d-19-0123.1", "citation_key": "voet2020"}],
    )
    monkeypatch.setenv("ZOTERO_DB", str(db_path))
    result = lookup_dois(["10.1175/jpo-d-19-0123.1"])
    assert result["10.1175/jpo-d-19-0123.1"] == "[in Zotero as @voet2020]"


def test_lookup_dois_not_found(tmp_path, monkeypatch):
    db_path = tmp_path / "zotero.sqlite"
    _create_full_zotero_db(db_path, [])
    monkeypatch.setenv("ZOTERO_DB", str(db_path))
    result = lookup_dois(["10.9999/nonexistent"])
    assert result == {}


def test_lookup_dois_no_citekey(tmp_path, monkeypatch):
    db_path = tmp_path / "zotero.sqlite"
    _create_full_zotero_db(
        db_path,
        [{"item_id": 1, "doi": "10.1175/jpo-d-19-0123.1"}],
    )
    monkeypatch.setenv("ZOTERO_DB", str(db_path))
    # Also need a non-existent BibTeX DB so fallback doesn't find a key either
    monkeypatch.setenv("BIBTEX_DB", str(tmp_path / "nonexistent.sqlite"))
    result = lookup_dois(["10.1175/jpo-d-19-0123.1"])
    assert result["10.1175/jpo-d-19-0123.1"] == "[in Zotero]"


def test_lookup_dois_missing_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZOTERO_DB", str(tmp_path / "nonexistent.sqlite"))
    result = lookup_dois(["10.1175/jpo-d-19-0123.1"])
    assert result == {}


def test_annotate_works_marks_not_in_zotero(tmp_path, monkeypatch):
    db_path = tmp_path / "zotero.sqlite"
    _create_full_zotero_db(db_path, [])
    monkeypatch.setenv("ZOTERO_DB", str(db_path))

    works = [
        {"doi": "https://doi.org/10.1175/jpo-d-19-0123.1", "title": "Test paper"},
    ]
    result = annotate_works(works)
    assert result["10.1175/jpo-d-19-0123.1"] == "[not in Zotero]"
