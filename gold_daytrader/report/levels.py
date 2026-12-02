"""Carte des niveaux autour du prix de référence (section C) : distances calculées ici."""

from __future__ import annotations

from dataclasses import dataclass

from ..schemas.computed import ComputedLevel

KEEP_PREFIX = (
    "asia_", "london_", "new_york_", "pdh", "pdl", "pdc", "pwh", "pwl", "day_open", "week_open",
    "poc_prev_day", "vah_prev_day", "val_prev_day", "poc_today", "vah_today", "val_today",
    "last_break_", "eqh_", "eql_", "swing_high_1h_0", "swing_low_1h_0", "swing_high_4h_0", "swing_low_4h_0",
    "swing_high_1d_0", "swing_low_1d_0",
)  # fmt: skip


@dataclass(frozen=True)
class MapRow:
    label: str
    price: float
    distance: float | None  # prix − référence, en $
    distance_atr: float | None
    is_reference: bool = False


def level_map(
    levels: list[ComputedLevel], ref: float | None, atr15: float | None, max_atr: float | None = 40.0
) -> list[MapRow]:
    """Niveaux pertinents triés du plus haut au plus bas, avec le prix de référence intercalé.

    `max_atr` : niveaux au-delà de max_atr × ATR 15m du prix écartés (None = tous).
    Plusieurs niveaux au même prix (à 0,01 près) sont fusionnés en une ligne.
    """
    picked = [lv for lv in levels if lv.id.startswith(KEEP_PREFIX)]
    merged: dict[float, list[str]] = {}
    for lv in picked:
        key = round(lv.price, 2)
        if ref is not None and atr15 and max_atr is not None and abs(lv.price - ref) > max_atr * atr15:
            continue
        merged.setdefault(key, [])
        if lv.label not in merged[key]:
            merged[key].append(lv.label)
    rows = [
        MapRow(
            label=" / ".join(labels),
            price=p,
            distance=round(p - ref, 2) if ref is not None else None,
            distance_atr=round((p - ref) / atr15, 2) if ref is not None and atr15 else None,
        )
        for p, labels in merged.items()
    ]
    if ref is not None:
        rows.append(
            MapRow(label="▶ PRIX DE RÉFÉRENCE", price=round(ref, 2), distance=0.0, distance_atr=0.0, is_reference=True)
        )
    return sorted(rows, key=lambda r: (-r.price, not r.is_reference))


def value_area_position(ref: float | None, val: float | None, vah: float | None) -> str:
    if ref is None or val is None or vah is None:
        return "position inconnue"
    if ref > vah:
        return "au-dessus de la zone de valeur de la veille"
    if ref < val:
        return "sous la zone de valeur de la veille"
    return "dans la zone de valeur de la veille"
