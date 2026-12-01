# Prompt de lancement — GOLD DAYTRADER (pour Claude Code)

> Colle ce fichier entier dans Claude Code, ou place-le dans le dépôt sous `docs/SPEC.md` et dis : « Lis docs/SPEC.md et commence la Phase 0 ».
> Place aussi mes deux documents d'origine dans `docs/` : `docs/vision.md` (cahier des charges) et `docs/agents/macro_original.md` (prompt Macro).

---

## 0. Ton rôle et tes règles de travail

Tu es l'ingénieur principal d'un système d'**aide à la décision** pour le day trading et le scalping de l'or (XAUUSD). Tu construis le système **par phases**. **À la fin de chaque phase, tu t'arrêtes**, tu résumes ce qui a été fait, ce qui est testé et ce qui reste incertain, puis tu attends ma validation avant de passer à la suivante.

Règles non négociables :

1. **Aucun ordre n'est jamais passé.** Pas de connecteur broker en écriture, pas de fonction `place_order`, pas même en mode papier. L'exécution est 100 % manuelle.
2. **Le code calcule, les agents interprètent.** Aucun niveau, prix, ratio, taille de position, statistique ou probabilité n'est calculé « de tête » par un LLM. Tout chiffre vient d'un script Python testé, ou d'une source citée avec horodatage.
3. **Pas de chiffre inventé.** Si une donnée manque (consensus, fourchette, FedWatch, etc.), l'agent écrit `"status": "not_found"`. Il ne l'estime pas et ne la remplit pas par plausibilité.
4. **Le CVD broker est un proxy.** Toute donnée de volume ou de delta qui vient du broker XAUUSD (OTC) est étiquetée `proxy: true` et ne peut jamais être présentée comme le flux global du marché.
5. **Pas de biais forcé.** Le Director peut et doit conclure `"bias": "undecided"` quand les preuves ne suffisent pas.
6. **Pas de look-ahead.** Chaque lecture de données passe par un paramètre `as_of`. Rien de postérieur à `as_of` n'est accessible. C'est ce qui permettra de rejouer tout le système sur des jours passés.
7. **Modularité.** Ajouter, retirer ou remplacer un agent ou une source de données ne doit demander que d'ajouter un fichier et une ligne de configuration.
8. Python 3.11+, typage strict, `pydantic` v2 pour les schémas, `pytest` pour les tests. Tests hors ligne sur des fixtures (données réelles figées). Aucun test ne dépend du réseau.

---

## 1. Forme du produit

