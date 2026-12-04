# Plan XAUUSD — 04/12/2026

## Signaux du jour

Conditions, pas des prévisions. NON TESTÉ = aucune statistique ne valide le scénario. Exécution manuelle uniquement ; vérifier la clôture sur le graphique du broker (léger écart de prix possible).

Plan plan_update_1.json (données au 04/12 14:49 Paris) ; prix de référence 3709.51 ; bougies XAU/USD Twelve Data (spot OTC, pas de volume)

## Signal S1 · BUY — NON TESTÉ

État : **TP2 ATTEINT à 18:15** · actif dès le gel → fin de séance (heure de Paris) · **AUCUNE ENTRÉE (scénario terminé ou mouvement consommé)**

- **Entrée confirmée** : BUY seulement après clôture 15m au-dessus de 3712.50. Clôtures 15m à :00, :15, :30 et :45 (heure de Paris).
- **Entrée anticipée** : aucune prévue
- **Confirmation** : clôture 1h au-dessus de 3712.50 (à chaque heure pile). Clôture 1H au-dessus de 3712.50 ; pas de clôture 15m revenue sous 3703.98.
- **Stop** : 3 701.50 (11.2 $, 0.89 × ATR 15m). avant l'entrée : clôture 5m sous 3701.50 → idée annulée ; après l'entrée : stop à 3701.50.
- **Objectifs** : TP1 3 733.67 (R:R 1.88) · TP2 3 752.91 (R:R 3.6). Risk Manager : WARN (ne pas entrer pendant : 14:15–14:45 Employment Situation (NFP) (rang 1))
- **Ne pas entrer** : pendant 14:15–14:45 Employment Situation (NFP) (rang 1) (heure de Paris) ; si le prix a déjà atteint 3733.67 (T1) avant le déclenchement : mouvement consommé ; si le statut n'est plus « EN ATTENTE » ou « ZONE ATTEINTE » (déjà déclenché, invalidé ou expiré) ; si les données ont plus de 10 minutes de retard (aucune confirmation sur donnée périmée)
- **Après TP1** : —
- **Expiration** : fin de séance
- **Gestion** : Stop sous 3701.5 (bas de la zone de passage). Au premier objectif (clôture de la veille), stop au point mort. Taille réduite : journée au-delà de l'ADR, ATR 5m élevé.

## Signal S2 · SELL — NON TESTÉ

État : **INVALIDÉ à 18:15** · actif dès le gel → fin de séance (heure de Paris) · **AUCUNE ENTRÉE (scénario terminé ou mouvement consommé)**

- **Entrée confirmée** : SELL seulement après clôture 15m sous 3701.50. Clôtures 15m à :00, :15, :30 et :45 (heure de Paris).
- **Entrée anticipée** : aucune prévue
- **Confirmation** : clôture 1h sous 3703.98 (à chaque heure pile). Clôture 1H sous 3703.98.
- **Stop** : 3 733.67 (32.37 $, 2.57 × ATR 15m). avant l'entrée : clôture 5m au-dessus de 3733.67 → idée annulée ; après l'entrée : stop à 3733.67.
- **Objectifs** : TP1 3 658.45 (R:R 1.33) · TP2 3 654.50 (R:R 1.45). Risk Manager : WARN (R:R 1.33 vers le 1er objectif < 1.5 ; ne pas entrer pendant : 14:15–14:45 Employment Situation (NFP) (rang 1))
- **Ne pas entrer** : pendant 14:15–14:45 Employment Situation (NFP) (rang 1) (heure de Paris) ; si le prix a déjà atteint 3658.45 (T1) avant le déclenchement : mouvement consommé ; si le statut n'est plus « EN ATTENTE » ou « ZONE ATTEINTE » (déjà déclenché, invalidé ou expiré) ; si les données ont plus de 10 minutes de retard (aucune confirmation sur donnée périmée)
- **Après TP1** : —
- **Expiration** : fin de séance
- **Gestion** : Contre la lecture de la news : taille réduite. Invalidation au-dessus de la clôture de la veille 3733.67 (assez loin du prix pour ne pas tomber sur le bruit) ; stop large, donc taille d'autant plus petite. Au premier objectif, stop au point mort.

