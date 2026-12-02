"""Validation des rapports d'agents : schéma + cohérence avec les données calculées."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field

from pydantic import ValidationError

from ..schemas.agent_report import AgentReport
from ..schemas.common import Found
from ..schemas.config import Settings
from .io import Run


@dataclass
class ValidationResult:
    errors: dict[str, list[str]] = field(default_factory=dict)
    warnings: dict[str, list[str]] = field(default_factory=dict)
    reports: dict[str, AgentReport] = field(default_factory=dict)

    def err(self, agent: str, msg: str) -> None:
        self.errors.setdefault(agent, []).append(msg)

    def warn(self, agent: str, msg: str) -> None:
        self.warnings.setdefault(agent, []).append(msg)

    @property
    def ok(self) -> bool:
        return not any(self.errors.values())


def validate_agents(run: Run, settings: Settings, agents: list[str] | None = None) -> ValidationResult:
    res = ValidationResult()
    names = agents or [a.name for a in settings.agents if a.enabled and a.stage == "analysis"]
    levels = run.levels()
    tol = settings.compute.plan_price_tolerance_usd
    cal = run.calendar()
    for name in names:
        path = run.agent_path(name)
        if not path.exists():
            res.err(name, f"fichier manquant : {path}")
            continue
        try:
            rep = AgentReport.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as e:
            res.err(name, f"schéma invalide : {e.error_count()} erreur(s) — {e}")
            continue
        if rep.agent != name:
            res.err(name, f"champ agent = '{rep.agent}' au lieu de '{name}'")
        if rep.as_of != run.as_of:
            res.err(name, f"as_of {rep.as_of.isoformat()} ≠ as_of du run {run.as_of.isoformat()}")
        for lv in rep.levels:
            ref = levels.get(lv.source_ref)
            if ref is None:
                res.err(name, f"niveau '{lv.label}' : source_ref inconnue {lv.source_ref}")
            elif abs(ref[1].price - lv.price) > tol:
                res.err(name, f"niveau '{lv.label}' : prix {lv.price} ≠ {ref[1].price} calculé ({lv.source_ref})")
        for ev in rep.events:
            match = None
            if cal is not None:
                match = next((c for c in cal.events if c.name == ev.name), None) or next(
                    (c for c in cal.events if abs((c.time_utc - ev.time_paris).total_seconds()) < 60), None
                )
            if match is None:
                res.warn(name, f"événement '{ev.name}' absent du calendrier officiel saisi : heure à vérifier")
                continue
            if abs((match.time_utc - ev.time_paris).total_seconds()) >= 60:
                res.err(
                    name,
                    f"'{ev.name}' : heure {ev.time_paris.isoformat()} ≠ calendrier officiel {match.time_utc.isoformat()}",
                )
            if (
                match.blackout_start
                and match.blackout_end
                and (ev.blackout.start > match.blackout_start or ev.blackout.end < match.blackout_end)
            ):
                res.err(name, f"'{ev.name}' : blackout plus court que celui de risk.yaml")
            for label, v in (("consensus", ev.consensus), ("previous", ev.previous)):
                if isinstance(v, Found):
                    if (
                        label == "consensus"
                        and v.reference_period
                        and match.reference_period
                        and v.reference_period != match.reference_period
                    ):
                        res.err(
                            name,
                            f"'{ev.name}' : consensus pour {v.reference_period}, événement {match.reference_period}",
                        )
                    if label == "consensus" and ev.tier == 1 and v.corroboration == "single_source":
                        res.warn(name, f"'{ev.name}' : consensus de rang 1 à source unique")
        res.reports[name] = rep
    # identifiants de findings uniques entre agents
    seen: dict[str, str] = {}
    for name, rep in res.reports.items():
        for f in rep.findings:
            if f.id in seen:
                res.err(name, f"finding {f.id} déjà utilisé par {seen[f.id]}")
            seen[f.id] = name
    # les challenges peuvent viser des findings d'agents non revalidés ici : on charge tous les rapports lisibles
    known = set(seen)
    for p in (run.dir / "agents").glob("*.json"):
        if p.stem in res.reports or p.name.startswith("_"):
            continue
        with contextlib.suppress(ValidationError):
            known |= {f.id for f in AgentReport.model_validate_json(p.read_text(encoding="utf-8")).findings}
    for name, rep in res.reports.items():
        for ch in rep.challenges:
            if ch.finding_id not in known:
                res.warn(name, f"challenge vers {ch.finding_id} : finding inexistant")
    return res
