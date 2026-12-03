# Architecture — Gold Daytrader

> État au 2026-12-03, rédigé pendant la Phase 5b à la demande de l'utilisateur.
> Le projet est un **bureau de trading multi-agents XAUUSD** d'aide à la décision.
> Il ne passe aucun ordre et ne prend jamais de position automatiquement.

## 1. Deux composants

| | **Trading Desk** (bureau opérationnel) | **Quant Research** (laboratoire) |
|---|---|---|
| Rôle | Analyser, rechercher, suivre le marché, produire le rapport du jour | Mesurer ce que vaut le bureau, l'améliorer |
| Moment | Temps réel : matin, intraday, soir | Hors séance, sur l'historique et sur le journal |
| Agents LLM | Oui, avec recherche web (macro, moteurs de l'or) | Seulement en rejeu, sans web (anti look-ahead) |
| Sortie | Plan, rapport HTML iPhone, mises à jour intraday, journal | Statistiques des setups, calibration, statuts du catalogue, verdicts |

Le laboratoire **ne remplace pas** le bureau. Il lui fournit des chiffres vérifiés : taux de
réussite des setups, statuts (validé / exploratoire / quarantaine), calibration de la
confiance, et quels agents apportent réellement de l'information.

```
             Données (Twelve Data, FRED, calendrier, [futures GC/MGC])
                                  │
                        Data Steward (qualité)
                                  │
                 Compute engine (structure, liquidité, profil,
                 CVD proxy, sessions, volatilité, taux, corrélations)
                 ┌────────────────┴────────────────┐
          TRADING DESK                         QUANT RESEARCH
  Analystes (macro, moteurs de l'or,     Backtest des setups, walk-forward
  structure, order flow) → matrice       Rejeu as_of des agents (sans web)
  des preuves → Director → contrarian    Calibration (Brier), A/B/C, ablations
  → Risk Manager → rapport A–E           Protocoles pré-enregistrés
  /maj-intraday, /journal-du-soir        Catalogue des setups (statuts)
                 │                                  ▲
                 └──── journal du soir (réel) ──────┘
                 ◄── setup_stats, statuts, calibration ──
```

## 2. Construit et testé

**Socle** : schémas pydantic v2 et JSON Schema, `mypy --strict`, ruff, environ 190 tests hors ligne,
CI, garde-fou « aucun ordre » (`tests/test_guardrails.py`), `as_of` obligatoire partout.

**Données** : adaptateurs Twelve Data (5m, 1h), CSV de secours, FRED (CSV public), calendrier
manuel, stub futures ; Data Steward (trous, doublons, cotations hors séance, cohérence).

**Compute engine** : swings, BOS/CHoCH par unité de temps, pools de liquidité (EQH/EQL, PDH/PDL…)
avec statut intact / percé / balayé / cassé, profil TPO (POC, VAH, VAL), CVD **proxy**, sessions
et heure d'été, ATR, taux (pb), corrélations or / taux.

**Trading Desk** :
- 5 sous-agents : `macro-event-risk` (web : consensus), `gold-drivers` (web : banques centrales,
  ETF, COT, GVZ, géopolitique), `market-structure` (technique, liquidité, volume), `order-flow`
  (proxy + pédagogie), `contrarian`.
- Trading Director = session principale (`/plan-du-jour`) : validation des rapports, matrice des
  preuves par famille de données, brouillon, contradicteur, plan final, `check-plan`.
- Risk Manager consultatif (R:R, stop en ATR, blackout news, risque par lot) : WARN, BLOCK seulement
  si impossible.
- Rapport HTML une colonne (sections A à E), lisible sur iPhone.
- `/maj-intraday` (après une news) et `/journal-du-soir` (plan contre réalité, Brier).
- Exécuté en réel une fois : `docs/examples/run_2026-12-02/`.

**Quant Research** : moteur de backtest des 4 setups, rejeu historique (Phase 5, 21 jours),
protocole Phase 5b pré-enregistré, découpage chronologique, walk-forward, bootstrap, Brier et BSS,
moteur de catalogue qui ne compte un trade que si toutes les conditions sont observées.

## 3. Prévu mais pas encore développé

| Fonction | Où en est-on |
|---|---|
| Calendrier économique automatique | Saisie manuelle (`config/calendar_manual.yaml`). En rejeu, il est vide pour les dates passées. |
| Consensus des publications | Recherché par le Macro Analyst sur le web en réel ; **impossible à tester en rejeu** (le web renvoie l'information d'aujourd'hui). |
| Volume réel / order flow centralisé | Stub futures GC/MGC (Databento) non branché ; tout le volume est un proxy. |
| Spread bid/ask réel | Non disponible (hypothèse de 20 points). |
| Agent « quantitatif » dans le Desk | Les statistiques existent (code) mais aucun agent ne les commente au quotidien. |
| Suivi intraday déclenché par le marché | `/maj-intraday` existe mais se lance à la main. |
| Lancement automatique à 07:00 et envoi sur iPhone | Phase 6. |
| Tableau de bord des runs | Phase 6 (optionnel). |
| Journal tenu au fil des jours réels | L'outil existe ; il n'y a qu'un jour réel. |

## 4. Mis de côté ou abandonné

| Élément | Raison |
|---|---|
| OANDA, MT5 Python | Pas d'API pour le compte démo / Windows uniquement. |
| Clé FRED | Remplacée par le CSV public (même données). |
| Retest après BOS | **Quarantaine** : R moyen négatif sur toutes les périodes. Code et résultats conservés. |
| Confiance directionnelle < 50 % | Interdite depuis la v1.1 (incohérente, Phase 5). |
| Toute exécution, même papier | Exclue par principe. |

**Point de vigilance** : en Phase 5b, le plan v1.1 limite le Director aux setups du catalogue,
**sans prix libres ni zones de scalping**, pour que chaque scénario soit vérifiable par le code.
C'est une contrainte **du laboratoire**. Le Desk conserve le plan v1.0 (scénarios libres, zones de
scalping) ; la cible est un plan qui contient les deux, chaque scénario étiqueté
« testé (statistique du labo) » ou « non testé (jugement des agents) ».

## 5. Architecture cible

1. **Données** : prix 5m/1h, FRED, calendrier automatique, futures GC/MGC (volume, delta réels).
2. **Compute engine** : inchangé, plus les modules volume réel quand la donnée existe.
3. **Trading Desk** :
   - matin : analystes en parallèle avec recherche web → matrice → Director → contradicteur →
     Risk Manager → rapport (biais calibré, niveaux, scénarios conditionnels testés et non testés,
     plans de scalping, fenêtres à éviter) ;
   - intraday : réévaluation après news ou franchissement d'un niveau clé ;
   - soir : journal (plan contre réalité).
4. **Quant Research** : backtest, rejeu, calibration, comparaisons A/B/C, ablations, statuts du
   catalogue ; il exploite le journal réel, qui devient avec le temps le meilleur échantillon
   (avec web, sans look-ahead puisqu'écrit avant les faits).
5. **Boucle** : le labo publie `setup_stats`, statuts et calibration dans le Desk ; le Desk ne
   présente un chiffre de probabilité que s'il vient du labo.
6. **Automatisation** (Phase 6) : lancement planifié, notification iPhone. Toujours aucune exécution.

## 6. Place de la Phase 5b

La Phase 5b est un travail **du laboratoire**. Elle répond à : « le bureau multi-agents
apporte-t-il plus qu'une règle simple, et quels setups ont un avantage mesurable ? ».

- Elle ne supprime aucun agent ni aucune commande du Desk.
- Ses limites : rejeu **sans web**, donc le Macro Analyst et le Gold Drivers Analyst y sont
  amputés de leur principale valeur ; `gold-drivers` et `order-flow` ne sont pas dans le système C
  testé. Un résultat négatif de C ne prouverait donc **pas** que le Desk complet est inutile, mais
  seulement que la partie testable hors ligne n'ajoute rien de mesurable.
- Ses sorties alimentent le Desk : statuts des setups, probabilité statistique, règle de
  confiance calibrée, et ce qu'il faut afficher comme « testé » ou « jugement ».
- La mesure de la valeur du web (consensus, actualité) ne peut se faire qu'en **réel**, par le
  journal du soir tenu jour après jour.
