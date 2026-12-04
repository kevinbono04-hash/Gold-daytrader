# Phase 5b — rapport final

> Protocole pré-enregistré : `docs/phase5b/protocol.md` (critères et règle de décision figés avant
> les résultats ; déviations datées en fin de protocole). Résultats bruts :
> `docs/phase5b/results/stage1.json`, `stage2.json`, empreintes `plans_manifest.json`.
> Résultats de la Phase 5 conservés tels quels.

## 1. Verdict

| Critère | Résultat | Atteint ? |
|---|---|---|
| **S1** avantage des scénarios (test, ≥ 30 trades, IC du R moyen > 0, PF > 1,1, walk-forward ≥ 60 %) | aucun setup ni la règle A : tous les IC du R moyen contiennent 0 | **non** |
| **S2** calibration (BSS > 0, borne basse de l'IC > 0) | règle A : BSS +0,010, IC [−0,015 ; +0,033] | **non** |
| **S3** valeur des agents (C meilleur que A **et** B, IC apparié excluant 0) | C − A Brier +0,003 [−0,005 ; +0,013] ; C − B Brier −0,0005 [−0,012 ; +0,009] | **non** |

**Conclusion de la règle fixée d'avance : n° 2 — « pas d'avantage démontré, outil utile ».**
S1 n'est pas atteint alors que le test contenait assez de trades pour voir un effet
(va_rejection 189, asia_break 95). Il ne s'agit donc pas d'un manque de données (conclusion 3).

**Ablations** : non lancées. Le protocole ne les prévoit que si C bat A ou B sur un critère
principal, ce qui n'est pas le cas.

## 2. Étape 1 — règle A et setups (test final, 197 jours)

| | Trades | R moyen après coûts (IC 95 %) | PF | Walk-forward > 0 |
|---|---|---|---|---|
| Règle A (biais 4H = 1H) | 71 | +0,09 [−0,22 ; +0,43] | 1,16 | — |
| va_rejection | 189 | +0,055 [−0,19 ; +0,31] | 1,08 | 3/5 |
| asia_break | 95 | +0,024 | 1,04 | 1/5 |
| eq_sweep | 41 | −0,093 | 0,83 | 2/5 |
| bos_retest (quarantaine) | 721 | −0,092 [−0,21 ; +0,03] | — | 0/5 |

- Règle A : 134 jours directionnels, 66 justes (49,3 %, IC [40,9 ; 57,6]). Brier 0,2525 contre
  0,2552 pour la climatologie.
- Sous-période mars–mai, sans chevauchement possible avec les données des phases précédentes :
  va_rejection −0,15 R (58 trades), asia_break −0,30 R, eq_sweep −0,43 R (9 trades).
- Régimes (règle A, exploratoire) : rien de stable. La précision varie de 36 % (marché plat) à 54 %
  (tendance baissière), et tous les IC contiennent 50 %.

## 3. Étape 2 — A / B / C sur 30 jours appariés

| | Jours directionnels | Justes | Brier | BSS (IC 95 %) | Décisions (haussier / baissier / neutre / pas de trade) | Scénarios proposés | Trades déclenchés |
|---|---|---|---|---|---|---|---|
| A règle | 20 | 15 | 0,2429 | +0,048 [−0,003 ; +0,097] | 12 / 8 / 0 / 10 | 60 | 10 (R total +0,06) |
| B Director seul | 10 | 8 | 0,2468 | +0,033 [−0,032 ; +0,090] | 0 / 6 / 7 / 17 | 20 | 2 (R total −0,83) |
| **C multi-agents** | 8 | 8 | 0,2463 | +0,035 [−0,003 ; +0,075] | 0 / 2 / 4 / 24 | 10 | **0** |

Différences appariées (IC 95 % par bootstrap) :

| | Brier (négatif = 1er meilleur) | R par jour (positif = 1er meilleur) |
|---|---|---|
| C − A | +0,0034 [−0,0052 ; +0,0128] | −0,002 [−0,27 ; +0,24] |
| C − B | −0,0005 [−0,0116 ; +0,0090] | +0,028 [−0,02 ; +0,10] |
| B − A | +0,0039 [−0,0069 ; +0,0160] | −0,030 [−0,31 ; +0,22] |

Lecture :
- **C s'abstient presque toujours** : 24 jours sur 30 sans trade, aucun trade déclenché. Avec si
  peu d'engagement, ses 8 biais justes sur 8 ne prouvent rien (IC [68 ; 100 %], et une précision
  seule n'est jamais suffisante, § 7 du protocole). Son Brier n'est pas meilleur que celui de la
  règle A.
- **Bruit d'échantillon** : sur ces 30 jours, la règle A est juste à 75 %, alors qu'elle ne l'est
  qu'à 49 % sur les 197 jours du test. Trente jours ne suffisent pas pour départager les systèmes,
  comme le protocole l'annonçait (± 17 points).
- B et C ont le même biais 26 jours sur 30 : les deux rapports d'agents testables hors ligne
  (macro sans web, structure) ajoutent peu à ce que le Director lit déjà dans les calculs.

### Effet du contradicteur (exploratoire, hors critères)

Le brouillon de C, écrit avant le contradicteur, a aussi été gelé et évalué.

- Le brouillon donnait 15 jours directionnels, dont 11 justes. Après contradicteur, il en reste
  8, tous justes. Le contradicteur a fait passer 7 biais à `undecided` : 4 étaient faux et 3 étaient
  justes.
- Brier : C final 0,2463 contre 0,2497 pour le brouillon (−0,0033, IC [−0,018 ; +0,010]).
- Seul trade du brouillon : 27 avril, perte de −1,04 R, évitée par le plan final.

Le contradicteur rend C plus prudent et un peu plus juste quand il s'engage, mais l'effet n'est
pas significatif sur 30 jours.

## 4. Ce qui a été fait (corrections, fichiers, tests)

- **Corrections** :
  - eq_sweep passait par une boucle O(N·P) qui bloquait l'étape 1. Il utilise maintenant une
    fenêtre glissante (bisect) : résultat identique, en 0,4 s.
  - `load_run` ignore les fichiers du labo (`setup_stats.json`).
- **Nouveau** :
  - commandes `python -m gold_daytrader.research freeze | stage2` ;
  - gel SHA-256 des 90 plans (B, C, brouillons C) **avant** tout calcul d'issue, commit
    `d54c16a` ;
  - `docs/architecture.md`.
- **Tests** : 179 tests hors ligne au vert, dont le chargeur et le gel (empreintes, refus d'un
  plan modifié après gel). `mypy --strict` et ruff passent.
- **Données des rejeux** : `runs/5b/<jour>/` contient pour chaque jour :
  - les calculs ;
  - la matrice des preuves ;
  - les rapports `macro-event-risk`, `market-structure` et `contrarian` ;
  - `plan_B.json`, `plan_C_draft.json` et `plan_C.json`.
- **Déviations** (datées dans le protocole) :
  - décompte du test (197 jours, et non 171) ;
  - relances après coupures de quota, sans régénérer aucun plan déjà écrit ;
  - correctif du chargeur ;
  - déroulé détaillé de C.

## 5. Limites

- **Rejeu sans web** : le Macro Analyst n'a ni consensus ni actualité, et le calendrier manuel est
  vide pour les dates passées. `gold-drivers` et `order-flow` ne font pas partie de C. Le test
  mesure donc la partie du bureau **testable hors ligne**, pas le bureau complet
  (`docs/architecture.md`, § 6).
- **Format de laboratoire** : le plan v1.1 limite le Director aux setups du catalogue. Comme
  aucun setup n'a d'avantage à l'entraînement (seul eq_sweep est très légèrement positif), un
  Director rationnel s'abstient. Ce format favorise mécaniquement le `no_trade`.
- **30 jours** : puissance faible ; seules de grandes différences étaient détectables.
- Données OTC Twelve Data : volume et delta sont des **proxys**, le spread est une hypothèse
  (20 points).

## 6. Ce que cela change pour le bureau (Trading Desk)

- Aucun setup du catalogue ne peut être présenté comme « validé ». Les statuts à afficher sont :
  - va_rejection, asia_break et eq_sweep : **exploratoires** ;
  - bos_retest : **quarantaine**.
- La confiance directionnelle reste proche du taux de base (≈ 52 %). Le rapport ne doit pas
  afficher plus que ce que le labo mesure.
- Le contradicteur garde sa place : il réduit les engagements faibles.
- La valeur propre du Desk (recherche web, consensus, actualité, scénarios libres, zones de
  scalping) **reste à mesurer en réel**, par le journal du soir tenu jour après jour. C'est le
  point 2 validé : plan avec scénarios « testé / non testé », calendrier automatique, journal réel.
