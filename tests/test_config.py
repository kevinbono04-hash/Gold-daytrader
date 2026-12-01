from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from gold_daytrader.schemas import load_config

from .conftest import ROOT

CONFIG = ROOT / "config"


def test_repo_config_loads() -> None:
    cfg = load_config(CONFIG)
    assert cfg.settings.display_timezone == "Europe/Paris"
    assert cfg.risk.risk_per_trade_pct == 2.0
    assert cfg.risk.min_reward_risk == 1.5
    assert {a.name for a in cfg.settings.agents} == {
        "macro-event-risk",
        "gold-drivers",
        "market-structure",
        "order-flow",
        "contrarian",
    }
    assert cfg.sources.feeds["xauusd_bars"][0].proxy_volume is True


def test_no_secret_values_in_sources() -> None:
    cfg = load_config(CONFIG)
    for entries in cfg.sources.feeds.values():
        for e in entries:
            assert e.api_key_env is None or e.api_key_env.isupper()


def _broken_copy(tmp_path: Path, file: str, patch: dict[str, object]) -> Path:
    d = tmp_path / "config"
    shutil.copytree(CONFIG, d)
    data = yaml.safe_load((d / file).read_text(encoding="utf-8"))
    data.update(patch)
    (d / file).write_text(yaml.safe_dump(data), encoding="utf-8")
    return d


@pytest.mark.parametrize(
    ("file", "patch"),
    [
        ("settings.yaml", {"display_timezone": "Europe/Pariss"}),
        ("risk.yaml", {"max_daily_loss_pct": 1.0}),
        ("risk.yaml", {"unknown_key": 1}),
        (
            "sources.yaml",
            {
                "feeds": {
                    "x": [
                        {"adapter": "csv", "provider": "a", "priority": 1},
                        {"adapter": "csv", "provider": "b", "priority": 1},
                    ]
                }
            },
        ),
    ],
)
def test_invalid_config_rejected(tmp_path: Path, file: str, patch: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        load_config(_broken_copy(tmp_path, file, patch))
