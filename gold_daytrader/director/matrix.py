"""Matrice des preuves : indépendance et fraîcheur.

Chaque finding est rattaché à la FAMILLE de sa donnée principale (le 1er élément de
`depends_on_data`) : bougies XAU (et tout ce que le compute engine en tire), taux FRED, GVZ,
corrélations, calendrier, site web. Les findings d'une même famille forment UN groupe :
plusieurs analyses tirées des mêmes bougies comptent comme une seule preuve. Les données citées
en contexte (2e élément et suivants) ne créent pas de dépendance : la dépendance n'est pas
transitive (un constat de corrélation or/taux ne fusionne pas les taux et la structure).
"""

from __future__ import annotations

from urllib.parse import urlparse

from ..schemas.agent_report import AgentReport
from ..schemas.evidence import EvidenceMatrix, EvidenceRow, IndependenceGroup

XAU_MODULES = {"structure", "liquidity", "volume_profile", "sessions", "volatility", "orderflow"}


def family(source: str) -> str:
    s = source.strip()
    low = s.lower()
    if low.startswith("computed/"):
        module = low.split("/", 1)[1].split(".json")[0]
        if module in XAU_MODULES:
            return "xau_bars"
        return {"rates": "fred_rates", "correlations": "correlations", "calendar": "calendar"}.get(
            module, f"computed:{module}"
        )
    if low.startswith(("twelvedata", "oanda", "csv:", "xau")):
        return "xau_bars"
    if low.startswith("fred:"):
        return "fred_gvz" if "gvz" in low else "fred_rates"
    if low.startswith(("http://", "https://")):
        return urlparse(s).netloc.removeprefix("www.")
    return s.split("#")[0]


def build_matrix(reports: dict[str, AgentReport], stale_after_hours: float = 168.0) -> EvidenceMatrix:
    findings = [(name, f) for name, rep in reports.items() for f in rep.findings]
    as_of = next(iter(reports.values())).as_of
    roots: dict[str, str] = {}
    rows: list[EvidenceRow] = []
    for name, f in findings:
        fam = family(f.depends_on_data[0]) if f.depends_on_data else f"sans-donnée:{f.id}"
        gid = roots.setdefault(fam, f"G{len(roots) + 1}")
        ts = [e.timestamp for e in f.evidence]
        newest = max(ts) if ts else None
        age = round((as_of - newest).total_seconds() / 3600, 1) if newest else None
        rows.append(
            EvidenceRow(
                finding_id=f.id,
                agent=name,
                statement=f.statement,
                type=f.type,
                implication=f.xau_implication,
                strength=f.strength,
                sources=sorted({family(d) for d in f.depends_on_data}),
                newest_evidence=newest,
                age_hours=age,
                stale=bool(age is not None and age > stale_after_hours and f.type == "fact"),
                group=gid,
            )
        )
    groups: list[IndependenceGroup] = []
    for gid in sorted(set(roots.values()), key=lambda g: int(g[1:])):
        members = [r for r in rows if r.group == gid]
        imps = sorted({r.implication for r in members if r.strength > 0})
        directional = {i for i in imps if i in ("bullish", "bearish")}
        direction = (
            "mixed"
            if len(directional) > 1
            else (next(iter(directional)) if directional else (imps[0] if imps else "unclear"))
        )
        data = sorted({s for r in members for s in r.sources})
        groups.append(
            IndependenceGroup(
                id=gid,
                data=data,
                findings=[r.finding_id for r in members],
                implications=imps,
                max_strength=max((r.strength for r in members), default=0),
                direction=direction,
            )
        )
    tally = {
        d: sum(1 for g in groups if g.direction == d) for d in ("bullish", "bearish", "neutral", "unclear", "mixed")
    }
    disagreements = [
        f"{g.id} ({', '.join(g.findings)}) : implications contradictoires" for g in groups if g.direction == "mixed"
    ]
    for name, rep in reports.items():
        disagreements += [f"{name} conteste {c.finding_id} ({c.target_agent}) : {c.argument}" for c in rep.challenges]
    return EvidenceMatrix(
        as_of=as_of,
        rows=rows,
        groups=groups,
        independent_groups_by_direction=tally,
        disagreements=disagreements,
        stale_after_hours=stale_after_hours,
    )
