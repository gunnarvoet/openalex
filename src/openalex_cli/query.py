"""Query builder for OpenAlex API filters and two-step ID resolution."""

from __future__ import annotations

from openalex_cli.client import OpenAlexClient

SORT_MAP: dict[str, str] = {
    "relevance": "relevance_score:desc",
    "citations": "cited_by_count:desc",
    "year": "publication_year:desc",
}

_BATCH_SIZE = 50


def _normalize_doi(doi: str) -> str:
    """Strip DOI URL prefixes and lowercase.

    Parameters
    ----------
    doi : str
        Raw DOI string, possibly with ``https://doi.org/`` prefix.

    Returns
    -------
    str
        Normalized DOI (lowercase, no URL prefix).
    """
    for prefix in ("https://doi.org/", "http://doi.org/"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi.lower()


def _year_filter(year: str | int | None) -> str | None:
    """Build a publication_year filter fragment.

    Parameters
    ----------
    year : str, int, or None
        Single year (``2020``) or range (``"2015-2024"``).

    Returns
    -------
    str or None
        Filter fragment like ``"publication_year:2020"`` or None.
    """
    if year is None:
        return None
    return f"publication_year:{year}"


def _build_filter(*parts: str | None) -> str | None:
    """Combine non-None filter fragments with commas.

    Parameters
    ----------
    *parts : str or None
        Individual filter fragments.

    Returns
    -------
    str or None
        Comma-joined filter string, or None if all parts are None.
    """
    valid = [p for p in parts if p is not None]
    return ",".join(valid) if valid else None


def _batch_fetch_works(
    client: OpenAlexClient, work_ids: list[str], per_page: int = 50
) -> list[dict]:
    """Fetch works in batches using pipe-separated ID filters.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    work_ids : list[str]
        OpenAlex work IDs to fetch.
    per_page : int, optional
        Batch size, by default 50.

    Returns
    -------
    list[dict]
        List of work dicts.
    """
    results: list[dict] = []
    for i in range(0, len(work_ids), per_page):
        batch = work_ids[i : i + per_page]
        id_filter = "|".join(batch)
        params: dict = {
            "filter": f"openalex_id:{id_filter}",
            "per_page": len(batch),
        }
        data = client.get("/works", params=params)
        results.extend(data.get("results", []))
    return results


def search_works(
    client: OpenAlexClient,
    query: str,
    year: str | int | None = None,
    sort: str = "relevance",
    max_results: int = 10,
) -> list[dict]:
    """Search works by text query with optional year filter and sorting.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    query : str
        Full-text search query.
    year : str, int, or None, optional
        Publication year or year range (e.g. ``2020`` or ``"2015-2024"``).
    sort : str, optional
        Sort key: ``"relevance"``, ``"citations"``, or ``"year"``.
    max_results : int, optional
        Maximum number of results to return (max 200).

    Returns
    -------
    list[dict]
        List of work dicts from the API.
    """
    filt = _build_filter(_year_filter(year))
    params: dict = {
        "search": query,
        "sort": SORT_MAP.get(sort, sort),
        "per_page": min(max_results, 200),
    }
    if filt:
        params["filter"] = filt
    data = client.get("/works", params=params)
    return data.get("results", [])


def get_author_works(
    client: OpenAlexClient,
    author_name: str,
    year: str | int | None = None,
    max_results: int = 25,
) -> tuple[dict, list[dict]]:
    """Two-step resolution: search author by name, then fetch their works.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    author_name : str
        Author name to search for.
    year : str, int, or None, optional
        Publication year or year range filter.
    max_results : int, optional
        Maximum number of works to return.

    Returns
    -------
    tuple[dict, list[dict]]
        A tuple of (author_info_dict, list_of_work_dicts).

    Raises
    ------
    OpenAlexError
        If no author is found matching the name.
    """
    from openalex_cli.client import OpenAlexError

    # Step 1: resolve author name to ID
    author_data = client.get("/authors", params={"search": author_name, "per_page": 1})
    authors = author_data.get("results", [])
    if not authors:
        raise OpenAlexError(f"No author found for: {author_name}")

    author_info = authors[0]
    author_id = author_info["id"]

    # Step 2: fetch works by author ID
    filt = _build_filter(f"authorships.author.id:{author_id}", _year_filter(year))
    params: dict = {
        "filter": filt,
        "sort": SORT_MAP["citations"],
        "per_page": min(max_results, 200),
    }
    works_data = client.get("/works", params=params)
    return author_info, works_data.get("results", [])


def get_cited_by(
    client: OpenAlexClient,
    work_id: str,
    max_results: int = 25,
) -> list[dict]:
    """Get works that cite the given work.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    work_id : str
        DOI or OpenAlex ID of the target work.
    max_results : int, optional
        Maximum number of citing works to return.

    Returns
    -------
    list[dict]
        List of work dicts that cite the target work.
    """
    resolved_id = resolve_work_id(client, work_id)
    params: dict = {
        "filter": f"cites:{resolved_id}",
        "sort": SORT_MAP["citations"],
        "per_page": min(max_results, 200),
    }
    data = client.get("/works", params=params)
    return data.get("results", [])


def get_references(client: OpenAlexClient, work_id: str) -> list[dict]:
    """Get works referenced by the given work.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    work_id : str
        DOI or OpenAlex ID of the target work.

    Returns
    -------
    list[dict]
        List of referenced work dicts.
    """
    resolved_id = resolve_work_id(client, work_id)
    work = client.get(f"/works/{resolved_id}")
    ref_ids = work.get("referenced_works", [])
    if not ref_ids:
        return []
    return _batch_fetch_works(client, ref_ids, per_page=_BATCH_SIZE)


def get_related(client: OpenAlexClient, work_id: str) -> list[dict]:
    """Get works related to the given work.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    work_id : str
        DOI or OpenAlex ID of the target work.

    Returns
    -------
    list[dict]
        List of related work dicts.
    """
    resolved_id = resolve_work_id(client, work_id)
    work = client.get(f"/works/{resolved_id}")
    related_ids = work.get("related_works", [])
    if not related_ids:
        return []
    return _batch_fetch_works(client, related_ids, per_page=_BATCH_SIZE)


def get_work_by_doi(client: OpenAlexClient, doi: str) -> dict:
    """Look up a single work by DOI.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    doi : str
        DOI string, with or without ``https://doi.org/`` prefix.

    Returns
    -------
    dict
        Work dict from the API.
    """
    normalized = _normalize_doi(doi)
    return client.get(f"/works/doi:{normalized}")


def get_field_map(
    client: OpenAlexClient,
    query: str,
    include_authors: bool = False,
    include_institutions: bool = False,
) -> dict:
    """Map a research field: top works, optionally top authors and institutions.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    query : str
        Research field / topic search query.
    include_authors : bool, optional
        Whether to include top authors in the result.
    include_institutions : bool, optional
        Whether to include top institutions in the result.

    Returns
    -------
    dict
        Dictionary with keys ``"works"`` and optionally ``"authors"``
        and ``"institutions"``, each containing a list of result dicts.
    """
    result: dict = {}

    # Top works
    works_data = client.get(
        "/works",
        params={
            "search": query,
            "sort": SORT_MAP["citations"],
            "per_page": 25,
        },
    )
    result["works"] = works_data.get("results", [])

    if include_authors:
        authors_data = client.get(
            "/authors",
            params={
                "search": query,
                "sort": "cited_by_count:desc",
                "per_page": 10,
            },
        )
        result["authors"] = authors_data.get("results", [])

    if include_institutions:
        institutions_data = client.get(
            "/institutions",
            params={
                "search": query,
                "sort": "cited_by_count:desc",
                "per_page": 10,
            },
        )
        result["institutions"] = institutions_data.get("results", [])

    return result


def resolve_work_id(client: OpenAlexClient, work_id: str) -> str:
    """Resolve a DOI or OpenAlex ID to the canonical OpenAlex ID.

    Parameters
    ----------
    client : OpenAlexClient
        HTTP client instance.
    work_id : str
        DOI (contains ``/``) or OpenAlex ID (starts with ``W``).

    Returns
    -------
    str
        Canonical OpenAlex ID, e.g. ``"W2741809807"``.
    """
    if "/" in work_id:
        # Treat as DOI
        normalized = _normalize_doi(work_id)
        data = client.get(f"/works/doi:{normalized}")
    else:
        # Treat as OpenAlex ID
        data = client.get(f"/works/{work_id}")

    # Extract short ID from full URL like "https://openalex.org/W2741809807"
    full_id: str = data["id"]
    return full_id.rsplit("/", 1)[-1]
