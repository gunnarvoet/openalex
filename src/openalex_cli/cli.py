"""CLI entry point for openalex-cli."""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

import httpx

from openalex_cli import formatting, query
from openalex_cli.client import OpenAlexClient, OpenAlexError
from openalex_cli.zotero_xref import annotate_works


def cmd_search(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Run a full-text search for works."""
    works = query.search_works(
        client,
        args.query,
        year=args.year,
        sort=args.sort,
        max_results=args.max,
    )
    statuses = annotate_works(works)
    print(formatting.format_work_list(works, zotero_statuses=statuses))


def cmd_author(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Look up an author and list their works."""
    author_info, works = query.get_author_works(
        client,
        args.name,
        year=args.year,
        max_results=args.max,
    )
    print(formatting.format_author(author_info))
    print()
    statuses = annotate_works(works)
    print(formatting.format_work_list(works, zotero_statuses=statuses))


def cmd_cited_by(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """List works that cite a given work."""
    works = query.get_cited_by(client, args.work_id, max_results=args.max)
    statuses = annotate_works(works)
    print(formatting.format_work_list(works, zotero_statuses=statuses))


def cmd_references(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """List works referenced by a given work."""
    works = query.get_references(client, args.work_id)
    statuses = annotate_works(works)
    print(formatting.format_work_list(works, zotero_statuses=statuses))


def cmd_related(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """List works related to a given work."""
    works = query.get_related(client, args.work_id)
    statuses = annotate_works(works)
    print(formatting.format_work_list(works, zotero_statuses=statuses))


def cmd_field_map(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Map a research field: top works, authors, institutions."""
    field_data = query.get_field_map(
        client,
        args.query,
        include_authors=args.authors,
        include_institutions=args.institutions,
    )
    statuses = annotate_works(field_data.get("works", []))
    print(formatting.format_field_map(field_data, zotero_statuses=statuses))


def cmd_doi(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Look up a single work by DOI."""
    work = query.get_work_by_doi(client, args.doi)
    statuses = annotate_works([work])
    raw_doi = work.get("doi")
    norm_doi = formatting.normalize_doi(raw_doi)
    status = statuses.get(norm_doi, "") if norm_doi else ""
    print(formatting.format_work(work, zotero_status=status))


def _make_pdf_filename(work: dict) -> str:
    """Build a filename from first author + year, falling back to DOI."""
    authors = work.get("authorships", [])
    year = work.get("publication_year", "unknown")

    if authors and authors[0].get("author", {}).get("display_name"):
        last_name = authors[0]["author"]["display_name"].split()[-1]
        # Keep only alphanumeric characters
        last_name = re.sub(r"[^a-zA-Z0-9]", "", last_name)
        return f"{last_name}_{year}.pdf"

    raw_doi = work.get("doi")
    if raw_doi:
        norm = formatting.normalize_doi(raw_doi) or "unknown"
        safe = re.sub(r"[^a-zA-Z0-9]", "_", norm)
        return f"{safe}.pdf"

    return f"unknown_{year}.pdf"


def cmd_pdf(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Download open-access PDF for a work."""
    resolved_id = query.resolve_work_id(client, args.work_id)
    work = client.get(f"/works/{resolved_id}")

    oa_info = work.get("open_access") or {}
    if not oa_info.get("is_oa"):
        raise OpenAlexError("This work is not open access — no PDF available.")

    oa_url = oa_info.get("oa_url")
    if not oa_url:
        raise OpenAlexError("Open access flagged but no OA URL found.")

    output_dir = Path(args.output).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = _make_pdf_filename(work)
    output_path = output_dir / filename

    title = work.get("title") or "Untitled"
    print(f"Downloading: {title}", file=sys.stderr)
    print(f"From: {oa_url}", file=sys.stderr)

    with httpx.Client(follow_redirects=True, timeout=60.0) as http:
        response = http.get(oa_url)
        response.raise_for_status()
        output_path.write_bytes(response.content)

    print(f"Saved to: {output_path}", file=sys.stderr)
    print(str(output_path))


def cmd_review(args: argparse.Namespace, client: OpenAlexClient) -> None:
    """Composite literature review workflow."""
    current_year = datetime.now().year

    # Step 1: search for top-cited papers on the topic
    top_cited = query.search_works(
        client,
        args.query,
        year=args.year,
        sort="citations",
        max_results=max(args.max, 20),
    )

    if not top_cited:
        print("_No works found for this query._")
        return

    # Determine median publication year
    pub_years = [w.get("publication_year") for w in top_cited if w.get("publication_year")]
    median_year = int(statistics.median(pub_years)) if pub_years else current_year - 5

    # Citation count threshold: use median citation count of the results
    cite_counts = [w.get("cited_by_count", 0) for w in top_cited]
    cite_median = statistics.median(cite_counts) if cite_counts else 0

    # Seminal works: high citations AND published before median year
    seminal = [
        w
        for w in top_cited
        if w.get("cited_by_count", 0) >= cite_median
        and (w.get("publication_year") or current_year) < median_year
    ]

    # Developments: everything else from top_cited
    seminal_ids = {w.get("id") for w in seminal}
    developments = [w for w in top_cited if w.get("id") not in seminal_ids]

    # Step 2: recent / frontier papers (last 3 years)
    recent_year = f"{current_year - 3}-{current_year}"
    frontier = query.search_works(
        client,
        args.query,
        year=recent_year,
        sort="citations",
        max_results=args.max,
    )

    # Step 3: deep mode — chase citations for top seminal works
    if args.depth == "deep":
        for seminal_work in seminal[:3]:
            work_id = seminal_work.get("id", "")
            if not work_id:
                continue
            short_id = work_id.rsplit("/", 1)[-1]
            cited = query.get_cited_by(client, short_id, max_results=10)
            # Merge into developments, avoiding duplicates
            existing_ids = {w.get("id") for w in developments} | seminal_ids
            for w in cited:
                if w.get("id") not in existing_ids:
                    developments.append(w)
                    existing_ids.add(w.get("id"))

    # Annotate all works
    all_works = seminal + developments + frontier
    statuses = annotate_works(all_works)

    # Inject statuses into format_review via format_work_list
    # format_review calls format_work_list internally without statuses,
    # so we pre-format using sections dict approach
    # Actually format_review just calls format_work_list without statuses.
    # We need to work around this. The simplest approach: monkey-patch is ugly.
    # Instead, let's just build the formatted output ourselves or accept the limitation.
    # Looking at format_review, it calls format_work_list(works) without zotero_statuses.
    # We'll call format_review and accept that statuses won't show, OR we format manually.
    # Better: build sections and format manually to include statuses.

    sections_parts = ["# Literature Review"]
    section_items = [
        ("Seminal Works", seminal),
        ("Key Developments", developments),
        ("Frontier / Recent Work", frontier),
    ]
    for label, works in section_items:
        sections_parts.append(f"## {label}\n")
        if works:
            sections_parts.append(formatting.format_work_list(works, zotero_statuses=statuses))
        else:
            sections_parts.append("_No works in this section._")

    print("\n\n".join(sections_parts))


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all subcommands.

    Returns
    -------
    argparse.ArgumentParser
        Fully configured CLI parser.
    """
    parser = argparse.ArgumentParser(
        prog="openalex",
        description="OpenAlex academic search CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- search ---
    p_search = subparsers.add_parser("search", help="Search works by text query")
    p_search.add_argument("query", help="Full-text search query")
    p_search.add_argument("--year", default=None, help="Year or range (e.g. 2015-2024)")
    p_search.add_argument(
        "--sort",
        default="relevance",
        choices=["relevance", "citations", "year"],
        help="Sort order (default: relevance)",
    )
    p_search.add_argument("--max", type=int, default=10, help="Max results (default: 10)")
    p_search.set_defaults(func=cmd_search)

    # --- author ---
    p_author = subparsers.add_parser("author", help="Look up author and their works")
    p_author.add_argument("name", help="Author name to search for")
    p_author.add_argument("--year", default=None, help="Year or range (e.g. 2020-2024)")
    p_author.add_argument("--max", type=int, default=25, help="Max works (default: 25)")
    p_author.set_defaults(func=cmd_author)

    # --- cited-by ---
    p_cited = subparsers.add_parser("cited-by", help="List works citing a given work")
    p_cited.add_argument("work_id", help="DOI or OpenAlex ID")
    p_cited.add_argument("--max", type=int, default=25, help="Max results (default: 25)")
    p_cited.set_defaults(func=cmd_cited_by)

    # --- references ---
    p_refs = subparsers.add_parser("references", help="List references of a given work")
    p_refs.add_argument("work_id", help="DOI or OpenAlex ID")
    p_refs.set_defaults(func=cmd_references)

    # --- related ---
    p_related = subparsers.add_parser("related", help="List works related to a given work")
    p_related.add_argument("work_id", help="DOI or OpenAlex ID")
    p_related.set_defaults(func=cmd_related)

    # --- field-map ---
    p_field = subparsers.add_parser("field-map", help="Map a research field")
    p_field.add_argument("query", help="Research field / topic query")
    p_field.add_argument("--authors", action="store_true", help="Include top authors")
    p_field.add_argument("--institutions", action="store_true", help="Include top institutions")
    p_field.set_defaults(func=cmd_field_map)

    # --- doi ---
    p_doi = subparsers.add_parser("doi", help="Look up a work by DOI")
    p_doi.add_argument("doi", help="DOI string")
    p_doi.set_defaults(func=cmd_doi)

    # --- pdf ---
    p_pdf = subparsers.add_parser("pdf", help="Download open-access PDF")
    p_pdf.add_argument("work_id", help="DOI or OpenAlex ID")
    p_pdf.add_argument(
        "--output",
        default="~/Downloads/",
        help="Output directory (default: ~/Downloads/)",
    )
    p_pdf.set_defaults(func=cmd_pdf)

    # --- review ---
    p_review = subparsers.add_parser("review", help="Composite literature review")
    p_review.add_argument("query", help="Research topic query")
    p_review.add_argument("--year", default=None, help="Year or range (e.g. 2010-2024)")
    p_review.add_argument(
        "--depth",
        default="shallow",
        choices=["shallow", "deep"],
        help="Review depth (default: shallow)",
    )
    p_review.add_argument(
        "--max", type=int, default=10, help="Max results per section (default: 10)"
    )
    p_review.set_defaults(func=cmd_review)

    return parser


def main() -> None:
    """Entry point for the openalex CLI.

    Parses arguments, dispatches to the appropriate subcommand handler,
    and handles top-level errors.
    """
    parser = build_parser()
    args = parser.parse_args()
    try:
        with OpenAlexClient() as client:
            args.func(args, client)
    except OpenAlexError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
