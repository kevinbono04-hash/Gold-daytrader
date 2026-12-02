"""Accès HTTP minimal (stdlib). Les tests injectent un faux `Fetcher` : aucun test ne touche le réseau."""

from __future__ import annotations

import urllib.request
from collections.abc import Callable, Mapping

Fetcher = Callable[[str, Mapping[str, str]], bytes]

USER_AGENT = "gold-daytrader/0.1 (read-only data client)"


def http_get(url: str, headers: Mapping[str, str]) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers}, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        body: bytes = resp.read()
        return body
