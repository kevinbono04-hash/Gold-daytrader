"""Corrélations glissantes or / taux (rendements journaliers XAU vs variations des taux FRED).

Alignement : journée de trading XAU (17:00 NY → 17:00 NY) étiquetée par sa date de fin =
date FRED du même jour (clôture US). Seules les valeurs FRED disponibles à as_of sont utilisées.
Le moteur constate ; l'agent macro interprète (il ne suppose jamais la corrélation inverse).
"""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from ..market_hours import NEW_YORK
from ..schemas.computed import Correlation

Sign = Literal["negative", "positive"]

PAIRS: dict[str, Sign] = {"DFII10": "negative", "DGS10": "negative", "DGS2": "negative"}


def daily_returns(daily_complete: pd.DataFrame) -> pd.Series:
    dates = (daily_complete["end"] - pd.Timedelta(seconds=1)).dt.tz_convert(NEW_YORK).dt.date
    s = pd.Series(daily_complete["close"].to_numpy(), index=pd.Index(dates)).astype(float)
    return s.pct_change().dropna()


def rate_changes(fred: pd.DataFrame, series: str) -> pd.Series:
    sub = fred.loc[fred["series"] == series].sort_values("date")
    s = pd.Series(sub["value"].to_numpy(), index=pd.Index(sub["date"].dt.date)).astype(float)
    return s.diff().dropna()


def correlation(
    xau: pd.Series, rates: pd.Series, window: int, expected: Sign, weak_abs: float, pair: str
) -> Correlation:
    joined = pd.concat([xau.rename("x"), rates.rename("r")], axis=1, join="inner").dropna().tail(window)
    n = len(joined)
    if n < max(3, int(window * 0.75)) or joined["x"].std() == 0 or joined["r"].std() == 0:
        return Correlation(
            pair=pair, window_days=window, n=n, pearson=None, expected_sign=expected, flag="insufficient_data"
        )
    r = float(np.corrcoef(joined["x"], joined["r"])[0, 1])
    flag: Literal["as_expected", "weak", "inverted"]
    if abs(r) < weak_abs:
        flag = "weak"
    elif (r > 0) != (expected == "positive"):
        flag = "inverted"
    else:
        flag = "as_expected"
    return Correlation(pair=pair, window_days=window, n=n, pearson=round(r, 4), expected_sign=expected, flag=flag)
