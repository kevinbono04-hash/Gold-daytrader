# GOLD DESK — Phase 0 : audit du dépôt et architecture proposée

> Rédigé le 2026-12-04. Aucun fichier du moteur n'a été modifié pour cet audit.

## 1. Ce qui existe

| Élément | État | Où |
|---|---|---|
| Backend | **Python seul**, en ligne de commande (pas de serveur, pas d'API HTTP) | `gold_daytrader/` |
| Frontend | **Aucun**. Seul un rapport HTML statique une colonne est généré | `gold_daytrader/report/render.py` |
| Stockage | **Fichiers JSON par jour**, versionnés dans git. Pas de base de données | `runs/<date>/` |
| Contrats de données | **Modèles pydantic v2 + JSON Schema exportés** (vérifiés en CI) | `gold_daytrader/schemas/`, `schemas/json/*.json` |
| Tests | 198 tests hors ligne, mypy strict, ruff, CI GitHub sur Python 3.11 à 3.13 | `tests/`, `.github/workflows/` |
| Agents Claude | 6 fichiers d'agents et 3 commandes (matin, intraday, soir), exécutés dans Claude Code | `.claude/agents/`, `.claude/commands/` |
| Garde-fou « aucun ordre » | Test qui refuse les motifs d'exécution dans le code | `tests/test_guardrails.py` |

### Fichiers produits pour une journée (`runs/<date>/`)

| Fichier | Contenu | Modèle |
|---|---|---|
| `data_quality.json` | État des sources (ok / warn / fail), retards, trous | `DataQualityReport` |
| `computed/*.json` (9 modules) | structure, liquidité, profil TPO, order flow proxy, volatilité, sessions, corrélations, taux, calendrier | `COMPUTED_MODELS` |
| `agents/<agent>.json` | findings identifiés (MAC-01…), niveaux cités avec `source_ref`, statut, limites | `AgentReport` |
| `evidence_matrix.json` | preuves groupées par famille de données, sens, force | `EvidenceMatrix` |
| `plan_draft.json`, `plan.json`, `plan_update_N.json` | plan v1.2 : synthèse, niveaux clés, scénarios, désaccords | `Plan` |
| `risk_check.json` | R:R, stop en ATR, risque par lot, verdicts | `RiskCheckReport` |
| `scenario_labels.json` | TESTÉ / NON TESTÉ, avec période et limites | `ScenarioLabels` |
| `plan_freeze.json` | versions gelées et SHA-256 | `FreezeLog` |
| `tracking.json` | statuts et chronologie des scénarios, alertes de niveaux | `TrackingReport` |
| `decisions.jsonl` | décisions manuelles horodatées | `ManualDecision` |
| `journal.json` | plan contre réalité, Brier | `JournalEntry` |

Chaque niveau calculé (`ComputedLevel`) porte déjà : `id`, `price`, `kind`, `timeframe`, `time` (formation), `label`, `status` (intact, percé, balayé, cassé). Chaque module porte `status`, `method_notes` et ses sources horodatées. **La plupart des champs demandés par le cahier des charges existent déjà.**

## 2. Écarts entre le cahier des charges et l'existant

| Demande | Réalité | Conséquence |
|---|---|---|
| 10 agents | 6 agents ; News, Technical, Liquidity, Volume et Quant ne sont pas séparés ; le Risk Manager est du code | L'Analyst Room affiche les agents réels ; les autres apparaissent « non développé » (étape 3 du Desk) |
| Prix en temps réel | Twelve Data à la demande, pas de flux continu ; clé côté serveur uniquement | Il faut un petit relais serveur pour le prix et les bougies |
| Dollar | Pas de série en temps réel (FRED, indice large, avec retard) | Affiché « retardé » ou NOT FOUND |
| Calendrier, consensus, précédent, résultat | Calendrier manuel ; consensus par recherche web, souvent `not_found` | Étape 2 du Desk (calendrier automatique) avant une page Macro complète |
| ETF, COT | Seulement par l'agent `gold-drivers`, sur le web, quand il est lancé | Affiché seulement si présent |
| Volume, order flow | Aucun volume réel ; proxy souvent `not_available` | Affiché « indisponible », jamais simulé |
| Statut TERMINÉ | Le moteur dit OBJECTIF ATTEINT (≥ 1 objectif) et s'arrête quand tous sont atteints | Correspondance à figer : TERMINÉ = tous les objectifs atteints, ou stop après un objectif |
| TP3, timeframe par scénario | `targets` est une liste libre ; le timeframe est dans `trigger_rule` | Aucun changement de moteur nécessaire |
| Erreurs par agent dans le journal | Pas encore calculées | Étape 4 du Desk |
| Mises à jour automatiques | Le suivi se lance à la commande (`desk track`) | Phase 4 : planification nécessaire |

## 3. Graphique

- **TradingView Lightweight Charts** : licence Apache 2.0, gratuite, open source, avec obligation d'afficher l'attribution TradingView. Elle permet chandeliers, lignes de prix (`createPriceLine`), séries supplémentaires, crosshair, zoom, défilement et tactile. Les zones (rectangles) passent par des primitives personnalisées. **Recommandé.**
- **Advanced Charts** : soumis à une demande d'accès auprès de TradingView, avec conditions d'usage (en général un site public d'entreprise). À écarter pour un usage personnel tant que l'accès n'est pas confirmé.
- **Widget embarqué** : il affiche les données TradingView, pas les nôtres, et ne permet pas d'y poser nos niveaux. Ce n'est pas une intégration.
- **Données des bougies** : XAU/USD Twelve Data, la même source que le moteur, pour que les niveaux tombent sur les mêmes bougies.

## 4. Architecture proposée (compatible avec l'existant)

```
 Claude Code (sessions planifiées)          Python (inchangé)
 /plan-du-jour, /maj-intraday, /journal  →  compute, desk, risk, journal
                                             │ écrit runs/<date>/*.json
                                             ▼
                          NOUVEAU : python -m gold_daytrader.export  (lecture seule)
                          → web/data/<date>/desk.json  (un fichier par jour, + index.json)
                                             │ commit git
                                             ▼
 Hébergement statique privé ── application web (React + TypeScript + Lightweight Charts)
                                             ▲
            petit relais serveur (fonction) : prix + bougies Twelve Data, clé côté serveur
```

1. **Export en lecture seule** : un module Python ajouté à côté du moteur (`gold_daytrader/export/`) assemble les fichiers du jour en un objet `desk.json` décrit par un JSON Schema. Il ne fait **aucun calcul** : il recopie et relie (niveau → origine, méthode, timeframe, statut ; scénario → étiquette, suivi, risque). L'interface ne lit que ce fichier.
2. **Contrats** : `DailyPlan`, `Scenario`, `MarketLevel`, `AgentReport`, `MacroEvent`, `MarketObservation` et `JournalEntry` sont dérivés des modèles pydantic existants. Les types TypeScript sont **générés** depuis les JSON Schema, pour éviter deux définitions qui divergent.
3. **Frontend** : application statique (Vite + React + TypeScript), mobile d'abord, thème sombre. Données fictives en Phase 1, marquées « DONNÉES FICTIVES ».
4. **Relais de prix** : une fonction serveur minuscule qui garde la clé Twelve Data et ne fait que relayer le prix et les bougies. **Aucune route d'ordre**, et un test le vérifie.
5. **Historique** : plans gelés, versions et SHA-256 déjà dans git. L'application affiche l'empreinte, la recalcule et signale tout écart.
6. **Fraîcheur** : chaque bloc affiche l'heure de sa donnée et son statut (ok, retardé, NOT FOUND). Les séries FRED sont toujours marquées « J-1 ou plus ».

## 5. Points nécessitant ta décision

1. **Le dépôt GitHub est public.** Les plans, le journal et tes futures décisions manuelles (`runs/`) sont donc lisibles par tous. Je recommande de le **passer en privé** avant le journal réel. C'est un réglage GitHub que tu peux faire depuis l'app.
2. **Hébergement et accès privé**, trois options :
   - **(A, recommandée) Cloudflare Pages + Cloudflare Access + Worker de prix** : gratuit pour cet usage, connexion par e-mail, clé Twelve Data stockée comme secret du Worker. Il faut créer un compte Cloudflare (toi).
   - (B) Vercel (protection par mot de passe payante) ou Netlify : équivalent, moins avantageux.
   - (C) Page privée claude.ai (Artifact) : rien à héberger et visible sur iPhone, mais l'actualisation en direct et la clé de prix sont limitées. Utile pour la Phase 1 (prototype à valider), pas comme produit final.
3. **Actualisation des statuts (Phase 4)** : le suivi tourne en Python. Soit une session Claude planifiée (toutes les heures au plus, quelques milliers de tokens), soit une GitHub Action planifiée (sans Claude, gratuite, toutes les 5 à 15 minutes) qui lance `desk track` et commit `tracking.json`. **Recommandé : GitHub Action**, car c'est du code pur.
4. **Ordre des travaux** : faut-il d'abord terminer les étapes 2 à 4 du Desk (calendrier, agents séparés, journal par agent), dont dépendent Macro & News et l'Analyst Room ? Je propose de mener la Phase 1 (prototype sur données fictives) en parallèle, car elle ne touche pas au moteur.

## 6. Risques techniques

- Twelve Data, plan gratuit : 800 appels par jour et 8 par minute. Le relais doit mettre en cache, par exemple une requête par minute au plus.
- Pas de flux tick, ni de volume.
- Les zones sur Lightweight Charts demandent des primitives personnalisées ; le tactile se teste sur un vrai iPhone.
- Les sessions Claude sont éphémères : tout passe par git. Le site se reconstruit à chaque commit.
