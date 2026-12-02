"""Journal du soir et évaluation agrégée : valeurs vérifiées à la main."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

import pandas as pd
import pytest

from gold_daytrader.director.io import load_run
from gold_daytrader.journal.aggregate import evaluate
from gold_daytrader.journal.review import review_day
from gold_daytrader.schemas.journal import JournalEntry
from gold_daytrader.schemas.plan import Plan
from gold_daytrader.schemas.risk_check import RiskCheckReport

from .conftest import ROOT

RUN = ROOT / "docs" / "examples" / "run_2026-12-02"


def _bars(as_of: pd.Timestamp, path: Sequence[tuple[float, float, float, float]]) -> pd.DataFrame:
    t = pd.to_datetime([as_of + timedelta(minutes=5 * i) for i in range(len(path))], utc=True)
    df = pd.DataFrame(path, columns=["open", "high", "low", "close"])
    df.insert(0, "time", t)
    df["available_at"] = df["time"] + pd.Timedelta(minutes=5)
    return df


def test_review_day_hand_checked() -> None:
    run = load_run(RUN)
    plan = Plan.model_validate_json((RUN / "plan.json").read_text())
    rc = RiskCheckReport.model_validate_json((RUN / "risk_check.json").read_text())
    as_of = pd.Timestamp(run.as_of)
    # prix de réf. 3624,76 : descente dans la zone S2 (3620,05), puis hausse jusqu'à 3643 (> objectif S2 3642,50)
    path = [(3624.7, 3625, 3619.5, 3621), (3621, 3630, 3620.5, 3629), (3629, 3643, 3628, 3640)]
    j = review_day(run, plan, _bars(as_of, path), (as_of + timedelta(hours=1)).to_pydatetime(), rc)
    out = {s.id: s for s in j.scenarios}
    assert out["S2"].outcome == "objectif atteint" and out["S2"].hypothetical_r == 2.5
    assert out["S3"].outcome == "ouvert"  # zone 3642,50 touchée (3643) mais ni 3657,13 ni 3610,50 ensuite
    assert (
        out["S4"].outcome == "invalidé" and out["S4"].hypothetical_r == -1.0
    )  # zone 3628,18 touchée (barre 2), 3643 ≥ invalidation 3642,50 (barre 3)
    assert out["S1"].outcome == "non déclenché"  # jambe longue depuis la VAL 3595,50 : jamais touchée
    assert j.bias == "undecided" and j.bias_outcome == "non évalué" and j.brier is None
    assert j.move == pytest.approx(3640 - 3624.75714, abs=0.01)


def test_invalidation_has_priority() -> None:
    run = load_run(RUN)
    plan = Plan.model_validate_json((RUN / "plan.json").read_text())
    as_of = pd.Timestamp(run.as_of)
    # S2 : zone 3620,05, invalidation 3611,32, objectif 3642,50 — une barre touche les deux extrêmes
    j = review_day(
        run,
        plan,
        _bars(as_of, [(3624, 3624, 3619, 3620), (3620, 3650, 3600, 3630)]),
        (as_of + timedelta(hours=1)).to_pydatetime(),
        None,
    )
    assert {s.id: s for s in j.scenarios}["S2"].outcome == "invalidé"


def _entry(conf: int, outcome: str, brier: float | None, bias: str = "bullish") -> JournalEntry:
    return JournalEntry(
        as_of=pd.Timestamp("2026-11-10T06:00Z").to_pydatetime(),
        evaluated_until=pd.Timestamp("2026-11-10T22:00Z").to_pydatetime(),
        bias=bias,
        confidence_pct=conf,
        abstention=False,
        reference_price=100,
        close_at_end=101,
        bias_outcome=outcome,  # type: ignore[arg-type]
        brier=brier,
    )


def test_evaluation_brier_and_calibration() -> None:
    # 60 % juste → (0,6 − 1)² = 0,16 ; 60 % faux → 0,36 ; 30 % juste → 0,49 ; undecided exclu
    es = [
        _entry(60, "juste", 0.16),
        _entry(60, "faux", 0.36),
        _entry(30, "juste", 0.49),
        _entry(30, "non évalué", None, "undecided"),
    ]
    ev = evaluate(es)
    assert ev.directional_days == 3 and ev.brier_mean == pytest.approx((0.16 + 0.36 + 0.49) / 3, abs=1e-4)
    b = {c.bucket: c for c in ev.calibration}
    assert b["55–70 %"].n == 2 and b["55–70 %"].hit_rate == 0.5
    assert b["0–40 %"].n == 1 and b["0–40 %"].hit_rate == 1.0


def test_frozen_replay_evaluation_is_reproducible() -> None:
    import json

    from gold_daytrader.schemas.journal import Evaluation

    root = ROOT / "runs" / "replay"
    entries = [JournalEntry.model_validate_json(p.read_text()) for p in sorted(root.glob("*/journal.json"))]
    assert len(entries) == 21
    ev = evaluate(entries)
    frozen = Evaluation.model_validate(
        json.loads((ROOT / "docs" / "examples" / "replay" / "evaluation.json").read_text())
    )
    assert ev.brier_mean == frozen.brier_mean and ev.scenario_outcomes == frozen.scenario_outcomes
    assert ev.directional_days == 12
