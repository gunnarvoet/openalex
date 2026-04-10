"""Markdown output formatting and abstract reconstruction from inverted index."""

from __future__ import annotations


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Reconstruct plain text abstract from OpenAlex inverted index format.

    Parameters
    ----------
    inverted_index : dict[str, list[int]] or None
        Mapping of word to list of positions in the abstract.

    Returns
    -------
    str
        Reconstructed abstract text, or empty string if input is None.
    """
    if not inverted_index:
        return ""

    max_pos = max(pos for positions in inverted_index.values() for pos in positions)
    words = [""] * (max_pos + 1)

    for word, positions in inverted_index.items():
        for pos in positions:
            words[pos] = word

    return " ".join(words)


def normalize_doi(doi: str | None) -> str | None:
    """Normalize a DOI for comparison: strip URL prefix, lowercase.

    Parameters
    ----------
    doi : str or None
        Raw DOI string, possibly with https://doi.org/ prefix.

    Returns
    -------
    str or None
        Normalized DOI string, or None if input is None.
    """
    if doi is None:
        return None
    doi = doi.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi.org/"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi.lower()


def format_work(work: dict, zotero_status: str = "") -> str:
    """Format a single work as a markdown block.

    Parameters
    ----------
    work : dict
        Work dict from the OpenAlex API.
    zotero_status : str, optional
        Zotero status string, e.g. "[in Zotero as @key]" or "[not in Zotero]".

    Returns
    -------
    str
        Formatted markdown string.
    """
    title = work.get("title") or "Untitled"
    year = work.get("publication_year") or "n.d."

    authors = ", ".join(
        a["author"]["display_name"]
        for a in work.get("authorships", [])
        if a.get("author") and a["author"].get("display_name")
    )
    if not authors:
        authors = "Unknown"

    journal = ((work.get("primary_location") or {}).get("source") or {}).get(
        "display_name", "Unknown"
    )

    citations = work.get("cited_by_count", 0)

    raw_doi = work.get("doi")
    display_doi = normalize_doi(raw_doi) or ""

    is_oa = (work.get("open_access") or {}).get("is_oa", False)
    oa_label = "Yes" if is_oa else "No"

    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))

    lines = [
        f"### {title} ({year})",
        f"**Authors:** {authors}",
        f"**Journal:** {journal}",
    ]

    meta_parts = [f"**Citations:** {citations}"]
    if display_doi:
        meta_parts.append(f"**DOI:** {display_doi}")
    meta_parts.append(f"**OA:** {oa_label}")
    lines.append(" | ".join(meta_parts))

    if zotero_status:
        lines.append(zotero_status)

    if abstract:
        lines.append("")
        lines.append(f"> {abstract}")

    return "\n".join(lines)


def format_work_list(
    works: list[dict],
    zotero_statuses: dict[str, str] | None = None,
) -> str:
    """Format a list of works as numbered markdown.

    Parameters
    ----------
    works : list[dict]
        List of work dicts from the OpenAlex API.
    zotero_statuses : dict[str, str] or None, optional
        Mapping of normalized DOI -> status string such as
        "[in Zotero as @citekey]" or "[not in Zotero]".

    Returns
    -------
    str
        Numbered markdown listing of works.
    """
    if not works:
        return "_No works found._"

    blocks = []
    for i, work in enumerate(works, start=1):
        raw_doi = work.get("doi")
        norm_doi = normalize_doi(raw_doi)

        if zotero_statuses is not None:
            if norm_doi and norm_doi in zotero_statuses:
                status = zotero_statuses[norm_doi]
            else:
                status = "[not in Zotero]"
        else:
            status = ""

        block = format_work(work, zotero_status=status)
        first_line, sep, rest = block.partition("\n")
        numbered_block = f"**{i}.** {first_line}{sep}{rest}"
        blocks.append(numbered_block)

    return "\n\n---\n\n".join(blocks)


def format_author(author: dict) -> str:
    """Format author profile as markdown.

    Parameters
    ----------
    author : dict
        Author dict from the OpenAlex API.

    Returns
    -------
    str
        Formatted markdown string.
    """
    name = author.get("display_name") or "Unknown Author"

    institutions = author.get("last_known_institutions") or []
    institution = institutions[0].get("display_name", "Unknown") if institutions else "Unknown"

    works_count = author.get("works_count", 0)
    cited_by = author.get("cited_by_count", 0)
    h_index = (author.get("summary_stats") or {}).get("h_index", 0)
    i10_index = (author.get("summary_stats") or {}).get("i10_index", 0)

    lines = [
        f"## {name}",
        f"**Institution:** {institution}",
        f"**Works:** {works_count} | **Citations:** {cited_by} | **h-index:** {h_index} | **i10-index:** {i10_index}",
    ]

    oa_id = author.get("id", "")
    if oa_id:
        short_id = oa_id.replace("https://openalex.org/", "")
        lines.append(f"**OpenAlex:** {short_id}")

    return "\n".join(lines)


def format_field_map(
    field_data: dict,
    zotero_statuses: dict[str, str] | None = None,
) -> str:
    """Format field map results (works + optional authors + institutions).

    Parameters
    ----------
    field_data : dict
        Dict with optional keys: 'works', 'authors', 'institutions', 'meta'.
    zotero_statuses : dict[str, str] or None, optional
        Mapping of normalized DOI -> Zotero status string.

    Returns
    -------
    str
        Formatted markdown string.
    """
    sections = []

    meta = field_data.get("meta") or {}
    if meta:
        total = meta.get("count", "")
        query = meta.get("q", "")
        header_parts = []
        if query:
            header_parts.append(f"Query: **{query}**")
        if total:
            header_parts.append(f"Total results: **{total}**")
        if header_parts:
            sections.append("  ".join(header_parts))

    works = field_data.get("works") or []
    if works:
        sections.append("## Works\n")
        sections.append(format_work_list(works, zotero_statuses=zotero_statuses))

    authors = field_data.get("authors") or []
    if authors:
        sections.append("## Authors\n")
        author_blocks = [format_author(a) for a in authors]
        sections.append("\n\n---\n\n".join(author_blocks))

    institutions = field_data.get("institutions") or []
    if institutions:
        sections.append("## Institutions\n")
        inst_lines = []
        for inst in institutions:
            name = inst.get("display_name", "Unknown")
            country = inst.get("country_code", "")
            works_count = inst.get("works_count", 0)
            cited = inst.get("cited_by_count", 0)
            inst_lines.append(
                f"- **{name}**"
                + (f" ({country})" if country else "")
                + f" — {works_count} works, {cited} citations"
            )
        sections.append("\n".join(inst_lines))

    return "\n\n".join(sections) if sections else "_No results._"


def format_review(sections: dict) -> str:
    """Format a literature review with seminal, developments, and frontier sections.

    Parameters
    ----------
    sections : dict
        Dict with keys 'seminal', 'developments', 'frontier', each containing
        a list of work dicts.

    Returns
    -------
    str
        Formatted markdown literature review.
    """
    section_labels = {
        "seminal": "Seminal Works",
        "developments": "Key Developments",
        "frontier": "Frontier / Recent Work",
    }

    parts = ["# Literature Review"]

    for key, label in section_labels.items():
        works = sections.get(key) or []
        parts.append(f"## {label}\n")
        if works:
            parts.append(format_work_list(works))
        else:
            parts.append("_No works in this section._")

    return "\n\n".join(parts)
