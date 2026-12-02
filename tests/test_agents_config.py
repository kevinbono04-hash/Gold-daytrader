"""Modularité : chaque agent actif a son fichier ; chaque commande existe ; frontmatter minimal."""

from __future__ import annotations

import re

import pytest

from gold_daytrader.schemas import load_config

from .conftest import ROOT

AGENTS_DIR = ROOT / ".claude" / "agents"
ALLOWED_TOOLS = {
    "macro-event-risk": {"Read", "Write", "WebSearch", "WebFetch"},
    "gold-drivers": {"Read", "Write", "WebSearch", "WebFetch"},
    "market-structure": {"Read", "Write"},
    "order-flow": {"Read", "Write"},
    "contrarian": {"Read", "Write"},
}


def _frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "frontmatter manquant"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


@pytest.mark.parametrize("agent", [a.name for a in load_config(ROOT / "config").settings.agents if a.enabled])
def test_enabled_agent_has_file_with_minimal_tools(agent: str) -> None:
    fm = _frontmatter((AGENTS_DIR / f"{agent}.md").read_text(encoding="utf-8"))
    assert fm["name"] == agent
    tools = {t.strip() for t in fm["tools"].split(",")}
    assert "Bash" not in tools and "Agent" not in tools  # un sous-agent ne lance ni commande ni sous-agent
    assert tools <= ALLOWED_TOOLS.get(agent, {"Read", "Write"})


def test_agents_reference_common_rules() -> None:
    for p in AGENTS_DIR.glob("*.md"):
        if not p.name.startswith("_"):
            assert "_regles_communes.md" in p.read_text(encoding="utf-8"), p.name


@pytest.mark.parametrize("cmd", ["plan-du-jour", "maj-intraday", "journal-du-soir"])
def test_commands_exist(cmd: str) -> None:
    assert (ROOT / ".claude" / "commands" / f"{cmd}.md").exists()