## A. Direction du jour

Biais **undecided** — confiance **50 %**.

Prix de référence **3 709.51** (dans la zone de valeur de la veille).

Indécis à 50 %. La news a ramené le prix au-dessus du CHoCH 1D (3703.98) et du haut de la zone de valeur du jour, mais la journée a déjà dépassé son amplitude moyenne : la suite peut être une continuation vers la liquidité acheteuse (3752.91 puis 3776.15) ou un retour dans la zone 3654–3658. Rien ne permet de trancher avant une clôture.

Mise à jour après le NFP (v2). Ce qui a changé depuis v1 : (1) les deux scénarios du matin ont été invalidés avant la news par des clôtures 5m (S2 à 13:50, S1 à 14:05 Paris) : leurs invalidations étaient collées au prix, erreur de construction reconnue ; (2) NFP publié : payrolls -6 000, chômage 4,0 %, révisions en baisse (MAC-11, MAC-12), consensus not_found, donc la surprise n'est pas mesurable ; (3) le prix a bondi au-dessus du CHoCH 1D 3703.98 (MS-03) mais le range du jour dépasse déjà l'ADR20 (MS-07) et la zone autour du prix est une zone de passage TPO, pas d'acceptation (MS-08). Lecture haussière de la news (MAC-14, force 1) contre extension déjà consommée : non tranché. Une seule famille de données (bougies XAU/USD) pour la structure ; pas de volume, pas de réaction des taux sourcée.

_04/12/2026 14:49 Paris — données DEGRADED — directions uniquement : aucun ordre, la taille et l'exécution restent ta décision._

- **Macro** : NFP novembre (BLS) : -6 000 emplois, chômage 4,0 %, salaire horaire +0,2 % m/m, révisions de septembre et octobre en baisse. Consensus not_found : l'écart aux attentes n'est pas établi. Un rapport faible est en général lu comme favorable à l'or (hypothèse, MAC-14), non confirmé par une source de marché.
- **Technique multi-unités de temps** : 1D, 4H, 15m et 5m haussiers ; 1H encore baissier jusqu'à la clôture de sa bougie de 15:00 Paris. Prix dans une zone de passage (LVN 3701.5 / 3705.5), sous l'ouverture du jour 3734.75 et la clôture de la veille 3733.67.
- **Dollar et taux** : Pas de réaction des taux ni du dollar sourcée après la publication ; données FRED arrêtées au 2 décembre.
- **Événements** : Plus de publication de rang 1 aujourd'hui dans le calendrier. Volatilité élevée après la news : ATR 15m 12.61, ATR 5m 9.90.
- Élément contraire : Le 1H reste baissier (CHoCH 3646.57) tant que la bougie 1H de la news n'a pas clôturé (MS-02).
- Élément contraire : Réaction des taux et du dollar au NFP : non trouvée (macro degraded).
- Lecture invalidée si : Nouvelle publication de rang 1 avant la clôture US
- Lecture invalidée si : Données de prix en échec (Data Steward failed)

## B. Agenda et fenêtres à éviter

Fixings LBMA (Paris) : AM 11:30, PM 16:00

