"""Règle 1 : aucun code d'exécution d'ordre dans le dépôt."""

from __future__ import annotations

import re

from .conftest import ROOT

FORBIDDEN = re.compile(
    r"place_order|order_send|submit_order|create_order|send_order|market_order|limit_order"
    r"|mt5\.order|/v3/accounts|/orders|/trades|/positions",
    re.IGNORECASE,
)


def test_no_order_execution_code() -> None:
    offenders = []
    for path in (ROOT / "gold_daytrader").rglob("*.py"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
    assert not offenders, "Code d'exécution d'ordre interdit :\n" + "\n".join(offenders)


def test_no_obvious_secrets_committed() -> None:
    pattern = re.compile(r"(api[_-]?key|token|secret)\s*[:=]\s*['\"]?[A-Za-z0-9]{16,}", re.IGNORECASE)
    for sub in ("config", "gold_daytrader"):
        for path in (ROOT / sub).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".yaml", ".yml", ".json"}:
                assert not pattern.search(path.read_text(encoding="utf-8")), path
