# openalex-cli

A command-line tool for searching academic literature via the [OpenAlex](https://openalex.org/) API. Search for papers, explore citation networks, look up authors, map research fields, and download open-access PDFs -- all from the terminal.

Results are formatted as Markdown and cross-referenced against a local [Zotero](https://www.zotero.org/) library so you can see at a glance which papers you already have.

## Installation

Requires Python 3.11+.

Run without installing:

```bash
uvx --from /path/to/openalex openalex search "ocean mixing"
```

Or install persistently as a tool:

```bash
uv tool install --from /path/to/openalex openalex-cli
```

For local development:

```bash
uv pip install -e .
```

For development with test/lint tools (adds pytest and ruff):

```bash
uv pip install -e ".[dev]"
```

## Configuration

Create `~/.config/openalex/config.yml`:

```yaml
# api_key: "your-openalex-api-key"
mailto: you@example.com
zotero_db: ~/Zotero/zotero.sqlite
bibtex_db: ~/Zotero/better-bibtex-search.sqlite
```

Environment variables override the config file when set:

| Config key   | Environment variable  | Default                                  |
|--------------|-----------------------|------------------------------------------|
| `api_key`    | `OPENALEX_API_KEY`    | None (unauthenticated access)            |
| `mailto`     | `OPENALEX_MAILTO`     | None (unauthenticated access)            |
| `zotero_db`  | `ZOTERO_DB`           | `~/Zotero/zotero.sqlite`                 |
| `bibtex_db`  | `BIBTEX_DB`           | `~/Zotero/better-bibtex-search.sqlite`   |

Setting `mailto` gives you access to the OpenAlex [polite pool](https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication#the-polite-pool) (faster, more reliable). An `api_key` provides authenticated access with higher rate limits.

## Usage

### Search for papers

```bash
openalex search "ocean mixing" --year 2020-2024 --sort citations --max 20
```

Sort options: `relevance` (default), `citations`, `year`.

### Look up by DOI

```bash
openalex doi 10.1038/s41586-020-2649-2
```

### Look up an author

```bash
openalex author "Walter Munk" --year 2000-2020 --max 10
```

### Explore citations

```bash
# Papers that cite a given work
openalex cited-by W2741809807 --max 15

# Papers referenced by a given work
openalex references W2741809807

# Related works
openalex related W2741809807
```

Work IDs can be OpenAlex IDs (e.g. `W2741809807`) or DOIs.

### Map a research field

```bash
openalex field-map "internal waves" --authors --institutions
```

### Download open-access PDFs

```bash
openalex pdf 10.1038/s41586-020-2649-2 --output ~/Papers/
```

### Literature review

Composes a structured review with seminal works, key developments, and recent frontier papers:

```bash
openalex review "turbulent mixing in the ocean" --year 2000-2024 --depth deep --max 15
```

Depth options: `shallow` (default) or `deep` (chases citations from top seminal works).

## Zotero integration

If a local Zotero database is found, every result is annotated with its Zotero status:

- `[in Zotero as @AuthorYear]` -- in your library with a Better BibTeX cite key
- `[in Zotero]` -- in your library (no cite key found)
- `[not in Zotero]` -- not in your library

This works automatically when `zotero_db` points to a valid Zotero SQLite database. Cite keys are resolved first from Zotero's built-in `citationKey` field, then from the Better BibTeX database if configured.

## Development

### Running tests

```bash
uv run pytest
```

### Linting

```bash
uv run ruff check src/ tests/
```

### Project structure

```
src/openalex_cli/
    cli.py          # Argument parsing and subcommand dispatch
    client.py       # HTTP client with retry and backoff
    config.py       # YAML + env var configuration loading
    formatting.py   # Markdown output formatting
    query.py        # API query building and ID resolution
    zotero_xref.py  # Zotero/BibTeX DOI cross-referencing
tests/
    test_config.py
    test_formatting.py
    test_query.py
    test_zotero_xref.py
```

### Architecture notes

- **`client.py`** wraps `httpx` with automatic retry (exponential backoff on 429/5xx), configurable auth, and a context manager interface.
- **`query.py`** translates CLI arguments into OpenAlex API filters, handles DOI-to-ID resolution, and batches large reference lookups.
- **`config.py`** implements a two-layer config system: the YAML file is parsed once and cached, while environment variables are read fresh on every call. This keeps file I/O minimal without breaking test isolation.
- **`zotero_xref.py`** reads Zotero's SQLite database in read-only mode to cross-reference DOIs without interfering with a running Zotero instance.