- 2026-12-04 14:30 — **Employment Situation (NFP)** (rang 1) — consensus : not_found — éviter 14:15–14:45
- 04/12 14:30 — **Employment Situation (NFP) - novembre 2026 [publié]** (rang 1, ajouté par l'agent macro) — consensus : not_found — éviter 14:15–14:45
- Fenêtres du jour : 14:15–14:45 Employment Situation (NFP) (rang 1)

| Session | Paris | État | Haut | Bas |
|---|---|---|---|---|
| asia | 01:00–07:00 | done | 3 752.91 | 3 644.31 |
| london | 09:00–17:30 | in_progress | 3 712.50 | 3 631.08 |
| new_york | 14:00–23:00 | in_progress | 3 712.50 | 3 631.23 |

## C. Niveaux à surveiller

**Niveaux retenus par le Director** (prix calculés par le code) :

Carte complète des niveaux calculés :

- **3 734.75** — Ouverture du jour — importance haute (+2.0 ATR15m) : Prix d'ouverture 17:00 NY ; le prix reste en dessous.
- **3 712.50** — Plus haut de la séance US — importance haute (+0.2 ATR15m) : Sommet de la bougie de la news ; déclencheur haussier.
- **3 703.98** — CHoCH haussier 1D — importance haute (-0.4 ATR15m) : Le prix est revenu au-dessus après la news.
- **3 701.50** — LVN 5 jours (TPO) — importance haute (-0.6 ATR15m) : Bas de la zone de passage ; déclencheur baissier.
- **3 776.15** — Plus haut de la veille (PDH) — importance moyenne (+5.3 ATR15m) : Liquidité acheteuse externe intacte.
- **3 752.91** — Plus haut Asie — importance moyenne (+3.4 ATR15m) : Liquidité acheteuse intacte la plus proche, aussi swing haut 1H.
- **3 733.67** — Clôture de la veille — importance moyenne (+1.9 ATR15m) : Premier objectif d'une continuation.
- **3 658.45** — CHoCH haussier 15m — importance moyenne (-4.0 ATR15m) : Origine du retournement 15m ; une clôture dessous l'annule.
- **3 654.50** — POC 5 jours (TPO) — importance moyenne (-4.4 ATR15m) : Prix le plus fréquenté des 5 derniers jours (temps, pas volume).
- Tendances : 1D bullish · 4H bullish · 1H bearish · 15m bullish · 5m bullish
- Conflits : 1D bullish vs 1H bearish ; 4H bullish vs 1H bearish ; 1H bearish vs 15m bullish ; 1H bearish vs 5m bullish
- Profil prev_day (TPO) : VAL 3 666.50 · POC 3 756.50 · VAH 3 776.50
- Profil last_5_days (TPO) : VAL 3 606.50 · POC 3 654.50 · VAH 3 678.50
- Profil today_developing (TPO) : VAL 3 631.50 · POC 3 638.50 · VAH 3 704.50
- Liquidité equal_lows 3 726.11 : broken (internal)
- Liquidité equal_highs 3 678.36 : broken (internal)
- Liquidité prev_day_high 3 776.15 : intact (external)
- Liquidité prev_week_high 3 689.08 : broken (external)
- Liquidité prev_day_low 3 636.67 : broken (external)
- Liquidité prev_week_low 3 426.48 : intact (external)
- Liquidité asia_high 3 752.91 : intact (internal)
- Liquidité asia_low 3 644.31 : broken (internal)
- ATR : 1D 106.65 · 4H 42.20 · 1H 18.71 · 15m 12.61 · 5m 9.90 · range moyen 20 j 110.37

| Niveau | Prix | Écart $ | Écart ATR15m |
|---|---|---|---|
| VAH prev_day | 3 776.50 | +66.99 | +5.3 |
| Plus haut de la veille / Swing haut 4H (03/12 10:00 UTC) | 3 776.15 | +66.64 | +5.3 |
| POC prev_day | 3 756.50 | +46.99 | +3.7 |
| Plus haut asia | 3 752.91 | +43.40 | +3.4 |
| Ouverture du jour (17:00 NY) | 3 734.75 | +25.24 | +2.0 |
| Clôture de la veille | 3 733.67 | +24.16 | +1.9 |
| Equal lows 15m (2 touches) | 3 726.11 | +16.60 | +1.3 |
| Plus haut london (en cours) / Plus haut new_york (en cours) | 3 712.50 | +2.99 | +0.2 |
| **▶ PRIX DE RÉFÉRENCE** | 3 709.51 |  |  |
| VAH today_developing | 3 704.50 | -5.01 | -0.4 |
| Swing haut 1D (29/11 22:00 UTC) / Dernier CHOCH haussier 1D | 3 703.98 | -5.53 | -0.4 |
| Plus haut semaine précédente | 3 689.08 | -20.43 | -1.6 |
| Equal highs 1H (3 touches) / Dernier CHOCH haussier 4H | 3 678.36 | -31.15 | -2.5 |
| VAL prev_day | 3 666.50 | -43.01 | -3.4 |
| Dernier CHOCH haussier 15m | 3 658.45 | -51.06 | -4.0 |
| Ouverture de la semaine | 3 654.43 | -55.08 | -4.4 |
| Dernier CHOCH haussier 5m | 3 652.62 | -56.89 | -4.5 |
| Dernier CHOCH baissier 1H | 3 646.57 | -62.94 | -5.0 |
| Plus bas asia | 3 644.31 | -65.20 | -5.2 |
| POC today_developing | 3 638.50 | -71.01 | -5.6 |
| Plus bas de la veille | 3 636.67 | -72.84 | -5.8 |
| VAL today_developing | 3 631.50 | -78.01 | -6.2 |
| Plus bas new_york (en cours) | 3 631.23 | -78.28 | -6.2 |
| Plus bas london (en cours) / Swing bas 1H (04/12 08:00 UTC) | 3 631.08 | -78.43 | -6.2 |
| Plus bas semaine précédente | 3 426.48 | -283.03 | -22.4 |

## D. Scénarios

Entrée de référence = bord de zone le moins favorable, glissement inclus. Le risque par lot est une information : la taille reste ta décision.

**TESTÉ** = résultats historiques disponibles (période et limites indiquées), pas une stratégie rentable. **NON TESTÉ** = hypothèse des agents, sans avantage statistique démontré.

- S1 — ⚠️ WARN ne pas entrer pendant : 14:15–14:45 Employment Situation (NFP) (rang 1)
- S1 — gestion du risque : Stop sous 3701.5 (bas de la zone de passage). Au premier objectif (clôture de la veille), stop au point mort. Taille réduite : journée au-delà de l'ADR, ATR 5m élevé.
- S2 — ⚠️ WARN R:R 1.33 vers le 1er objectif < 1.5
- S2 — ⚠️ WARN ne pas entrer pendant : 14:15–14:45 Employment Situation (NFP) (rang 1)
- S2 — gestion du risque : Contre la lecture de la news : taille réduite. Invalidation au-dessus de la clôture de la veille 3733.67 (assez loin du prix pour ne pas tomber sur le bruit) ; stop large, donc taille d'autant plus petite. Au premier objectif, stop au point mort.
- S'abstenir si : Entre 14:15 et 14:45 Paris (publication NFP, rang 1).
- S'abstenir si : Tant que le prix reste entre 3636.67 et 3666.5 : pas de scénario, la zone de valeur des 5 jours est un aimant sans direction.
- S'abstenir si : Si une bougie 5m de réaction au NFP dépasse l'ATR 1H calculé (19.03) : attendre une clôture 15m avant toute lecture.

| Scénario | Classement | Suivi | Zone | Déclencheur | Confirmation | Invalidation | Objectifs | R:R | Stop | Risque / lot | Risk Manager |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 bullish | NON TESTÉ | OBJECTIF ATTEINT (confirmation observée) | 3 703.98 – 3 712.50 | Clôture 15m au-dessus de 3712.50 (plus haut de la séance US). | Clôture 1H au-dessus de 3712.50 ; pas de clôture 15m revenue sous 3703.98. | 3 701.50 | 3 733.67 / 3 752.91 | 1.88 / 3.60 | 11.20 $ (0.89 ATR15m) | 1 120.37 $ | ⚠️ WARN |
| S2 bearish | NON TESTÉ | INVALIDÉ (confirmation non observée) | 3 701.50 – 3 703.98 | Clôture 15m sous 3701.5 (retour sous la zone de passage et sous le CHoCH 1D). | Clôture 1H sous 3703.98. | 3 733.67 | 3 658.45 / 3 654.50 | 1.33 / 1.45 | 32.37 $ (2.57 ATR15m) | 3 236.51 $ | ⚠️ WARN |

## Plan intraday

Attendre une clôture 15m hors de la zone 3701.5–3712.50. Au-dessus de 3712.50 : continuation possible vers 3733.67 / 3734.75 (clôture de la veille et ouverture du jour). Sous 3701.5 : retour possible vers 3658.45 / 3654.5. Entre les deux : rien. Taille réduite : journée au-delà de l'ADR.

Suivi par le code jusqu'à 18:15 Paris (plan_update_1.json).

- 14:55 — S1 zone atteinte à 3 712.34
- 15:15 — S1 déclenché à 3 728.86 (clôture 15m)
- 15:45 — S1 objectif atteint à 3 733.67 (T1)
- 16:00 — S1 confirmé à 3 727.04
- 17:10 — S1 objectif atteint à 3 752.91 (T2)
- 14:55 — S2 zone atteinte à 3 712.34
- 16:40 — S2 invalidé avant déclenchement à 3 733.70 (clôture 5m)
- 14:55 — touche Plus haut de la séance US 3 712.50 (importance haute)
- 14:55 — touche CHoCH haussier 1D 3 703.98 (importance haute)
- 14:55 — approche LVN 5 jours (TPO) 3 701.50 (importance haute)
- 15:15 — approche Ouverture du jour 3 734.75 (importance haute)
- 15:15 — approche Clôture de la veille 3 733.67 (importance moyenne)
- 15:45 — touche Clôture de la veille 3 733.67 (importance moyenne)
- 16:50 — touche Ouverture du jour 3 734.75 (importance haute)
- 17:05 — approche Plus haut Asie 3 752.91 (importance moyenne)
- 17:10 — touche Plus haut Asie 3 752.91 (importance moyenne)
- 14:59 — décision manuelle (S1) : Position(s) placée(s) par l'utilisateur ; S1 déclaré ouvert et en cours (prix d'entrée et taille non communiqués)

