# Plan XAUUSD — 02/12/2026

## Avertissement

Plan généré le 02/12/2026 à 10:36 (Paris). Aide à la décision uniquement : aucun ordre n'est passé, l'exécution est 100 % manuelle.

Qualité des données : **DEGRADED**.

Risque configuré : 2.0 % par trade — élevé pour du scalping.

## Synthèse

Biais : **undecided** — confiance 30 %.

Une seule preuve fraîche et indépendante (groupe G7, structure XAU), contradictoire : 1D/4H baissiers contre 1H/15m/5m haussiers ; le 1H a basculé trois fois en ~29 h (objection CTR acceptée) : régime de range plutôt que tendance intraday. Groupes haussiers G4/G5 périmés, force 1, non vérifiés sur la page source ; GD-03 est de surcroît ambigu (sorties nord-américaines, objection acceptée). Taux : corrélation 'weak' (MAC-05), MAC-03 relève de l'interprétation et non du fait (objection acceptée, poids nul). Contrarian : scénario baissier depuis la zone actuelle ajouté (S4) ; invalidation de S1 déplacée hors de la valeur du jour ; condition d'invalidation déjà remplie avant as_of réécrite. Confiance maintenue à 30 % : les objections renforcent l'indécision, elles n'apportent pas de preuve indépendante.

## Scénarios

| Scénario | Zone | Déclenchement | Confirmation | Invalidation | Objectifs | R:R |
|---|---|---|---|---|---|---|
| S1 neutral | 3 595.50 – 3 642.50 | Prix aux bornes de la zone de valeur de la veille (VAL ou VAH) avec rejet : mèche au-delà de la borne puis clôture 15m de retour à l'intérieur | Clôture 5m suivante dans le sens du retour vers le POC de la veille, sans nouvel extrême | 3 571.30 | 3 610.50 | Risk Manager (phase 4) |
| S2 bullish | 3 620.05 – 3 620.05 | Retest du niveau du CHoCH haussier 1H tenu : clôture 15m au-dessus après le retest | BOS 5m au-dessus du plus haut Londres (clôture 5m au-dessus) | 3 611.32 | 3 642.50 / 3 677.28 | Risk Manager (phase 4) |
| S3 bearish | 3 642.50 – 3 642.50 | Rejet de la VAH de la veille : mèche au-dessus puis clôture 15m de retour en dessous | Clôture 15m sous le plus bas Londres (perte de la structure haussière intraday) | 3 657.13 | 3 610.50 / 3 588.60 | Risk Manager (phase 4) |
| S4 bearish | 3 628.18 – 3 628.18 | Rejet sous le plus haut Londres : mèche au-dessus puis clôture 15m de retour en dessous | Clôture 15m sous le niveau du CHoCH haussier 1H (perte du support intraday) | 3 642.50 | 3 601.50 / 3 571.30 | Risk Manager (phase 4) |

## Zones de scalping

- 3 595.50 – 3 595.50 (10:45–13:45 Paris) : Rejet + clôture 5m de retour au-dessus de la VAL de la veille
- 3 642.50 – 3 642.50 (10:45–13:45 Paris) : Rejet + clôture 5m de retour sous la VAH de la veille

## Événements et fenêtres interdites

- [macro] 03/12 16:00 ISM Services PMI (novembre 2026) — ajouté hors calendrier saisi, à vérifier — consensus : not_found — volatilité medium

## Niveaux clés (calculés)

- Profil prev_day (tpo) : VAL 3 595.50 · POC 3 610.50 · VAH 3 642.50
- Profil last_5_days (tpo) : VAL 3 512.50 · POC 3 567.50 · VAH 3 650.50
- Profil today_developing (tpo) : VAL 3 580.50 · POC 3 601.50 · VAH 3 613.50
- Tendances : 1D bearish · 4H bearish · 1H bullish · 15m bullish · 5m bullish
- Conflits : 1D bearish vs 1H bullish ; 1D bearish vs 15m bullish ; 1D bearish vs 5m bullish ; 4H bearish vs 1H bullish ; 4H bearish vs 15m bullish ; 4H bearish vs 5m bullish
- ATR : 1D 103.90 · 4H 40.40 · 1H 17.71 · 15m 7.28 · 5m 3.53 · range moyen 20 j 110.04

| Niveau | Prix |
|---|---|
| Plus haut asia | 3 619.81 |
| Plus bas asia | 3 571.30 |
| Plus haut london (en cours) | 3 628.18 |
| Plus bas london (en cours) | 3 611.32 |
| Plus haut de la veille | 3 677.28 |
| Plus bas de la veille | 3 588.60 |
| Clôture de la veille | 3 606.78 |
| Ouverture du jour (17:00 NY) | 3 606.50 |
| Plus haut semaine précédente | 3 689.08 |
| Plus bas semaine précédente | 3 426.48 |
| Ouverture de la semaine | 3 654.43 |

## Preuves

