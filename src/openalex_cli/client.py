"""OpenAlex HTTP client with retry and backoff."""

from __future__ import annotations

import time
from types import TracebackType
from typing import Any

import httpx

from openalex_cli.config import get_config

BASE_URL = "https://api.openalex.org"
USER_AGENT = "openalex-cli/0.1.0 (https://github.com/openalex-cli)"
TIMEOUT = 30.0
MAX_RETRIES = 3
RETRY_STATUSES = {429, 500, 502, 503, 504}


class OpenAlexError(Exception):
    """Raised when an OpenAlex API request fails.

    Parameters
    ----------
    message : str
        Human-readable error description.
    """


class OpenAlexClient:
    """HTTP client for the OpenAlex API.

    Parameters
    ----------
    api_key : str or None, optional
        OpenAlex API key. If None, falls back to the ``OPENALEX_API_KEY``
        environment variable or the ``api_key`` field in
        ``~/.config/openalex/config.yml``. If no key is configured, the
        ``mailto`` parameter is used for polite-pool access.

    Examples
    --------
    >>> with OpenAlexClient() as client:
    ...     data = client.get("/works/W2741809807")
    """

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or get_config()["api_key"]
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )

    # ------------------------------------------------------------------
    # Context manager support
    # ------------------------------------------------------------------

    def __enter__(self) -> OpenAlexClient:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: TracebackType | None,
    ) -> None:
        self._client.close()

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _auth_params(self) -> dict[str, str]:
        """Return authentication query parameters.

        Returns
        -------
        dict[str, str]
            Either ``{"api_key": ...}`` or ``{"mailto": "user@example.com"}``.
        """
        if self._api_key:
            return {"api_key": self._api_key}
        mailto = get_config()["mailto"]
        if mailto:
            return {"mailto": mailto}
        return {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Make a GET request to the OpenAlex API.

        Parameters
        ----------
        endpoint : str
            API endpoint path, e.g. ``"/works/W2741809807"``.
        params : dict or None, optional
            Additional query parameters to include in the request.

        Returns
        -------
        dict
            Parsed JSON response body.

        Raises
        ------
        OpenAlexError
            On 404, non-retryable HTTP errors, or after exhausting retries.
        """
        merged: dict[str, Any] = {**(params or {}), **self._auth_params()}

        for attempt in range(MAX_RETRIES + 1):
            response = self._client.get(endpoint, params=merged)

            if response.status_code == 200:
                return response.json()

            if response.status_code == 404:
                raise OpenAlexError(f"Not found: {endpoint}")

            if response.status_code in RETRY_STATUSES and attempt < MAX_RETRIES:
                wait = 2**attempt  # 1s, 2s, 4s
                time.sleep(wait)
                continue

            # Non-retryable error or retries exhausted on a retriable status
            if response.status_code in RETRY_STATUSES:
                raise OpenAlexError(f"Request failed after retries: {endpoint}")

            raise OpenAlexError(f"HTTP {response.status_code} for {endpoint}: {response.text}")

        # Should be unreachable, but satisfies type checkers
        raise OpenAlexError(f"Request failed after retries: {endpoint}")