## E. Confrontation des agents et limites

- **Désaccord — Suite de la news** : MAC-14 : rapport faible, lecture haussière pour l'or (hypothèse, force 1) | MS-07 : range du jour déjà au-delà de l'ADR20, extension consommée → Non tranché : deux scénarios symétriques, déclenchés seulement par une clôture 15m.
- **Désaccord — Structure 1H** : MS-03 : le court terme se réaligne sur 1D/4H | MS-02 : 1H encore baissier → Non tranché avant la clôture 1H de 15:00 Paris.
- Preuves pour : MS-03, MAC-14
- Preuves contre : MS-02, MS-07
- Groupes de preuves indépendants : bullish 2, unclear 1
- **macro-event-risk** (degraded) : NFP novembre 2026 publié par le BLS à 14:30 Paris : emploi non agricole -6 000 (« essentiellement inchangé »), chômage 4,0 %, salaire horaire +0,2 % sur le mois et +3,0 % sur 12 mois, avec septembre et octobre révisés en baisse (-57 000 et -21 000). Comme le consensus n'a pas été vérifié, aucun écart au consensus n'est établi, et la réaction des taux et du dollar n'est pas sourcée. Lecture : marché du travail faible, ce qui soutient plutôt l'or, mais la corrélation or/taux est faible : conviction basse.
- **market-structure** (degraded) : Conflit de timeframes : 1D, 4H, 15m et 5m haussiers, 1H toujours baissier (sa dernière barre complète date de 13:00 UTC, l'impulsion de 13:35-13:45 UTC n'y est pas encore). Le prix de référence 3709.5085 (13:45 UTC) est repassé au-dessus du CHoCH 1D 3703.97807 et de la VAH TPO du jour 3704.5, dans la zone de valeur de la veille, sous l'ouverture du jour 3734.75219 ; la liquidité acheteuse intacte est au-dessus (asia_high 3752.9085, pdh 3776.14984). Pas de biais net tant que le 1H n'a pas confirmé : le rebond doit tenir la grappe 3701.5-3705.5 en clôture 15m.
- Données — xauusd_bars / spikes : 1 saut(s) de clôture > 15.0 × médiane (1.93) : 04/12 13:30 UTC (écart 54.03)
- Données — xauusd_bars / spread : bid/ask non fournis par la source
- Données — xauusd_bars_h1 / spread : bid/ask non fournis par la source
- Données — futures / xau_vs_gc : GC/MGC non disponible : écart XAUUSD vs GC non vérifié
- computed/orderflow : not_available — CVD non calculable : la source de prix ne fournit ni volume ni ticks
- computed/volume_profile : degraded — TPO (temps passé par prix) : la source ne fournit pas de volume
- Rappel : rappel : 2.0 % par trade configuré — élevé pour du scalping
- Rappel : rappel : 4 trades maximum par jour (suivi réel en phase 5)
- Rappel : rappel : perte journalière maximale 4.0 %
- spread non vérifiable (pas de bid/ask) : vérifier sur le broker qu'il est ≤ 40 points
