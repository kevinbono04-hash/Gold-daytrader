"""Étiquette chaque scénario TESTÉ ou NON TESTÉ. Seul le code attribue l'étiquette.

- Scénario du catalogue (`catalog_scenarios`) : TESTÉ, avec le résultat historique du setup sur la
  période de test de la Phase 5b, sa sous-période propre et ses limites. TESTÉ veut dire « des
  résultats historiques existent », pas « rentable » : le statut du catalogue est toujours affiché.
- Scénario libre (`scenarios`) : NON TESTÉ, toujours. S'il cite un `related_setup`, les chiffres
  de ce setup sont donnés pour information, avec l'avertissement qu'ils ne s'appliquent pas tels quels.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..research.stage1 import CLEAN_TEST, TEST
from ..schemas.desk import ScenarioLabel, ScenarioLabels, SetupEvidence
from ..schemas.plan import Plan

STAGE1 = Path("docs/phase5b/results/stage1.json")

COMMON_LIMITS = [
    "XAUUSD spot agrégé OTC (Twelve Data) : pas de volume centralisé, spread supposé (20 points)",
    "Coûts inclus (spread et glissement supposés) ; l'exécution réelle peut différer",
]
STATUS_FR = {
    "validated": "validé",
    "exploratory": "exploratoire (aucun avantage démontré)",
    "quarantined": "quarantaine (R moyen négatif)",
}


def setup_evidence(
    setup_id: str, stage1: dict[str, Any] | None, catalog: dict[str, dict[str, object]]
) -> SetupEvidence | None:
    if setup_id not in catalog:
        return None
    status = str(catalog[setup_id].get("status", "inconnu"))
    st = (stage1 or {}).get("setups", {}).get(setup_id)
    limits = list(COMMON_LIMITS)
    if st is None:
        return SetupEvidence(
            setup_id=setup_id, catalog_status=status, period="not_found", n_trades=None, r_mean=None,
            r_mean_ci95=None, win_rate=None, profit_factor=None, source=f"{STAGE1} : absent",
            limits=[*limits, "Aucun résultat historique trouvé pour ce setup"],
        )  # fmt: skip
    t = st["test"]
    clean = st.get("test_propre_mars_mai") or {}
    if clean.get("n"):
        limits.append(
            f"Sous-période propre {CLEAN_TEST[0]} → {CLEAN_TEST[1]} : {clean['n']} trades, "
            f"R moyen {clean['r_moyen']:+.3f}"
        )
    if st.get("plis_positifs"):
        limits.append(f"Walk-forward : R moyen positif dans {st['plis_positifs']} fenêtres")
    ci = t.get("r_moyen_ic95")
    if ci and ci[0] <= 0 <= ci[1]:
        limits.append("IC 95 % du R moyen contient 0 : aucun avantage démontré")
    limits.append(f"Statut du catalogue : {STATUS_FR.get(status, status)}")
    return SetupEvidence(
        setup_id=setup_id, catalog_status=status, period=f"test {TEST[0]} → {TEST[1]}", n_trades=t.get("n"),
        r_mean=t.get("r_moyen"), r_mean_ci95=ci, win_rate=t.get("taux_gain"), profit_factor=t.get("profit_factor"),
        source=f"{STAGE1}#setups.{setup_id}.test", limits=limits,
    )  # fmt: skip


def label_plan(
    plan: Plan, stage1: dict[str, Any] | None, catalog: dict[str, dict[str, object]], now: datetime | None = None
) -> ScenarioLabels:
    out: list[ScenarioLabel] = []
    for c in plan.catalog_scenarios:
        ev = setup_evidence(c.setup_id, stage1, catalog)
        tested = ev is not None and ev.n_trades is not None
        out.append(
            ScenarioLabel(
                scenario_id=c.id,
                kind="catalogue",
                label="TESTÉ" if tested else "NON TESTÉ",
                explanation=(
                    f"Setup {c.setup_id} ({c.direction}) : règles fixes du catalogue, résultats historiques disponibles."
                    if tested
                    else f"Setup {c.setup_id} : aucun résultat historique trouvé."
                ),
                evidence=ev,
            )
        )
    for s in plan.scenarios:
        ev = setup_evidence(s.related_setup, stage1, catalog) if s.related_setup else None
        expl = "Hypothèse des agents : aucun résultat historique pour ce scénario précis."
        if ev is not None:
            expl += (
                f" Il ressemble au setup {s.related_setup} ; les chiffres de ce setup sont donnés pour information"
                " et ne s'appliquent pas tels quels à ce scénario."
            )
        out.append(ScenarioLabel(scenario_id=s.id, kind="libre", label="NON TESTÉ", explanation=expl, evidence=ev))
    return ScenarioLabels(run_id=plan.run_id, generated_at=now or datetime.now(UTC), labels=out)


def load_stage1(path: Path = STAGE1) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
