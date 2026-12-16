"""Shared HTTP session with retries for the BCB public APIs."""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "focus-vs-realidade/0.1 (portfolio project; github.com/tiagogregorio)"


def build_session(total_retries: int = 5, backoff: float = 1.0) -> requests.Session:
    """Return a session that retries transient failures (429/5xx) with exponential backoff."""
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session