Phase 1 à 5 : **un projet Claude Code** (pas d'application web) :
- un paquet Python `gold_daytrader/` (données, calculs, validation, rendu) ;
- des **sous-agents Claude Code** dans `.claude/agents/` ;
- des **commandes slash** dans `.claude/commands/` ;
- un rapport quotidien en **Markdown + HTML** autonome.

Phase 6 (optionnelle, à décider plus tard) : un petit tableau de bord local (Streamlit ou FastAPI + HTML) qui lit les dossiers `runs/`, plus un lancement planifié via `claude -p`.

**Environnement d'exécution : session cloud Claude Code (Linux), pilotée depuis un iPhone.** Conséquences :
- pas de MetaTrader 5 en Python (Windows uniquement) : les prix XAUUSD viennent d'une **API de données** (adapter `api_price_adapter.py`) ;
- chaque domaine d'API doit être autorisé dans l'accès réseau de l'environnement cloud, et les clés passent par des variables d'environnement, **jamais dans le dépôt** ;
- le rapport doit se lire confortablement sur un écran de téléphone (HTML responsive, une colonne).

Contrainte Claude Code à respecter : **un sous-agent ne peut pas lancer d'autres sous-agents**. Le Trading Director est donc la **session principale**, lancée par `/plan-du-jour`. C'est lui qui appelle les analystes, en parallèle quand c'est possible.

---

## 2. Arborescence cible

```
gold-daytrader/
├── CLAUDE.md                      # règles du projet (reprend la section 0)
├── config/
│   ├── settings.yaml              # fuseau Europe/Paris, symboles, sessions, agents actifs
│   ├── risk.yaml                  # paramètres de risque (section 6)
│   └── sources.yaml               # quelle source alimente quel flux, avec priorité et repli
├── docs/
│   ├── SPEC.md                    # ce fichier
│   ├── vision.md
│   ├── setups.md                  # définitions opérationnelles des setups (section 5)
│   └── agents/macro_original.md
├── gold_daytrader/
│   ├── schemas/                   # modèles pydantic + export JSON Schema
│   ├── data/
│   │   ├── base.py                # interface DataAdapter (get(as_of, ...) -> DataFrame + metadata)
│   │   ├── api_price_adapter.py   # barres XAUUSD via API (session cloud)
│   │   ├── csv_adapter.py         # import CSV (exports broker / TradingView) — repli universel
│   │   ├── fred_adapter.py        # DGS2, DGS10, DFII10 (taux réel 10 ans), etc.
│   │   ├── calendar_adapter.py    # calendrier économique (voir section 4)
│   │   └── futures_adapter.py     # GC/MGC — stub en phase 1, Databento plus tard
│   ├── steward/                   # Data Steward : contrôles qualité
│   ├── compute/
│   │   ├── structure.py           # swings, BOS/CHoCH, tendance multi-TF
│   │   ├── liquidity.py           # equal highs/lows, pools, sweeps
│   │   ├── volume_profile.py      # POC, VAH, VAL, HVN/LVN
│   │   ├── orderflow.py           # delta/CVD proxy (tick rule), divergences
│   │   ├── volatility.py          # ATR, ranges par session
│   │   └── sessions.py            # Asie/Londres/NY, fixings LBMA, gestion DST US/EU
│   ├── quant/                     # moteur de backtest des setups + stats
│   ├── risk/                      # Risk Manager déterministe
│   ├── journal/                   # comparaison plan vs réalité, scoring
│   └── report/                    # rendu Markdown/HTML
├── .claude/
│   ├── agents/
│   │   ├── macro-event-risk.md
│   │   ├── gold-drivers.md
│   │   ├── market-structure.md
│   │   ├── order-flow.md
│   │   └── contrarian.md
│   └── commands/
│       ├── plan-du-jour.md        # orchestration complète (Director)
│       ├── maj-intraday.md        # mise à jour après une news
│       └── journal-du-soir.md
├── runs/AAAA-MM-JJ/               # sorties d'une exécution (une par jour)
│   ├── data_quality.json
│   ├── computed/*.json
│   ├── agents/*.json
│   ├── plan.json
│   ├── risk_check.json
│   └── report.md / report.html
└── tests/ (+ tests/fixtures/)
```

---

## 3. Les agents

### Couche déterministe (Python, pas de LLM)

| Composant | Rôle |
|---|---|
| **Data Steward** | Vérifie fraîcheur, trous, doublons, fuseaux, changements d'heure US/EU décalés, spread anormal, écart XAUUSD broker vs GC (quand GC est disponible). Écrit `data_quality.json` avec un statut `ok / degraded / failed`. **Si `failed`, le rapport n'est pas produit** : seul un avis d'abstention est écrit. |
| **Compute engine** | Calcule tous les niveaux sur 1D, 4H, 1H, 15m et 5m et écrit `computed/*.json`. |
| **Quant engine** | Backtest des setups définis dans `docs/setups.md`. Donne fréquence, taux de réussite, R moyen, drawdown, stabilité par sous-période, avec des intervalles de confiance. Aucun résultat avec moins de N occurrences (configurable) n'est présenté comme significatif. |
| **Risk Manager** | Applique `risk.yaml` à chaque scénario : distance de stop, R:R, taille théorique, perte max par jour, nombre de trades, fenêtres interdites autour des news, spread max. Renvoie PASS / WARN / BLOCK avec la raison. |

### Sous-agents LLM (`.claude/agents/*.md`)

Chaque fichier d'agent contient : mission, périmètre (ce qu'il **ne fait pas**), outils autorisés (le minimum nécessaire), entrées lues, sortie écrite (fichier JSON selon le schéma de la section 7), et règles anti-hallucination.

