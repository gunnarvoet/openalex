"""Configuration loading from YAML file with environment variable overrides."""

from __future__ import annotations

import functools
import os
from pathlib import Path
from typing import Any, TypedDict

import yaml


class Config(TypedDict):
    """Resolved configuration values."""

    api_key: str | None
    mailto: str | None
    zotero_db: str
    bibtex_db: str

CONFIG_PATH = Path.home() / ".config" / "openalex" / "config.yml"

_DEFAULTS: dict[str, str | None] = {
    "api_key": None,
    "mailto": None,
    "zotero_db": str(Path.home() / "Zotero" / "zotero.sqlite"),
    "bibtex_db": str(Path.home() / "Zotero" / "better-bibtex-search.sqlite"),
}

_ENV_MAP: dict[str, str] = {
    "api_key": "OPENALEX_API_KEY",
    "mailto": "OPENALEX_MAILTO",
    "zotero_db": "ZOTERO_DB",
    "bibtex_db": "BIBTEX_DB",
}

@functools.lru_cache(maxsize=1)
def _load_yaml() -> dict[str, Any]:
    """Read and parse the YAML config file.

    Cached so the file is only read once per process. Returns an empty dict
    if the file does not exist or cannot be parsed.

    Returns
    -------
    dict[str, Any]
        Raw key-value pairs from the config file.
    """
    if not CONFIG_PATH.exists():
        return {}
    try:
        with open(CONFIG_PATH) as fh:
            data = yaml.safe_load(fh)
        return data if isinstance(data, dict) else {}
    except (yaml.YAMLError, OSError):
        return {}


def get_config() -> Config:
    """Return resolved configuration values.

    Resolution order (highest to lowest priority):

    1. Environment variables (``OPENALEX_API_KEY``, ``OPENALEX_MAILTO``,
       ``ZOTERO_DB``, ``BIBTEX_DB``)
    2. YAML config file (``~/.config/openalex/config.yml``)
    3. Built-in defaults (paths only; ``api_key`` and ``mailto`` default to
       ``None``)

    The YAML file is cached after the first read, but environment variables
    are always checked fresh so that :func:`monkeypatch.setenv` works in
    tests.

    Returns
    -------
    Config
        Resolved configuration with keys ``api_key``, ``mailto``,
        ``zotero_db``, ``bibtex_db``.
    """
    yaml_data = _load_yaml()

    def _resolve(key: str) -> str | None:
        env_val = os.environ.get(_ENV_MAP[key])
        if env_val is not None:
            return env_val
        if key in yaml_data and yaml_data[key] is not None:
            return str(yaml_data[key])
        return _DEFAULTS[key]

    def _resolve_path(key: str) -> str:
        value = _resolve(key)
        assert value is not None  # path keys always have defaults
        return str(Path(value).expanduser())

    return Config(
        api_key=_resolve("api_key"),
        mailto=_resolve("mailto"),
        zotero_db=_resolve_path("zotero_db"),
        bibtex_db=_resolve_path("bibtex_db"),
    )
