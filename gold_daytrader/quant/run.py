"""Backtest des setups : réglage de référence + grille de sensibilité + hors échantillon."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pydantic import Field

from ..schemas.backtest import BacktestReport, GridPoint, PeriodStat, SetupResult
from ..schemas.common import StrictModel
from ..schemas.config import Settings
from .market import Market, load_market
from .setups import detect
from .sim import Trade, run_sequential
from .stats import bootstrap_mean_ci, max_drawdown, profit_factor, wilson


class CommonParams(StrictModel):
    atr_period: int = Field(ge=1)
    swing_n: int = Field(ge=1)
    slippage_points: float = Field(ge=0)
    spread_assumption_points: float = Field(ge=0)
    max_hold_bars: int = Field(ge=1)
    significance_ci: float = Field(gt=0, lt=1)
    bootstrap_samples: int = Field(ge=100)
    oos_months: int = Field(ge=0)


class SetupDef(StrictModel):
    enabled: bool = True
    params: dict[str, float]
    grid: dict[str, list[float]] = Field(default_factory=dict)


class SetupsConfig(StrictModel):
    common: CommonParams
    setups: dict[str, SetupDef]


def load_setups(path: Path | str = "config/setups.yaml") -> SetupsConfig:
    return SetupsConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def _period(r: np.ndarray) -> PeriodStat:
    return PeriodStat(n=len(r), mean_r=round(float(r.mean()), 4) if len(r) else None)


def trades_for(
    name: str, params: dict[str, float], mk: Market, cfg: SetupsConfig, settings: Settings, tick: float
) -> list[Trade]:
    c = cfg.common
    sig = detect(name, mk, params, c.swing_n, settings)
    return run_sequential(sig, mk.m5, c.max_hold_bars, c.slippage_points * tick, c.spread_assumption_points * tick)


def summarize(
    name: str, params: dict[str, float], trades: list[Trade], oos_start: pd.Timestamp, cfg: SetupsConfig, min_n: int
) -> SetupResult:
    r = np.array([t.r for t in trades], dtype=float)
    times = pd.DatetimeIndex([t.entry_time for t in trades])
    months: dict[str, PeriodStat] = {}
    if len(r):
        for m in sorted(set(times.strftime("%Y-%m"))):
            months[m] = _period(r[times.strftime("%Y-%m") == m])
    ins = r[times < oos_start] if len(r) else r
    oos = r[times >= oos_start] if len(r) else r
    ci = bootstrap_mean_ci(r, cfg.common.bootstrap_samples, cfg.common.significance_ci)
    wins = int((r > 0).sum())
    significant = bool(len(r) >= min_n and ci is not None and (ci[0] > 0 or ci[1] < 0))
    if not len(r):
        verdict = "pas de résultat"
    elif not significant:
        verdict = "non significatif"
    else:
        verdict = "significatif positif" if ci and ci[0] > 0 else "significatif négatif"
    return SetupResult(
        name=name,
        params=params,
        n=len(r),
        win_rate=round(wins / len(r), 4) if len(r) else None,
        win_rate_ci=wilson(wins, len(r)),
        mean_r=round(float(r.mean()), 4) if len(r) else None,
        mean_r_ci=ci,
        total_r=round(float(r.sum()), 4),
        max_drawdown_r=max_drawdown(r),
        profit_factor=profit_factor(r) if len(r) else None,
        longs=sum(1 for t in trades if t.signal.direction == 1),
        shorts=sum(1 for t in trades if t.signal.direction == -1),
        monthly=months,
        in_sample=_period(ins),
        out_of_sample=_period(oos),
        significant=significant,
        fragile=False,
        verdict=verdict,  # type: ignore[arg-type]
    )


def run_backtest(
    bars: pd.DataFrame, cfg: SetupsConfig, settings: Settings, tick: float, source: str, only: list[str] | None = None
) -> BacktestReport:
    mk = load_market(bars, cfg.common.atr_period)
    start, end = mk.m5["time"].iloc[0], mk.m5["end"].iloc[-1]
    oos_start = end - pd.DateOffset(months=cfg.common.oos_months)
    min_n = settings.quant.min_occurrences_significant
    results: list[SetupResult] = []
    for name, sd in cfg.setups.items():
        if not sd.enabled or (only and name not in only):
            continue
        base = summarize(name, sd.params, trades_for(name, sd.params, mk, cfg, settings, tick), oos_start, cfg, min_n)
        grid: list[GridPoint] = []
        keys = list(sd.grid)
        for combo in itertools.product(*(sd.grid[k] for k in keys)):
            params = {**sd.params, **dict(zip(keys, combo, strict=True))}
            tr = trades_for(name, params, mk, cfg, settings, tick)
            r = np.array([t.r for t in tr])
            grid.append(
                GridPoint(
                    params={k: params[k] for k in keys}, n=len(r), mean_r=round(float(r.mean()), 4) if len(r) else None
                )
            )
        valued = [g for g in grid if g.mean_r is not None]
        share = round(sum(1 for g in valued if g.mean_r and g.mean_r > 0) / len(valued), 4) if valued else None
        base = base.model_copy(
            update={"grid": grid, "share_grid_positive": share, "fragile": share is None or share < 0.6}
        )
        results.append(base)
    return BacktestReport(
        generated_at=datetime.now(UTC),
        data_source=source,
        period_start=start.to_pydatetime(),
        period_end=end.to_pydatetime(),
        oos_start=oos_start.to_pydatetime(),
        bars_5m=len(mk.m5),
        assumptions=[
            f"Entrée à la clôture de la barre de déclenchement, glissement {cfg.common.slippage_points:.0f} points à l'entrée et à la sortie",
            f"Spread supposé {cfg.common.spread_assumption_points:.0f} points par aller-retour (HYPOTHÈSE : pas de bid/ask dans la source)",
            "Stop prioritaire si stop et objectif sont touchés dans la même barre 5m",
            f"Sortie forcée après {cfg.common.max_hold_bars} barres 5m ou avant un week-end",
            "Prix Twelve Data (agrégat OTC), pas ceux du broker de l'utilisateur",
        ],
        min_occurrences_significant=min_n,
        setups=results,
    )


def to_markdown(rep: BacktestReport) -> str:
    out = [
        "# Backtest des setups XAU/USD",
        "",
        f"Période : {rep.period_start:%d/%m/%Y} → {rep.period_end:%d/%m/%Y} ({rep.bars_5m} barres 5m) ; hors échantillon depuis le {rep.oos_start:%d/%m/%Y}.",
        f"Source : {rep.data_source}. Seuil de significativité : {rep.min_occurrences_significant} trades et IC 95 % du R moyen excluant 0.",
        "",
        "| Setup | Trades | Gain % (IC 95 %) | R moyen (IC 95 %) | Total R | DD max R | Hors échantillon | Grille positive | Verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in rep.setups:
        wr = (
            f"{100 * s.win_rate:.0f} % ({100 * s.win_rate_ci[0]:.0f}–{100 * s.win_rate_ci[1]:.0f})"
            if s.win_rate is not None and s.win_rate_ci
            else "—"
        )
        mr = (
            f"{s.mean_r:+.2f} ({s.mean_r_ci[0]:+.2f} ; {s.mean_r_ci[1]:+.2f})"
            if s.mean_r is not None and s.mean_r_ci
            else "—"
        )
        oos = (
            f"{s.out_of_sample.n} tr., {s.out_of_sample.mean_r:+.2f} R"
            if s.out_of_sample.mean_r is not None
            else f"{s.out_of_sample.n} tr."
        )
        grid = f"{100 * s.share_grid_positive:.0f} %" if s.share_grid_positive is not None else "—"
        verdict = s.verdict + (" — FRAGILE" if s.fragile else "")
        out.append(
            f"| {s.name} | {s.n} | {wr} | {mr} | {s.total_r:+.1f} | {s.max_drawdown_r:.1f} | {oos} | {grid} | {verdict} |"
        )
    out += ["", "## Hypothèses", ""] + [f"- {a}" for a in rep.assumptions]
    for s in rep.setups:
        out += [
            "",
            f"## {s.name}",
            "",
            f"Paramètres de référence : {s.params}",
            "",
            "R moyen par mois : "
            + " · ".join(f"{m} {p.mean_r:+.2f} ({p.n})" for m, p in s.monthly.items() if p.mean_r is not None),
        ]
    return "\n".join(out) + "\n"