1. **macro-event-risk** : fusion du Macro Analyst et du News Analyst. Reprend le prompt d'origine (`docs/agents/macro_original.md`) avec ces corrections :
   - sépare les modes « préparation du matin » et « mise à jour intraday » (commande `/maj-intraday`) ;
   - consensus, médiane, fourchette et FedWatch : valeur + source + horodatage, ou `not_found` ;
   - ne suppose pas mécaniquement la corrélation inverse or/taux réels : il mesure la corrélation récente (fournie par le compute engine) et la signale si elle est faible ou inversée ;
   - pour chaque événement : heure Europe/Paris, importance, consensus, précédent, scénarios A/B/C, fenêtre de blackout proposée ;
   - probabilités seulement si elles sont justifiées par des données de marché citées.
2. **gold-drivers** : facteurs propres à l'or. Achats des banques centrales (WGC), flux et avoirs des ETF (GLD, IAU), positionnement COT, volatilité implicite (GVZ), fixings LBMA, demande Chine/Inde, risque géopolitique. Cadence surtout hebdomadaire, avec une note de fraîcheur.
3. **market-structure** : fusion des analystes Technique, Liquidité et Volume. Il **interprète** les sorties du compute engine (il ne recalcule rien) : biais par timeframe, zones de réaction, liquidité interne et externe, zones de valeur. Il doit dire où les timeframes se contredisent.
4. **order-flow** : lit `computed/orderflow.json`. Toujours avec l'étiquette `proxy`. Décrit seulement ce que le proxy permet de dire (divergences, absorption probable) et liste ce qu'il faudrait en données GC/MGC pour confirmer. Il a aussi un rôle pédagogique : expliquer brièvement chaque observation pour que je progresse en order flow.
5. **contrarian** : lancé **après** le brouillon du Director. Il lit les données brutes et le brouillon, construit le meilleur scénario opposé, liste les erreurs de raisonnement (confirmation, double comptage des mêmes données, faits périmés) et les conditions qui réfuteraient le plan. Il n'a pas le droit d'être contrarian par principe : chaque objection doit citer une preuve.

### Trading Director (session principale, `/plan-du-jour`)

Déroulé :
1. Lance Data Steward puis le compute engine (scripts). Stop si `failed`.
2. Lance en parallèle `macro-event-risk`, `gold-drivers`, `market-structure` et `order-flow`.
3. Valide chaque JSON contre son schéma. Un rapport invalide est renvoyé une fois à l'agent avec l'erreur.
4. Construit une **matrice des preuves** : pour chaque affirmation, sa source, sa fraîcheur, son type (fait / attente / hypothèse) et son **indépendance**. Plusieurs analyses tirées des mêmes bougies comptent comme **une seule** preuve.
5. Liste les désaccords. Si nécessaire, pose **une** question complémentaire ciblée à l'agent concerné (maximum 1 tour).
6. Rédige un brouillon de `plan.json`, puis lance `contrarian`, puis révise.
7. Lance le Risk Manager (script) sur les scénarios.
8. Produit le rapport (`report.md` + `report.html`).

Règles de décision du Director :
- pas de vote à la majorité ; le poids d'une preuve dépend de sa qualité, de son indépendance et de sa fraîcheur ;
- la confiance est un **pourcentage**, plus tard calibré par le journal (score de Brier) ;
- l'abstention est automatique si : Data Steward `failed`, news de rang 1 dans la fenêtre de blackout, spread au-dessus du seuil, ou biais `undecided` et aucun scénario neutre exploitable ;
- une proximité avec un niveau n'est **jamais** un signal : chaque scénario de scalping exige une condition de déclenchement et une confirmation explicites.

---

## 4. Données : sources et risques

