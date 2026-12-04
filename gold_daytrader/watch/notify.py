"""Notifications ntfy (informatives, jamais un ordre). Sujet secret : variable d'environnement NTFY_TOPIC."""

from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
LABEL = {
    "zone_atteinte": "Zone atteinte", "entree_anticipee_possible": "Entrée ANTICIPÉE possible",
    "declencheur_observe": "Déclencheur observé", "confirmation": "Confirmation obtenue",
    "entree_confirmee": "ENTRÉE CONFIRMÉE", "entree_confirmee_non_exploitable": "Confirmation après TP1 (non exploitable)",
    "invalide": "Invalidé", "tp1": "TP1 atteint", "tp2": "TP2 atteint", "tp3": "TP3 atteint",
    "stop_atteint": "Stop atteint", "expire": "Expiré", "donnees_perimees": "Données périmées",
    "donnees_retablies": "Données rétablies", "macro": "Publication macro",
}  # fmt: skip
URGENT = {"entree_confirmee", "stop_atteint", "donnees_perimees", "macro"}
Sender = Callable[[str, bytes, dict[str, str]], None]


def http_sender(url: str, body: bytes, headers: dict[str, str]) -> None:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10):
        pass


def message(scenario: str, kind: str, price: float | None, time: datetime, status: str, source: str) -> tuple[str, str]:
    title = f"XAUUSD {scenario} : {LABEL.get(kind, kind)}"
    body = (
        f"{LABEL.get(kind, kind)}" + (f" à {price:.2f}" if price is not None else "")
        + f" · {time.astimezone(PARIS):%H:%M} Paris · statut {status} · source {source}. Information, pas un ordre."
    )  # fmt: skip
    return title, body


class Notifier:
    def __init__(self, topic: str | None = None, sender: Sender = http_sender, server: str = "https://ntfy.sh"):
        self.topic = topic if topic is not None else os.environ.get("NTFY_TOPIC")
        self.sender, self.server = sender, server

    def send(self, title: str, body: str, kind: str) -> bool:
        if not self.topic:
            return False
        # publication JSON : titres et accents en UTF-8 (les en-têtes HTTP ne le permettent pas)
        payload = {"topic": self.topic, "title": title, "message": body, "priority": 4 if kind in URGENT else 3}
        try:
            self.sender(self.server, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
        except OSError:
            return False  # une notification perdue ne bloque jamais le suivi
        return True
