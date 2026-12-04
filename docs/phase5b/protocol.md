# Phase 5b — Protocole pré-enregistré

> **Ce document est figé AVANT tout résultat de la Phase 5b.** Son commit Git fait foi
> d'horodatage. Toute modification ultérieure est interdite. Une déviation inévitable (panne
> de données, quota) sera ajoutée dans une section « Déviations » datée, jamais par réécriture.
> Les résultats de la Phase 5 (rejeu de novembre 2026, backtest juin–décembre 2026) sont
> conservés tels quels.

## 1. Question

Le système possède-t-il un avantage mesurable sur XAU/USD, et **les agents apportent-ils une
valeur au-delà de règles simples** ?

## 2. Données

- XAU/USD Twelve Data (agrégat OTC, plan gratuit « basic »), barres 5 minutes du 2023-11-01
  au 2026-12-02 06:00 UTC et barres 1 heure depuis 2023-06-01 ; séries FRED depuis 2023-01-01.
- Contrôle qualité préalable : couverture, doublons, cotations hors séance (retirées), sauts,
  cohérence 5m / 1H. Si le contrôle échoue, la période concernée est exclue et documentée.
- Aucune donnée de volume réel ; spread non disponible (hypothèse de coût ci-dessous).

## 3. Découpage chronologique

| Bloc | Période | Usage |
|---|---|---|
| Entraînement | 2023-11-01 → 2025-06-30 | choix des paramètres, taux de base |
| Validation | 2025-07-01 → 2026-02-28 | contrôle du choix, walk-forward |
| **Test final** | **2026-03-01 → 2026-12-01** | **une seule évaluation, rien n'est ajusté dessus** |

- **Walk-forward** (entraînement + validation) : fenêtre d'ajustement de 12 mois, évaluation
  sur les 3 mois suivants, pas de 3 mois.
- Règle de choix des paramètres par fenêtre : la combinaison de la grille (`config/setups.yaml`)
  au R moyen le plus élevé avec au moins 30 trades dans la fenêtre d'ajustement ; sinon le
  réglage de référence.
- Paramètres du test final : choisis par la même règle sur la fenêtre des 12 derniers mois avant
  le test (2025-03-01 → 2026-02-28).
- **Contamination déclarée** : la période juin–décembre 2026 (incluse dans le test) a été vue
  en Phase 5 (statistiques agrégées des setups, rejeu de 21 jours de novembre). Aucun
  paramètre n'y a été ajusté, mais la mise en quarantaine du retest après BOS a été décidée
  dessus. Les résultats seront donc **aussi** rapportés sur le sous-test **mars–mai 2026**,
  jamais examiné.

## 4. Définitions

- **Prix de référence** : dernière clôture 5m complète à 07:00 Paris. **Issue** : clôture à
  17:00 New York (fin de journée de trading). `y = 1` si l'issue est au-dessus du prix de
  référence, `0` sinon (égalité exclue).
- **Biais** ∈ {bullish, bearish, undecided}. **Confiance** `c` = probabilité estimée que le biais
  soit juste. Règle contrôlée par le code : biais directionnel ⇒ `c ≥ 50 %` ; si l'estimation
  est sous 50 %, le biais est `undecided`.
- **Probabilité de hausse** `p_up` : `c` si bullish, `1 − c` si bearish, `p0` si undecided.
- **p0** = fréquence des journées en hausse sur la période d'entraînement (climatologie).
- **Brier** = moyenne de `(p_up − y)²` sur **tous** les jours évalués (pas seulement les jours
  directionnels). **Référence** : la prévision climatologique constante `p0`.
  **Brier Skill Score** `BSS = 1 − Brier / Brier_ref`. IC à 95 % par bootstrap apparié (2 000
  tirages, graine 0).
