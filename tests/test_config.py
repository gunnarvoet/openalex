"""Tests for openalex_cli.config."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from openalex_cli.config import _load_yaml, get_config


@pytest.fixture(autouse=True)
def _clear_yaml_cache():
    """Clear the YAML cache before each test."""
    _load_yaml.cache_clear()
    yield
    _load_yaml.cache_clear()


# -- Resolution order: env > yaml > default --------------------------------


def test_default_values_when_no_config(monkeypatch, tmp_path):
    """With no config file and no env vars, path defaults are used."""
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    monkeypatch.delenv("OPENALEX_MAILTO", raising=False)
    monkeypatch.delenv("ZOTERO_DB", raising=False)
    monkeypatch.delenv("BIBTEX_DB", raising=False)
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", tmp_path / "nope.yml")

    cfg = get_config()

    assert cfg["api_key"] is None
    assert cfg["mailto"] is None
    assert cfg["zotero_db"] == str(Path.home() / "Zotero" / "zotero.sqlite")
    assert cfg["bibtex_db"] == str(Path.home() / "Zotero" / "better-bibtex-search.sqlite")


def test_yaml_values_override_defaults(monkeypatch, tmp_path):
    """YAML config values take precedence over built-in defaults."""
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    monkeypatch.delenv("OPENALEX_MAILTO", raising=False)
    monkeypatch.delenv("ZOTERO_DB", raising=False)
    monkeypatch.delenv("BIBTEX_DB", raising=False)

    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.dump({
            "api_key": "yaml-key",
            "mailto": "yaml@example.com",
            "zotero_db": "/custom/zotero.sqlite",
            "bibtex_db": "/custom/bibtex.sqlite",
        })
    )
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)

    cfg = get_config()

    assert cfg["api_key"] == "yaml-key"
    assert cfg["mailto"] == "yaml@example.com"
    assert cfg["zotero_db"] == "/custom/zotero.sqlite"
    assert cfg["bibtex_db"] == "/custom/bibtex.sqlite"


def test_env_vars_override_yaml(monkeypatch, tmp_path):
    """Environment variables take precedence over YAML values."""
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.dump({
            "api_key": "yaml-key",
            "mailto": "yaml@example.com",
            "zotero_db": "/yaml/zotero.sqlite",
            "bibtex_db": "/yaml/bibtex.sqlite",
        })
    )
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)
    monkeypatch.setenv("OPENALEX_API_KEY", "env-key")
    monkeypatch.setenv("OPENALEX_MAILTO", "env@example.com")
    monkeypatch.setenv("ZOTERO_DB", "/env/zotero.sqlite")
    monkeypatch.setenv("BIBTEX_DB", "/env/bibtex.sqlite")

    cfg = get_config()

    assert cfg["api_key"] == "env-key"
    assert cfg["mailto"] == "env@example.com"
    assert cfg["zotero_db"] == "/env/zotero.sqlite"
    assert cfg["bibtex_db"] == "/env/bibtex.sqlite"


# -- Tilde expansion -------------------------------------------------------


def test_tilde_expansion_in_yaml_paths(monkeypatch, tmp_path):
    """Tilde in YAML path values is expanded to the home directory."""
    monkeypatch.delenv("ZOTERO_DB", raising=False)
    monkeypatch.delenv("BIBTEX_DB", raising=False)

    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.dump({
            "zotero_db": "~/my-zotero/zotero.sqlite",
            "bibtex_db": "~/my-zotero/bibtex.sqlite",
        })
    )
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)

    cfg = get_config()

    assert cfg["zotero_db"] == str(Path.home() / "my-zotero" / "zotero.sqlite")
    assert cfg["bibtex_db"] == str(Path.home() / "my-zotero" / "bibtex.sqlite")


# -- Missing / malformed config file ----------------------------------------


def test_missing_config_file_returns_empty_dict(monkeypatch, tmp_path):
    """_load_yaml returns empty dict when config file does not exist."""
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", tmp_path / "nope.yml")

    assert _load_yaml() == {}


def test_malformed_yaml_returns_empty_dict(monkeypatch, tmp_path):
    """_load_yaml returns empty dict when YAML is invalid."""
    config_file = tmp_path / "config.yml"
    config_file.write_text(": : : not valid yaml [[[")
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)

    assert _load_yaml() == {}


def test_yaml_with_non_dict_returns_empty_dict(monkeypatch, tmp_path):
    """_load_yaml returns empty dict when YAML parses to a non-dict (e.g. list)."""
    config_file = tmp_path / "config.yml"
    config_file.write_text("- item1\n- item2\n")
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)

    assert _load_yaml() == {}


# -- Partial config ---------------------------------------------------------


def test_partial_yaml_uses_defaults_for_missing_keys(monkeypatch, tmp_path):
    """Keys not in YAML fall back to defaults."""
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    monkeypatch.delenv("OPENALEX_MAILTO", raising=False)
    monkeypatch.delenv("ZOTERO_DB", raising=False)
    monkeypatch.delenv("BIBTEX_DB", raising=False)

    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.dump({"mailto": "partial@example.com"}))
    monkeypatch.setattr("openalex_cli.config.CONFIG_PATH", config_file)

    cfg = get_config()

    assert cfg["api_key"] is None
    assert cfg["mailto"] == "partial@example.com"
    assert cfg["zotero_db"] == str(Path.home() / "Zotero" / "zotero.sqlite")
