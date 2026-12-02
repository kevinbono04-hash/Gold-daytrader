"""Matrice des preuves : indépendance (union-find sur les données sous-jacentes) et fraîcheur.

Deux findings qui partagent une donnée (ex. 'twelvedata:XAU/USD:M5') sont dans le même groupe :
plusieurs analyses tirées des mêmes bougies comptent comme UNE seule preuve.
"""

from __future__ import annotations

from ..schemas.agent_report import AgentReport
from ..schemas.evidence import EvidenceMatrix, EvidenceRow, IndependenceGroup


def _normalize(source: str) -> str:
    """Regroupe les variantes d'une même donnée (ex. 'computed/structure.json#x' → 'computed:bars')."""
    s = source.strip()
    if s.startswith("computed/") and not any(k in s for k in ("rates.json", "calendar.json", "correlations.json")):
        return "computed:xau_bars"
    if s.startswith("computed/rates.json"):
        return "computed:fred"
    return s.split("#")[0]


def build_matrix(reports: dict[str, AgentReport], stale_after_hours: float = 168.0) -> EvidenceMatrix:
    findings = [(name, f) for name, rep in reports.items() for f in rep.findings]
    as_of = next(iter(reports.values())).as_of
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    for _, f in findings:
        node = f"F:{f.id}"
        find(node)
        for d in f.depends_on_data:
            union(node, f"D:{_normalize(d)}")

    roots: dict[str, str] = {}
    rows: list[EvidenceRow] = []
    for name, f in findings:
        r = find(f"F:{f.id}")
        gid = roots.setdefault(r, f"G{len(roots) + 1}")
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
                sources=sorted({_normalize(d) for d in f.depends_on_data}),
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
