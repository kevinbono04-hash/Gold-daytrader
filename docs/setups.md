# Setups — définitions opérationnelles (Phase 5)

Choisis pour correspondre à ce que le système calcule déjà (liquidité, profil, sessions,
structure). Tous les seuils sont dans `config/setups.yaml` ; le backtest fait varier les
paramètres marqués « grille » et note **fragile** un setup qui ne tient qu'avec un réglage.

## Règles communes de simulation

- Données : barres 5 minutes réelles (Twelve Data), barres 15 minutes reconstruites à partir
  d'elles. Une décision n'utilise **que des barres complètes** à son instant (pas de look-ahead).
- ATR : ATR de Wilder 14 sur 15 minutes, à la dernière barre 15m complète.
- Entrée : à la **clôture** de la barre de déclenchement, glissement inclus.
- Sortie : stop ou objectif touché sur les barres 5m suivantes ; si les deux le sont dans la
  même barre → **stop** (hypothèse prudente). Sortie forcée à la clôture après `max_hold_bars`
  barres 5m ou à la fermeture du vendredi.
- Coûts : glissement (`slippage_points`) à l'entrée et à la sortie, plus un spread supposé
  (`spread_assumption_points`, **hypothèse** : la source n'a pas de bid/ask).
- Un seul trade à la fois par setup. Résultat exprimé en **R** (multiples du risque initial).

## S-A — Sweep d'equal highs / equal lows (15m)

- **Pool** : ≥ 2 swing highs 15m confirmés (fractale n = 3) dans les `eq_lookback_bars`
  dernières barres, écart ≤ `eq_tolerance_atr` × ATR. Niveau L = le plus haut des sommets.
- **Sweep** : une barre 15m dépasse L d'au moins `sweep_pen_atr` × ATR puis une clôture 15m
  repasse sous L dans cette barre ou les `reclaim_bars` − 1 suivantes.
- **Déclenchement** : première clôture 5m sous le plus bas de la barre de sweep, dans les
  `trigger_window_bars` barres 5m qui suivent la réintégration.
- **Invalidation (stop)** : plus haut du sweep + `stop_buffer_atr` × ATR.
- **Objectif** : `target_r` × risque. Symétrique en achat sous des equal lows.

## S-B — Rejet de la zone de valeur de la veille (15m)

- **Référence** : profil TPO de la journée de trading précédente (cases de 1 $, 70 %) → VAL, POC, VAH.
- **Déclenchement** : première barre 15m de la journée dont le plus haut dépasse VAH de
  `pen_atr` × ATR et qui **clôture sous VAH** → vente à cette clôture (symétrique sous VAL).
- **Stop** : plus haut de la barre + `stop_buffer_atr` × ATR.
- **Objectif** : POC de la veille ; trade ignoré si le POC donne un R:R < `min_rr`.
  Au plus un trade par côté et par jour.

## S-C — Cassure du range asiatique à l'ouverture de Londres (15m)

- **Range** : plus haut / plus bas de la session Asie (09:00–15:00 Tokyo).
- **Déclenchement** : première clôture 15m au-delà du plus haut (ou plus bas) asiatique de
  plus de `break_pen_atr` × ATR, pendant les `window_minutes` premières minutes de Londres.
- **Stop** : extrême opposé de la barre de cassure ± `stop_buffer_atr` × ATR.
- **Objectif** : `target_r` × risque. Un trade par jour au plus.

## S-D — Retest après cassure de structure (15m → 5m)

- **Cassure** : BOS ou CHoCH 15m (clôture au-delà du dernier swing confirmé, fractale n = 3).
- **Retest** : dans les `retest_window_bars` barres 15m suivantes, une barre 5m revient à
  moins de `retest_tol_atr` × ATR du niveau cassé.
- **Déclenchement** : clôture 5m de nouveau du bon côté du niveau après le retest.
  Annulé si une clôture 5m franchit le niveau de plus de `fail_atr` × ATR avant l'entrée.
- **Stop** : extrême du retest ∓ `stop_buffer_atr` × ATR. **Objectif** : `target_r` × risque.

## Lecture des résultats

- Moins de `min_occurrences_significant` (30) trades → **non significatif**, quel que soit le résultat.
- Significatif seulement si l'intervalle de confiance à 95 % du R moyen exclut 0.
- **Fragile** si moins de 60 % des réglages de la grille ont un R moyen positif.
- Stabilité : R moyen par mois et comparaison 4 premiers mois / 2 derniers mois (hors échantillon).
