"""Orchestration du compute engine : flux (déjà filtrés as_of) → computed/*.json."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from ..market_hours import PARIS
from ..schemas.common import SourceRef
from ..schemas.computed import (
    COMPUTED_MODELS,
    AtrValue,
    CalendarEventOut,
    CalendarOutput,
    ComputedBase,
    ComputedLevel,
    CorrelationOutput,
    LiquidityOutput,
    OrderflowOutput,
    Profile,
    ProfileOutput,
    RatesOutput,
    SessionsOutput,
    StructureOutput,
    Timeframe,
    VolatilityOutput,
)
from ..schemas.config import ProjectConfig
from ..steward.run import FeedOutcome, _source_ref
from . import correlations, liquidity, orderflow, rates, sessions, structure, volatility
from .bars import complete_only, resample
from .volume_profile import build_profile

TIMEFRAMES: list[Timeframe] = ["1D", "4H", "1H", "15m", "5m"]


def _inputs(feeds: dict[str, FeedOutcome], names: list[str]) -> list[SourceRef]:
    return [_source_ref(feeds[n].result, False) for n in names if n in feeds and feeds[n].result is not None]  # type: ignore[arg-type]


def build_frames(feeds: dict[str, FeedOutcome]) -> dict[str, pd.DataFrame]:
    m5 = feeds["xauusd_bars"].result
    if m5 is None or m5.data.empty:
        raise ValueError("compute : pas de barres 5m")
    h1_res = feeds.get("xauusd_bars_h1")
    h1 = h1_res.result.data if h1_res and h1_res.result is not None and not h1_res.result.data.empty else None
    if h1 is None:  # repli : 1H reconstruit depuis le 5m (historique plus court)
        h1 = resample(m5.data, "1H").rename(columns={"end": "available_at"}).drop(columns=["n_bars", "complete"])
    return {
        "5m": resample(m5.data, "5m"),
        "15m": resample(m5.data, "15m"),
        "1H": resample(h1, "1H"),
        "4H": resample(h1, "4H"),
        "1D": resample(h1, "1D"),
    }


def run_compute(
    cfg: ProjectConfig, as_of: datetime, feeds: dict[str, FeedOutcome], run_id: datetime | None = None
) -> dict[str, ComputedBase]:
    cc = cfg.settings.compute
    run_id = run_id or as_of
    frames = build_frames(feeds)
    done = {tf: complete_only(df) for tf, df in frames.items()}
    bar_inputs = _inputs(feeds, ["xauusd_bars", "xauusd_bars_h1"])
    atr_by_tf = {tf: volatility.atr_wilder(done[tf], cc.atr_period) for tf in TIMEFRAMES}

    # --- sessions et niveaux de référence
    m5_raw = feeds["xauusd_bars"].result.data  # type: ignore[union-attr]
    windows = sessions.compute_windows(m5_raw, as_of, cfg.settings)
    ref_levels = sessions.daily_reference_levels(frames["1D"], as_of)
    sess = SessionsOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok",
        inputs=bar_inputs,
        trading_day=sessions.trading_day(as_of).isoformat(),
        windows=windows,
        lbma_fixings_paris=sessions.lbma_fixings_paris(as_of.astimezone(PARIS).date(), cfg.settings),
        dst_mismatch_us_eu=sessions.dst_mismatch(as_of),
        reference_price=float(done["5m"]["close"].iloc[-1]) if not done["5m"].empty else None,
        reference_time=done["5m"]["end"].iloc[-1].to_pydatetime() if not done["5m"].empty else None,
        levels=sessions.session_levels(windows) + ref_levels,
        method_notes=[
            "Journée de trading 17:00→17:00 New York ; sessions définies dans leur fuseau local",
            "Prix des fixings LBMA : not_found (donnée sous licence) ; seules les heures sont publiées",
        ],
    )

    # --- structure
    tf_structs = []
    st_levels: list[ComputedLevel] = []
    for tf in TIMEFRAMES:
        s, lv = structure.timeframe_structure(tf, done[tf], cc.swing_lookback[tf], cc.structure_history)
        tf_structs.append(s)
        st_levels += lv
    struct = StructureOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok",
        inputs=bar_inputs,
        timeframes=tf_structs,
        trend_conflicts=structure.trend_conflicts(tf_structs),
        levels=st_levels,
        method_notes=[
            f"Fractales n={cc.swing_lookback} ; cassure = clôture au-delà du dernier swing confirmé ; "
            "barres complètes uniquement"
        ],
    )

    # --- liquidité
    ref = {lv.id: lv for lv in ref_levels}
    pdh, pdl = (ref["pdh"].price if "pdh" in ref else None), (ref["pdl"].price if "pdl" in ref else None)
    cands: list[tuple[liquidity.PoolCandidate, str, object]] = []
    for tf in cc.liquidity_timeframes:
        atr = atr_by_tf[tf]
        if atr is None:
            continue
        for p in liquidity.equal_levels(
            done[tf], cc.swing_lookback[tf], cc.eq_tolerance_atr * atr, cc.eq_lookback_bars, tf
        ):
            status, ev = liquidity.evaluate_pool(p, done[tf], cc.sweep_min_penetration_atr * atr, cc.sweep_max_bars, tf)
            cands.append((p, status, ev))
    atr5 = atr_by_tf["5m"] or 0.0
    side_of = {"pdh": "buy_side", "pwh": "buy_side", "pdl": "sell_side", "pwl": "sell_side"}
    src_of = {"pdh": "prev_day_high", "pdl": "prev_day_low", "pwh": "prev_week_high", "pwl": "prev_week_low"}
    for key, side in side_of.items():
        if key in ref:
            p = liquidity.PoolCandidate(
                id=key,
                side=side,
                price=ref[key].price,
                timeframe="1D",
                source=src_of[key],
                touches=1,
                formed_at=ref[key].time,
            )
            status, ev = liquidity.evaluate_pool(
                p, done["5m"], cc.sweep_min_penetration_atr * atr5, cc.sweep_max_bars, "5m"
            )
            cands.append((p, status, ev))
    for w in windows:
        if w.state == "done" and w.high is not None and w.low is not None:
            for side, price, suffix in (("buy_side", w.high, "high"), ("sell_side", w.low, "low")):
                p = liquidity.PoolCandidate(
                    id=f"{w.name}_{suffix}",
                    side=side,
                    price=price,
                    timeframe="5m",
                    source=f"{w.name}_{suffix}",
                    touches=1,
                    formed_at=w.end,
                )
                status, ev = liquidity.evaluate_pool(
                    p, done["5m"], cc.sweep_min_penetration_atr * atr5, cc.sweep_max_bars, "5m"
                )
                cands.append((p, status, ev))
    pools, sweeps, liq_levels = liquidity.to_outputs(cands, pdl, pdh)  # type: ignore[arg-type]
    liq = LiquidityOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok",
        inputs=bar_inputs,
        pools=pools,
        sweeps=sweeps,
        levels=liq_levels,
        method_notes=[
            f"Equal highs/lows : tolérance {cc.eq_tolerance_atr}×ATR, fenêtre {cc.eq_lookback_bars} barres",
            f"Sweep : dépassement > {cc.sweep_min_penetration_atr}×ATR puis clôture de retour "
            f"en ≤ {cc.sweep_max_bars} barres",
        ],
    )

    # --- profils
    m5c = done["5m"]
    days = frames["1D"]
    profiles: list[Profile] = []
    prof_levels: list[ComputedLevel] = []
    spans: list[tuple[str, pd.Timestamp, pd.Timestamp, bool]] = []
    if not days.empty:
        cd = days.loc[days["complete"]]
        if not cd.empty:
            spans.append(("prev_day", cd["time"].iloc[-1], cd["end"].iloc[-1], True))
            last5 = cd.tail(5)
            spans.append(("last_5_days", last5["time"].iloc[0], last5["end"].iloc[-1], True))
        cur = days.loc[~days["complete"]]
        if not cur.empty:
            spans.append(("today_developing", cur["time"].iloc[-1], pd.Timestamp(as_of), False))
    method = "tpo"
    for name, start, end, complete in spans:
        sel = m5c.loc[(m5c["time"] >= start) & (m5c["end"] <= end)]
        res = build_profile(sel, cc.profile_bin_usd, cc.value_area_pct, cc.profile_nodes)
        if res is None:
            continue
        method = res.method
        profiles.append(
            Profile(
                name=name,
                method=res.method,
                start=start.to_pydatetime(),
                end=end.to_pydatetime(),
                complete=complete,
                bin_size=res.bin_size,
                poc=res.poc,
                vah=res.vah,
                val=res.val,
                value_area_pct=cc.value_area_pct,
                hvn=res.hvn,
                lvn=res.lvn,
            )
        )
        t = min(end.to_pydatetime(), as_of)
        prof_levels += [
            ComputedLevel(id=f"poc_{name}", price=res.poc, kind="poc", time=t, label=f"POC {name}"),
            ComputedLevel(id=f"vah_{name}", price=res.vah, kind="vah", time=t, label=f"VAH {name}"),
            ComputedLevel(id=f"val_{name}", price=res.val, kind="val", time=t, label=f"VAL {name}"),
        ]
        prof_levels += [
            ComputedLevel(id=f"hvn_{name}_{i}", price=p, kind="hvn", time=t, label=f"HVN {name}")
            for i, p in enumerate(res.hvn)
        ]
        prof_levels += [
            ComputedLevel(id=f"lvn_{name}_{i}", price=p, kind="lvn", time=t, label=f"LVN {name}")
            for i, p in enumerate(res.lvn)
        ]
    prof = ProfileOutput(
        run_id=run_id,
        as_of=as_of,
        status="degraded" if method == "tpo" else "ok",
        inputs=bar_inputs,
        profiles=profiles,
        levels=prof_levels,
        method_notes=[
            "TPO (temps passé par prix) : la source ne fournit pas de volume"
            if method == "tpo"
            else "Profil pondéré par le volume de ticks (proxy)",
            f"Cases de {cc.profile_bin_usd} $ ; zone de valeur {cc.value_area_pct} % ; prix = centre des cases",
        ],
    )

    # --- order flow (proxy)
    if orderflow.has_volume(m5c):
        today = m5c.loc[m5c["time"] >= spans[-1][1]] if spans else m5c
        c = orderflow.cvd(today)
        of = OrderflowOutput(
            run_id=run_id,
            as_of=as_of,
            status="ok",
            inputs=bar_inputs,
            method="delta barre = tick_volume × signe(close−open) ; CVD cumulé sur la journée",
            cvd_last=float(c.iloc[-1]) if len(c) else None,
            cvd_change_session=float(c.iloc[-1] - c.iloc[0]) if len(c) else None,
            divergences=orderflow.divergences(today, cc.swing_lookback["5m"]) if len(today) else [],
            needed_for_confirmation=orderflow.NEEDED_FOR_CONFIRMATION,
        )
    else:
        of = OrderflowOutput(
            run_id=run_id,
            as_of=as_of,
            status="not_available",
            inputs=bar_inputs,
            method="aucune donnée de volume dans la source de prix",
            needed_for_confirmation=orderflow.NEEDED_FOR_CONFIRMATION,
            method_notes=["CVD non calculable : la source de prix ne fournit ni volume ni ticks"],
        )

    # --- volatilité
    today_bar = frames["1D"].loc[~frames["1D"]["complete"]]
    vol = VolatilityOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok",
        inputs=bar_inputs,
        atr=[AtrValue(timeframe=tf, period=cc.atr_period, value=v) for tf, v in atr_by_tf.items() if v],
        adr_20=volatility.adr(done["1D"], 20),
        today_range=float(today_bar["high"].iloc[-1] - today_bar["low"].iloc[-1]) if not today_bar.empty else None,
        session_ranges=volatility.session_range_stats(complete_only(frames["1H"]), as_of, cfg.settings),
        method_notes=[
            f"ATR de Wilder {cc.atr_period} ; ranges de session à partir des barres 1H (bornes arrondies à l'heure)"
        ],
    )

    # --- corrélations
    fred = feeds.get("us_rates")
    corrs = []
    if fred and fred.result is not None and not fred.result.data.empty:
        xr = correlations.daily_returns(done["1D"])
        for series, expected in correlations.PAIRS.items():
            rc = correlations.rate_changes(fred.result.data, series)
            for window in cc.corr_windows_days:
                corrs.append(correlations.correlation(xr, rc, window, expected, cc.corr_weak_abs, f"XAU vs {series}"))
    corr = CorrelationOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok" if corrs and any(c.pearson is not None for c in corrs) else "not_available",
        inputs=bar_inputs + _inputs(feeds, ["us_rates"]),
        correlations=corrs,
        method_notes=[
            "Pearson : rendements journaliers XAU vs variations journalières des taux (points de %)",
            "Journées XAU 17:00 NY alignées sur la date FRED",
        ],
    )
    # --- séries journalières (taux, GVZ)
    frames_fred = [f.result.data for k in ("us_rates", "gold_drivers") if (f := feeds.get(k)) and f.result is not None]
    fred_all = pd.concat(frames_fred, ignore_index=True) if frames_fred else pd.DataFrame()
    rt = RatesOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok" if not fred_all.empty else "not_available",
        inputs=_inputs(feeds, ["us_rates", "gold_drivers"]),
        series=rates.series_stats(fred_all) if not fred_all.empty else [],
        method_notes=[
            "Variations sur 1, 5 et 20 observations ; taux en points de base",
            "Valeurs FRED disponibles à as_of uniquement",
        ],
    )

    # --- calendrier (+ blackout depuis risk.yaml)
    cal = feeds.get("economic_calendar")
    events: list[CalendarEventOut] = []
    horizon = pd.Timestamp(as_of) + pd.Timedelta(hours=48)
    if cal and cal.result is not None and not cal.result.data.empty:
        bo = cfg.risk.news_blackout
        for _, e in cal.result.data.iterrows():
            t = pd.Timestamp(e["time"])
            if not (pd.Timestamp(as_of) - pd.Timedelta(hours=2) <= t <= horizon):
                continue
            win = {1: bo.tier1, 2: bo.tier2}.get(int(e["tier"]))
            events.append(
                CalendarEventOut(
                    name=str(e["name"]),
                    country=str(e["country"]),
                    tier=int(e["tier"]),  # type: ignore[arg-type]
                    time_utc=t.to_pydatetime(),
                    time_paris=t.tz_convert(PARIS).strftime("%Y-%m-%d %H:%M"),
                    reference_period=e["reference_period"] if isinstance(e["reference_period"], str) else None,
                    official_source=str(e["official_source"]),
                    blackout_start=(t - pd.Timedelta(minutes=win.before_min)).to_pydatetime() if win else None,
                    blackout_end=(t + pd.Timedelta(minutes=win.after_min)).to_pydatetime() if win else None,
                    consensus=dict(e["consensus"]),
                    previous=dict(e["previous"]),
                )
            )
    calo = CalendarOutput(
        run_id=run_id,
        as_of=as_of,
        status="ok" if cal and cal.result is not None and cal.result.meta.status == "ok" else "not_available",
        inputs=_inputs(feeds, ["economic_calendar"]),
        horizon_hours=48,
        events=events,
        method_notes=[
            "Heures : calendriers officiels saisis dans config/calendar_manual.yaml",
            "Blackout = risk.yaml (rang 1 et 2)",
        ],
    )
    return {m.module: m for m in (struct, liq, prof, of, vol, sess, corr, rt, calo)}


def write_computed(outputs: dict[str, ComputedBase], as_of: datetime, runs_dir: Path | str = "runs") -> Path:
    d = Path(runs_dir) / as_of.astimezone(PARIS).date().isoformat() / "computed"
    d.mkdir(parents=True, exist_ok=True)
    for name, model in outputs.items():
        (d / f"{name}.json").write_text(model.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return d


def load_levels(computed_dir: Path | str) -> list[ComputedLevel]:
    """Tous les niveaux publiés dans computed/*.json (sert à vérifier les prix du plan)."""
    out: list[ComputedLevel] = []
    for p in sorted(Path(computed_dir).glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        model = COMPUTED_MODELS[raw["module"]].model_validate(raw)
        out += model.levels
    return out