- **Probabilité statistique** : calculée par le code uniquement (taux de réussite historique
  de la règle ou du setup sur l'entraînement), jamais saisie par un agent.
- **Décision** ∈ {bullish, bearish, neutral, no_trade}, distincte du biais.
- **Trade** : compté **uniquement** si le déclencheur ET toutes les confirmations obligatoires
  du setup du catalogue sont observés par le code, hors fenêtre d'abstention. Entrée à la
  clôture de la barre de confirmation, glissement 10 points à l'entrée et à la sortie, spread
  supposé 20 points (hypothèse), stop prioritaire si stop et objectif dans la même barre.
  Résultat en R après coûts.
- **Régimes** (calculés à la date, sans look-ahead) : volatilité = tercile de l'ATR 1D sur les
  120 jours précédents ; tendance = signe du rendement des 20 jours précédents (|r| < 1 ATR 1D
  → « plat »).

## 5. Systèmes comparés

- **A — règle naïve** : biais = tendance 4H si elle est égale à la tendance 1H, sinon undecided ;
  `c` = taux de réussite de cette règle sur l'entraînement (si < 50 % → undecided).
  Scénarios : tous les setups non quarantaines du catalogue compatibles avec le biais.
- **B — Director seul** (LLM) : lit uniquement `computed/*.json` ; produit un plan v1.1
  (catalogue uniquement).
- **C — multi-agents** (LLM) : macro-event-risk (sans web) + market-structure, Director,
  contradicteur, plan final v1.1.
- **Setups seuls** : chaque setup du catalogue évalué indépendamment sur toute la période.
- Le **retest après BOS** est en **quarantaine** : évalué et rapporté à part, jamais proposé.

## 6. Échantillons

- Étape 1 (déterministe) : A et setups sur tout le test (171 jours ouvrés) et en walk-forward.
- Étape 2 (LLM, coûteuse) : B et C sur **30 jours tirés au hasard** (graine 20261202) dans le
  test, hors journées du rejeu de novembre :
  2026-03-04, 03-13, 03-25, 03-27, 04-17, 04-24, 04-27, 04-30, 05-21, 05-27, 06-16, 06-22,
  06-24, 07-02, 07-17, 07-31, 08-06, 08-12, 08-24, 09-01, 09-03, 09-15, 09-18, 09-23, 09-24,
  10-13, 10-23, 10-28, 10-29, 10-30. A est aussi évalué sur ces 30 jours (comparaison appariée).
- **Ablations** (C sans macro, C sans structure, C sans contradicteur) : lancées **seulement**
  si C bat A ou B sur un critère principal (sinon il n'y a pas de valeur à décomposer).
- **Puissance** : sur 30 jours, l'IC à 95 % d'une précision est d'environ ±17 points ; seules
  de grandes différences entre A, B et C seront détectables. C'est annoncé avant les résultats.

## 7. Critères de réussite (figés)

- **S1 — avantage des scénarios** (test final) : au moins 30 trades confirmés, IC 95 % du R moyen
  après coûts entièrement > 0, profit factor > 1,1, et R moyen hors échantillon > 0 dans au
  moins 60 % des fenêtres walk-forward.
- **S2 — calibration** (test final) : BSS > 0 avec borne basse de l'IC 95 % > 0.
- **S3 — valeur des agents** (30 jours appariés) : C meilleur que A **et** que B, avec un IC 95 %
  de la différence appariée excluant 0, sur le Brier OU sur le R moyen par jour.
- Une précision directionnelle > 50 % n'est **jamais** suffisante à elle seule.

## 8. Décision finale (règle fixée d'avance)

1. **Avantage robuste** : S1 atteint (par A ou par un setup) ; l'usage comme générateur de
   scénarios est envisageable. L'architecture multi-agents n'est justifiée que si S3 est aussi
   atteint.
2. **Pas d'avantage démontré, outil utile** : S1 non atteint alors que le test contient au moins
   30 trades confirmés pour les setups principaux (le test avait la puissance de voir un effet).
3. **Données insuffisantes** : S1 non atteint ET moins de 30 trades confirmés pour chaque
   setup du test, ou contrôle qualité des données en échec → étudier des données de volume
   centralisées (futures COMEX GC/MGC).

## 9. Garde-fous

Aucun ordre automatique ; aucune prévision modifiée après coup (les plans sont écrits avant le
calcul des issues et leur empreinte SHA-256 est enregistrée) ; aucun look-ahead (tests de
troncature) ; aucune donnée inventée ; aucune significativité affirmée sans IC.

## Déviations

*(vide à la date d'enregistrement)*

- **2026-12-02, avant l'étape 1 — données** : contrôle qualité réussi (1,7 % de barres 5m
  manquantes sur 3 ans, 0 doublon, 0 barre incohérente, reconstruction 5m → 1H exacte sur
  18 266 heures). Panne du fournisseur du **14 au 17 avril 2025** (≈ 780 barres) : ces 4 jours
  sont **exclus** de l'évaluation journalière (période d'entraînement ; le test n'est pas touché).
  Résultat détaillé : `docs/phase5b/results/qc.json`.
- **2026-12-02, avant l'étape 1 — précision (pas un changement)** : lorsque la règle A est
  `undecided`, sa décision est `no_trade` (aucun setup du catalogue n'est « neutre ») ; elle n'a
  donc des scénarios que les jours directionnels.
- **2026-12-03, après l'étape 1 — erreur de décompte (pas un changement)** : la section 6
  annonçait « 171 jours ouvrés » pour le test. Le décompte exact des jours ouvrés avec données
  du 2026-03-01 au 2026-12-01 est **197**. La période, la règle et le code sont inchangés ; seul
  le chiffre annoncé était faux. Les 30 jours de l'étape 2 restent ceux tirés ci-dessus.
- **2026-12-03, pendant l'étape 2 — interruptions de quota** : la limite d'usage des agents LLM
  (fenêtre de 5 h) a interrompu plusieurs agents avant qu'ils n'écrivent leur fichier. Un agent
  interrompu n'a rien produit ; il est **relancé avec la même consigne** (même fichiers autorisés,
  même jour). Aucun plan déjà écrit n'a été régénéré ni retouché, et aucun résultat n'avait été
  calculé à ce moment (le calcul ne se fait qu'après le gel des plans).
- **2026-12-03, pendant l'étape 2 — correctif du chargeur (pas un changement de méthode)** :
  `director/io.py::load_run` plantait sur `computed/setup_stats.json` (fichier du labo, sans
  champ `module`). Il ignore désormais ces fichiers ; test ajouté
  (`test_load_run_ignores_non_compute_files`). Le contenu vu par les agents est inchangé.
- **2026-12-03, pendant l'étape 2 — détail du déroulé de C (précision)** : pour chaque jour,
  (1) l'agent `director-catalog` écrit `plan_C_draft.json` à partir des rapports
  `macro-event-risk` et `market-structure` et de la matrice des preuves ; (2) l'agent
  `contrarian` lit ce brouillon et écrit `agents/contrarian.json` ; (3) le **même** agent
  Director (même contexte, relancé par message) lit le contradicteur et écrit `plan_C.json`, en
  acceptant ou réfutant chaque objection. B et C n'ont jamais accès au plan de l'autre système.
  Seul `plan_C.json` est évalué ; le brouillon est conservé pour mesurer l'effet du contradicteur.