- Pour : MS-03, MAC-05, CTR-01
- Contre : GD-02, GD-03, MS-01, MS-02
- Groupes de preuves indépendants : bullish 2, neutral 3, unclear 1, mixed 1
- Conflit non résolu : G7 : structure 1D/4H baissière vs 1H/15m/5m haussière (MS-01, MS-02, MS-03)
- Conflit non résolu : Chiffres gold-drivers (GD-02, GD-03) issus d'extraits de recherche : pages gold.org non accessibles depuis la session
- Conflit non résolu : Heures ADP (02/12) et inscriptions chômage (03/12) non confirmées par une source officielle (MAC-07)
- Conflit non résolu : MS-04 (contrarian) : le PDL a-t-il été balayé ou accepté par en dessous ? Clôture 4H sous le niveau puis valeur construite dessous : lecture 'accepté' plus prudente
- Conflit non résolu : Saut de clôture M5 signalé par le Data Steward non daté : impossible de vérifier s'il coïncide avec la cassure du PDL (amélioration du Steward à faire)

## Analyses des agents

- **macro-event-risk** (degraded) : Aucun événement de rang 1 ou 2 dans le calendrier saisi sur 48 h ; le NFP (04/12, 14:30 Paris) est juste au-delà de l'horizon, et seul l'ISM Services de novembre (03/12, 16:00 Paris, à vérifier) a été ajouté. Taux réels 10 ans en hausse de 15 pb sur 20 séances et taux 2 ans en hausse de 13 pb, mais la corrélation or/taux est 'weak' sur toutes les paires (20 et 60 j) : les findings fondés sur les taux sont de force faible. Consensus introuvables (pages web non accessibles depuis la session) : aucune attente chiffrée n'est retenue.
- **gold-drivers** (degraded) : Les flux de fond disponibles restent porteurs mais datés : achats officiels Q3 2026 de 321 t (+42 % a/a, WGC) et entrées ETF mondiales de 2,7 Md$ en octobre 2026, données de plus d'un mois. La volatilité implicite (GVZCLS) est à 30,34 au 2026-11-30 (-1,44 sur 1 jour), sans historique suffisant pour les variations 5j/20j. COT, avoirs GLD/IAU, primes Asie récentes, géopolitique datée et fixings LBMA : not_found ; aucun constat ne justifie à lui seul un biais intraday.
- **market-structure** (degraded) : Structure en conflit : 1D et 4H baissiers (dernier BOS baissier 4H à 3588.6026), alors que 1H, 15m et 5m sont haussiers (CHoCH haussier 1H à 3620.05253 à 09:00 UTC, BOS haussier 5m à 3626.4126). Le plus bas de la veille (3588.6026) a été balayé puis repris en 5m. Liquidité intacte au-dessus au PDH 3677.28175 et au-dessous au plus bas asiatique 3571.30102 ; pas de biais directionnel unique, les zones listées ne comptent qu'avec une réaction confirmée par clôture.
- **order-flow** (degraded) : Un vrai CVD cumule, transaction par transaction, la différence entre volumes achetés et vendus à l'agression : il montrerait qui pousse le prix et révélerait des divergences (prix qui monte pendant que le delta baisse) ou des absorptions. Aujourd'hui, la source XAUUSD (OTC, proxy) ne fournit ni volume ni ticks, donc le CVD n'est pas calculable (computed/orderflow.json status not_available) et aucune lecture d'order flow, même proxy, ne peut être faite. Pour confirmer quoi que ce soit, il faudrait les données GC/MGC du CME listées en invalidations.
- **contrarian** (degraded) : Le brouillon (undecided, 30 %) est globalement solide : faits périmés G4/G5 écartés, G7 traité comme une seule preuve, confiance cohérente avec un seul groupe frais et contradictoire. Scénario sous-estimé : la continuation baissière depuis la zone actuelle, sans repasser par la VAH (aucun scénario court n'existe avant 3642.5), alors que le 1H haussier vient d'un CHoCH qui a déjà basculé trois fois en ~30 h. Deux défauts du plan : l'invalidation S1 au PDL 3588.6026 est à l'intérieur de la valeur du jour, et la condition « clôture 1H sous le PDL » est déjà remplie avant as_of (clôture 4H 3583.22361).

## Invalidation et abstention

- Plan invalidé si : Clôture 4H au-dessus du plus haut de la veille (remet en cause la structure baissière 4H)
- Plan invalidé si : Clôture 1H sous le plus bas asiatique APRÈS as_of (10:36 Paris) : sortie du range par le bas, S1 et S2 caducs
- S'abstenir si : Spread affiché par le broker > 40 points (non vérifiable automatiquement : pas de bid/ask)
- S'abstenir si : Entre 14:00 et 14:30 Paris si l'ADP est confirmé à 14:15
- S'abstenir si : Après 13:45 Paris : fin des fenêtres de scalping

## Limites des données

- xauusd_bars / spikes : 1 saut(s) de clôture > 15.0 × médiane (2.06)
- xauusd_bars / spread : bid/ask non fournis par la source
- xauusd_bars_h1 / spread : bid/ask non fournis par la source
- futures / xau_vs_gc : GC/MGC non disponible : écart XAUUSD vs GC non vérifié
- computed/orderflow : not_available — CVD non calculable : la source de prix ne fournit ni volume ni ticks
- computed/volume_profile : degraded — TPO (temps passé par prix) : la source ne fournit pas de volume
