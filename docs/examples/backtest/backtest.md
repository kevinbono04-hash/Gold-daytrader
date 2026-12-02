# Backtest des setups XAU/USD

Période : 01/06/2026 → 02/12/2026 (36492 barres 5m) ; hors échantillon depuis le 02/10/2026.
Source : twelvedata:XAU/USD:M5 (history_XAUUSD_M5.csv.gz). Seuil de significativité : 30 trades et IC 95 % du R moyen excluant 0.

| Setup | Trades | Gain % (IC 95 %) | R moyen (IC 95 %) | Total R | DD max R | Hors échantillon | Grille positive | Verdict |
|---|---|---|---|---|---|---|---|---|
| eq_sweep | 51 | 43 % (30–57) | +0.02 (-0.28 ; +0.36) | +1.2 | 4.9 | 19 tr., -0.10 R | 44 % | non significatif — FRAGILE |
| va_rejection | 133 | 37 % (29–45) | +0.13 (-0.18 ; +0.48) | +16.9 | 15.2 | 37 tr., -0.31 R | 100 % | non significatif |
| asia_break | 49 | 47 % (34–61) | +0.19 (-0.19 ; +0.55) | +9.1 | 7.2 | 11 tr., +0.43 R | 100 % | non significatif |
| bos_retest | 544 | 34 % (30–38) | -0.15 (-0.26 ; -0.04) | -82.9 | 88.9 | 187 tr., -0.21 R | 0 % | significatif négatif — FRAGILE |

## Hypothèses

- Entrée à la clôture de la barre de déclenchement, glissement 10 points à l'entrée et à la sortie
- Spread supposé 20 points par aller-retour (HYPOTHÈSE : pas de bid/ask dans la source)
- Stop prioritaire si stop et objectif sont touchés dans la même barre 5m
- Sortie forcée après 48 barres 5m ou avant un week-end
- Prix Twelve Data (agrégat OTC), pas ceux du broker de l'utilisateur

## eq_sweep

Paramètres de référence : {'eq_lookback_bars': 32.0, 'eq_tolerance_atr': 0.1, 'sweep_pen_atr': 0.05, 'reclaim_bars': 3.0, 'trigger_window_bars': 12.0, 'stop_buffer_atr': 0.1, 'target_r': 2.0}

R moyen par mois : 2026-06 +0.02 (9) · 2026-07 +0.05 (9) · 2026-08 +0.09 (6) · 2026-09 -0.00 (7) · 2026-10 +0.22 (10) · 2026-11 -0.21 (10)

## va_rejection

Paramètres de référence : {'pen_atr': 0.05, 'stop_buffer_atr': 0.1, 'min_rr': 1.0}

R moyen par mois : 2026-06 +0.30 (19) · 2026-07 +0.63 (22) · 2026-08 +0.17 (24) · 2026-09 +0.04 (29) · 2026-10 -0.29 (22) · 2026-11 +0.04 (15) · 2026-12 -1.07 (2)

## asia_break

Paramètres de référence : {'break_pen_atr': 0.05, 'window_minutes': 60.0, 'stop_buffer_atr': 0.1, 'target_r': 2.0}

R moyen par mois : 2026-06 -0.05 (7) · 2026-07 -0.20 (10) · 2026-08 +0.00 (8) · 2026-09 +0.52 (13) · 2026-10 +0.41 (4) · 2026-11 +0.20 (6) · 2026-12 +1.83 (1)

## bos_retest

Paramètres de référence : {'retest_window_bars': 16.0, 'retest_tol_atr': 0.1, 'fail_atr': 0.25, 'stop_buffer_atr': 0.1, 'target_r': 2.0}

R moyen par mois : 2026-06 -0.08 (91) · 2026-07 -0.26 (79) · 2026-08 +0.06 (87) · 2026-09 -0.21 (94) · 2026-10 -0.27 (98) · 2026-11 -0.14 (87) · 2026-12 -0.10 (8)