| Flux | Source phase 1 | Repli | Remarques |
|---|---|---|---|
| XAUUSD barres (et ticks si possible) | API de données à choisir avec moi (ex. Twelve Data, OANDA v20, Polygon) | Import CSV | Comparer couverture XAU/USD, historique intraday, limites gratuites. Volume = ticks du fournisseur, jamais un volume réel. MT5 Python exclu (Windows). |
| TradingView | Export CSV manuel uniquement | — | **Pas d'API de données officielle**. Ne pas scraper. |
| Taux US, taux réel | API FRED (DGS2, DGS10, DFII10, T10YIE) | Treasury.gov | Données journalières. L'intraday (US02Y, US10Y, DXY) n'est pas gratuit : à sourcer plus tard, ou noté `not_available`. |
| DXY | À définir (broker MT5 si disponible) | CSV | Vérifier que l'instrument du broker est bien l'indice. |
| Calendrier éco | Sites officiels (BLS, BEA, Fed) pour les dates et heures, et une source de consensus à choisir avec moi | Saisie manuelle `calendar_manual.yaml` | Les consensus sont souvent payants : jamais de chiffre non sourcé. |
| Moteurs de l'or | WGC, avoirs ETF, CFTC COT, GVZ (FRED/CBOE) | — | Cadence hebdo ou mensuelle : afficher la date des données. |
| GC/MGC, Time & Sales, carnet | Stub (phase 1) | Databento ou Rithmic plus tard | Interface prête dès maintenant, pour brancher la source sans toucher aux agents. |

Chaque adapter renvoie les données **et** des métadonnées : source, horodatage, fuseau, `proxy` (oui/non), latence. Toutes les heures sont stockées en UTC et affichées en Europe/Paris.

---

## 5. Setups : définitions opérationnelles

Avant tout backtest, rédige `docs/setups.md` **avec moi**. Chaque setup a une définition testable, sans ambiguïté. Exemple :

> **Sweep d'equal highs (15m)** : deux sommets ou plus à moins de X points l'un de l'autre sur les N dernières bougies ; une bougie dépasse ce niveau d'au moins Y points puis clôture en dessous dans les K bougies suivantes. Déclenchement : clôture 5m sous le plus bas de la bougie de sweep. Invalidation : au-dessus du plus haut du sweep + tampon de Z points.

X, Y, K, N et Z sont des paramètres dans la configuration. Le backtest teste leur **sensibilité** : un setup qui ne marche qu'avec un seul jeu de paramètres est noté fragile.

---

## 6. `config/risk.yaml` (valeurs par défaut, toutes modifiables)

```yaml
account_currency: EUR
risk_per_trade_pct: 2.0        # demandé par l'utilisateur ; le rapport rappelle que c'est élevé pour du scalping
max_daily_loss_pct: 4.0
max_trades_per_day: 4
min_reward_risk: 1.5
news_blackout:
  tier1: { before_min: 15, after_min: 15 }   # NFP, CPI, FOMC...
  tier2: { before_min: 5,  after_min: 5 }
max_spread_points: 40          # à calibrer sur ton broker
slippage_assumption_points: 10
contract:                      # à remplir avec les specs de ton broker
  symbol: XAUUSD
  contract_size: 100
  tick_size: 0.01
```

---

## 7. Contrats JSON

### Enveloppe commune à tous les agents (`runs/<date>/agents/<agent>.json`)

```json
{
  "schema_version": "1.0",
  "agent": "macro-event-risk",
  "run_id": "2026-12-02T06:30:00+01:00",
  "as_of": "2026-12-02T06:30:00+01:00",
  "status": "ok | degraded | failed",
  "data_quality": {
    "sources": [{ "name": "FRED:DFII10", "timestamp": "...", "proxy": false, "status": "ok | stale | not_found" }],
    "missing": ["consensus ISM Services : not_found"],
    "warnings": []
  },
  "findings": [{
    "id": "MAC-01",
    "statement": "Le taux réel 10 ans a baissé de 12 pb sur 5 séances",
    "type": "fact | expectation | hypothesis",
    "xau_implication": "bullish | bearish | neutral | unclear",
    "strength": 0,
    "evidence": [{ "source": "FRED:DFII10", "value": "...", "timestamp": "...", "url": "..." }],
    "depends_on_data": ["FRED:DFII10"]
  }],
  "events": [],
  "levels": [],
  "invalidations": ["..."],
  "challenges": [{ "target_agent": "market-structure", "finding_id": "MS-03", "argument": "...", "evidence": [] }],
  "summary": "3 phrases maximum"
}
```

