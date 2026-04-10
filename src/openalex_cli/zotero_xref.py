"""DOI cross-referencing against local Zotero SQLite database."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path


def get_zotero_db_path() -> Path:
    """Return path to Zotero SQLite database.

    Uses ``ZOTERO_DB`` environment variable if set, otherwise defaults to
    ``~/Zotero/zotero.sqlite``.

    Returns
    -------
    Path
        Path to the Zotero SQLite database file.
    """
    env = os.environ.get("ZOTERO_DB")
    if env:
        return Path(env)
    return Path.home() / "Zotero" / "zotero.sqlite"


def get_bibtex_db_path() -> Path:
    """Return path to Better BibTeX SQLite database.

    Uses ``BIBTEX_DB`` environment variable if set, otherwise defaults to
    ``~/Zotero/better-bibtex-search.sqlite``.

    Returns
    -------
    Path
        Path to the Better BibTeX SQLite database file.
    """
    env = os.environ.get("BIBTEX_DB")
    if env:
        return Path(env)
    return Path.home() / "Zotero" / "better-bibtex-search.sqlite"


def _normalize_doi(doi: str) -> str:
    """Normalize a DOI: strip URL prefix and lowercase.

    Parameters
    ----------
    doi : str
        Raw DOI string, possibly with https://doi.org/ prefix.

    Returns
    -------
    str
        Normalized DOI string.
    """
    doi = doi.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi.org/"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi.lower()


def lookup_dois(dois: list[str]) -> dict[str, str]:
    """Look up a batch of DOIs against the local Zotero library.

    For each DOI found in Zotero, also look up the Better BibTeX cite key.

    Parameters
    ----------
    dois : list[str]
        List of raw DOI strings to look up (may include URL prefixes).

    Returns
    -------
    dict[str, str]
        Mapping of normalized DOI -> status string.
        ``'[in Zotero as @citekey]'`` if found with a cite key,
        ``'[in Zotero]'`` if found but no cite key.
        DOIs not found in Zotero are NOT included in the returned dict.
    """
    if not dois:
        return {}

    zotero_path = get_zotero_db_path()
    if not zotero_path.exists():
        print(f"Warning: Zotero database not found at {zotero_path}", file=sys.stderr)
        return {}

    # Normalize input DOIs for comparison
    normalized_input: dict[str, str] = {_normalize_doi(d): d for d in dois}
    input_set = set(normalized_input.keys())

    zotero_uri = f"file:{zotero_path}?mode=ro&immutable=1"

    # Query all DOIs + itemIDs from Zotero
    doi_sql = """
        SELECT i.itemID, idv_doi.value
        FROM items i
        JOIN itemData id_doi ON i.itemID = id_doi.itemID
        JOIN fields f ON id_doi.fieldID = f.fieldID AND f.fieldName = 'DOI'
        JOIN itemDataValues idv_doi ON id_doi.valueID = idv_doi.valueID
        WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
          AND i.itemTypeID NOT IN (
            SELECT itemTypeID FROM itemTypes WHERE typeName IN ('attachment', 'note')
          )
    """

    # normalized_doi -> itemID for matches
    matched: dict[str, int] = {}

    try:
        with sqlite3.connect(zotero_uri, uri=True) as zcon:
            zcon.row_factory = sqlite3.Row
            cursor = zcon.execute(doi_sql)
            for row in cursor:
                item_id: int = row["itemID"]
                raw_doi: str = row["value"]
                norm = _normalize_doi(raw_doi)
                if norm in input_set:
                    matched[norm] = item_id
    except sqlite3.Error as exc:
        print(f"Warning: Could not read Zotero database: {exc}", file=sys.stderr)
        return {}

    if not matched:
        return {}

    item_ids = list(matched.values())
    placeholders = ",".join("?" * len(item_ids))

    # Try to get cite keys from Zotero main DB first (citationKey field)
    citekey_sql = f"""
        SELECT id.itemID, idv.value
        FROM itemData id
        JOIN fields f ON id.fieldID = f.fieldID AND f.fieldName = 'citationKey'
        JOIN itemDataValues idv ON id.valueID = idv.valueID
        WHERE id.itemID IN ({placeholders})
    """

    # itemID -> cite key
    citekeys: dict[int, str] = {}

    try:
        with sqlite3.connect(zotero_uri, uri=True) as zcon:
            zcon.row_factory = sqlite3.Row
            cursor = zcon.execute(citekey_sql, item_ids)
            for row in cursor:
                citekeys[row["itemID"]] = row["value"]
    except sqlite3.Error as exc:
        print(f"Warning: Could not query cite keys from Zotero database: {exc}", file=sys.stderr)

    # Fall back to Better BibTeX DB for items still missing a cite key
    missing_ids = [iid for iid in item_ids if iid not in citekeys]
    if missing_ids:
        bibtex_path = get_bibtex_db_path()
        if bibtex_path.exists():
            bibtex_uri = f"file:{bibtex_path}?mode=ro&immutable=1"
            bbt_placeholders = ",".join("?" * len(missing_ids))
            bbt_sql = f"SELECT itemID, citekey FROM citekeys WHERE itemID IN ({bbt_placeholders})"
            try:
                with sqlite3.connect(bibtex_uri, uri=True) as bcon:
                    bcon.row_factory = sqlite3.Row
                    cursor = bcon.execute(bbt_sql, missing_ids)
                    for row in cursor:
                        citekeys[row["itemID"]] = row["citekey"]
            except sqlite3.Error as exc:
                print(f"Warning: Could not read Better BibTeX database: {exc}", file=sys.stderr)

    # Build result dict
    result: dict[str, str] = {}
    for norm_doi, item_id in matched.items():
        if item_id in citekeys:
            result[norm_doi] = f"[in Zotero as @{citekeys[item_id]}]"
        else:
            result[norm_doi] = "[in Zotero]"

    return result


def annotate_works(works: list[dict]) -> dict[str, str]:
    """Extract DOIs from a list of OpenAlex work dicts and look them up in Zotero.

    Parameters
    ----------
    works : list[dict]
        List of work dicts from the OpenAlex API, each possibly containing a
        ``"doi"`` key.

    Returns
    -------
    dict[str, str]
        Mapping of normalized DOI -> status string, suitable for passing to
        :func:`formatting.format_work_list` as ``zotero_statuses``.
        DOIs not found in Zotero map to ``'[not in Zotero]'``.
    """
    raw_dois: list[str] = []
    for work in works:
        doi = work.get("doi")
        if doi:
            raw_dois.append(doi)

    norm_dois = [_normalize_doi(d) for d in raw_dois]

    found = lookup_dois(raw_dois)

    # Add [not in Zotero] for all DOIs not returned by lookup_dois
    result: dict[str, str] = dict(found)
    for norm in norm_dois:
        if norm and norm not in result:
            result[norm] = "[not in Zotero]"

    return result
