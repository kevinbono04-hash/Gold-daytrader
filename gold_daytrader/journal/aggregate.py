"""Évaluation agrégée de plusieurs journées (calibration, invalidations, abstentions)."""

from __future__ import annotations

from collections import Counter

import numpy as np

from ..schemas.journal import CalibrationBucket, Evaluation, JournalEntry

BUCKETS = [(0, 40), (40, 55), (55, 70), (70, 101)]


def evaluate(entries: list[JournalEntry]) -> Evaluation:
    entries = sorted(entries, key=lambda e: e.as_of)
    scored = [e for e in entries if e.brier is not None]
    brier = round(float(np.mean([e.brier for e in scored])), 4) if scored else None
    ref50 = 0.25 if scored else None  # (0,5 − issue)² = 0,25 quelle que soit l'issue
    calib: list[CalibrationBucket] = []
    for lo, hi in BUCKETS:
        sub = [e for e in scored if lo <= e.confidence_pct < hi]
        calib.append(
            CalibrationBucket(
                bucket=f"{lo}–{min(hi, 100)} %",
                n=len(sub),
                mean_confidence=round(float(np.mean([e.confidence_pct for e in sub])), 1) if sub else None,
                hit_rate=round(sum(1 for e in sub if e.bias_outcome == "juste") / len(sub), 3) if sub else None,
            )
        )
    scen = [s for e in entries for s in e.scenarios]
    oc = Counter(s.outcome for s in scen)
    resolved = oc["invalidé"] + oc["objectif atteint"]
    hyp = [s.hypothetical_r for s in scen if s.hypothetical_r is not None]
    abst = [e for e in entries if e.abstention]
    other = [e for e in entries if not e.abstention]

    def mean_range(es: list[JournalEntry]) -> float | None:
        v = [e.range_after_atr_1d for e in es if e.range_after_atr_1d is not None]
        return round(float(np.mean(v)), 3) if v else None

    by_verdict: dict[str, dict[str, int]] = {}
    for s in scen:
        by_verdict.setdefault(s.risk_verdict or "non évalué", {}).setdefault(s.outcome, 0)
        by_verdict[s.risk_verdict or "non évalué"][s.outcome] += 1
    return Evaluation(
        days=len(entries),
        period=(entries[0].as_of.date().isoformat(), entries[-1].as_of.date().isoformat()) if entries else ("", ""),
        bias_counts=dict(Counter(e.bias for e in entries)),
        directional_days=len(scored),
        brier_mean=brier,
        brier_reference_50=ref50,
        calibration=calib,
        scenario_outcomes={str(k): int(v) for k, v in oc.items()},
        invalidation_rate=round(oc["invalidé"] / resolved, 3) if resolved else None,
        target_rate=round(oc["objectif atteint"] / resolved, 3) if resolved else None,
        hypothetical_r_total=round(float(sum(hyp)), 3),
        hypothetical_r_mean=round(float(np.mean(hyp)), 3) if hyp else None,
        abstention_days=len(abst),
        range_atr_abstention=mean_range(abst),
        range_atr_other=mean_range(other),
        risk_verdict_outcomes=by_verdict,
        notes=[
            "Brier : 0 = parfait, 0,25 = prévision à 50 % ; plus bas = mieux. Jours 'undecided' exclus du Brier.",
            "Scénarios : zone touchée puis 1er atteint entre invalidation et objectif 1 (déclencheurs textuels non évalués).",
            f"Échantillon de {len(entries)} jours : indicatif, pas statistiquement concluant.",
        ],
    )


def to_markdown(ev: Evaluation) -> str:
    out = [
        "# Évaluation du système (rejeu)",
        "",
        f"Période {ev.period[0]} → {ev.period[1]} — {ev.days} jours. Biais : "
        + ", ".join(f"{k} {v}" for k, v in ev.bias_counts.items()),
        "",
        "## Calibration de la confiance",
        "",
        f"Brier moyen : {ev.brier_mean if ev.brier_mean is not None else '—'} sur {ev.directional_days} jours directionnels (référence 50 % : {ev.brier_reference_50 if ev.brier_reference_50 is not None else '—'}).",
        "",
        "| Confiance | Jours | Confiance moyenne | Taux de réussite |",
        "|---|---|---|---|",
    ]
    out += [
        f"| {c.bucket} | {c.n} | {c.mean_confidence if c.mean_confidence is not None else '—'} | {c.hit_rate if c.hit_rate is not None else '—'} |"
        for c in ev.calibration
    ]
    out += [
        "",
        "## Scénarios",
        "",
        "Résultats : " + ", ".join(f"{k} {v}" for k, v in ev.scenario_outcomes.items()),
        f"Taux d'invalidation (parmi les résolus) : {ev.invalidation_rate if ev.invalidation_rate is not None else '—'} ; objectifs atteints : {ev.target_rate if ev.target_rate is not None else '—'}.",
        f"R hypothétique : total {ev.hypothetical_r_total:+.2f}, moyen {ev.hypothetical_r_mean if ev.hypothetical_r_mean is not None else '—'}.",
        "",
        "Par verdict du Risk Manager : "
        + " ; ".join(
            f"{v} → " + ", ".join(f"{k} {n}" for k, n in d.items()) for v, d in ev.risk_verdict_outcomes.items()
        ),
        "",
        "## Abstentions",
        "",
        f"{ev.abstention_days} jour(s) d'abstention ; range après as_of en ATR 1D : abstention {ev.range_atr_abstention if ev.range_atr_abstention is not None else '—'} vs autres jours {ev.range_atr_other if ev.range_atr_other is not None else '—'}.",
        "",
        "## Limites",
        "",
    ]
    out += [f"- {n}" for n in ev.notes]
    return "\n".join(out) + "\n"