- `strength` : entier de 0 à 3, défini dans le schéma.
- `depends_on_data` sert au Director pour repérer les preuves qui ne sont pas indépendantes.
- `challenges` permet à un agent de contredire un autre agent.
- Pour `macro-event-risk`, chaque élément de `events[]` contient : `time_paris`, `name`, `tier`, `consensus{value,source,timestamp|not_found}`, `previous`, `revision`, `scenarios{above,inline,below}`, `xau_volatility_risk`, `blackout{start,end}`.

### `plan.json` (Director)

```json
{
  "bias": "bullish | bearish | neutral | undecided",
  "confidence_pct": 55,
  "confidence_rationale": "...",
  "evidence_for": ["MAC-01", "MS-02"],
  "evidence_against": ["GD-03"],
  "unresolved_conflicts": ["..."],
  "scenarios": [{
    "name": "bullish | bearish | neutral",
    "zone_of_interest": [0, 0],
    "trigger": "...",
    "confirmation": "...",
    "invalidation": 0,
    "targets": [0, 0],
    "reward_risk": 0,
    "risk_check_ref": "risk_check.json#S1"
  }],
  "scalping_zones": [{ "zone": [0, 0], "required_confirmation": "...", "valid_window_paris": ["09:00", "11:30"] }],
  "abstain_when": ["..."],
  "plan_invalidated_if": ["..."]
}
```

Tous les prix sont recopiés depuis `computed/*.json` (le schéma vérifie qu'ils correspondent à des niveaux calculés, avec une tolérance).

---

## 8. Plan de phases (arrêt et validation après chacune)

- **Phase 0 — Socle** : arborescence, `CLAUDE.md`, configs, schémas pydantic et JSON Schema exportés, CI de tests. *Livrable : `pytest` vert, schémas lisibles.*
- **Phase 1 — Données + Data Steward** : adapters API prix, CSV, FRED, calendrier manuel, stub futures ; contrôles qualité ; fixtures d'au moins 3 jours réels. *Livrable : `data_quality.json` sur une date fixture.*
- **Phase 2 — Compute engine** : structure, liquidité, volume profile, CVD proxy, sessions/DST, ATR. Tests sur les fixtures avec des valeurs vérifiées à la main. *Livrable : `computed/*.json`.*
- **Phase 3 — Agents + Director** : les 5 fichiers d'agents, `/plan-du-jour`, validation des schémas, matrice des preuves, passe contrarian. Exécution complète sur une date fixture. *Livrable : `plan.json` + premier rapport.*
- **Phase 4 — Risk Manager + rapport** : règles de `risk.yaml`, rendu HTML (sections A à E du cahier des charges). *Livrable : rapport complet.*
- **Phase 5 — Quant + journal + rejeu historique** : backtest des setups, `/journal-du-soir`, rejeu du système complet sur 20 jours passés ou plus avec `as_of` strict ; métriques : calibration de la confiance, taux d'invalidation des scénarios, pertinence des abstentions. *Livrable : rapport d'évaluation.*
- **Phase 6 — Automatisation (optionnelle)** : planification du lancement du matin, éventuel tableau de bord local.

Commence par la **Phase 0**. Avant d'écrire du code, pose-moi les questions dont tu as besoin : fournisseur de prix XAUUSD (compare 2–3 options avec leurs limites), source de consensus, clé FRED, horaire du rapport. Je travaille uniquement depuis un iPhone : donne-moi des instructions faisables sur téléphone.
