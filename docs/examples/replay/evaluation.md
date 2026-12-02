# Évaluation du système (rejeu)

Période 2026-11-03 → 2026-12-01 — 21 jours. Biais : bearish 8, bullish 4, undecided 9

## Calibration de la confiance

Brier moyen : 0.3062 sur 12 jours directionnels (référence 50 % : 0.25).

| Confiance | Jours | Confiance moyenne | Taux de réussite |
|---|---|---|---|
| 0–40 % | 0 | — | — |
| 40–55 % | 12 | 42.5 | 0.75 |
| 55–70 % | 0 | — | — |
| 70–100 % | 0 | — | — |

## Scénarios

Résultats : objectif atteint 13, non déclenché 6, invalidé 19, ouvert 1
Taux d'invalidation (parmi les résolus) : 0.594 ; objectifs atteints : 0.406.
R hypothétique : total -8.78, moyen -0.274.

Par verdict du Risk Manager : WARN → objectif atteint 12, invalidé 12, non déclenché 5, ouvert 1 ; PASS → non déclenché 1, invalidé 7, objectif atteint 1

## Abstentions

0 jour(s) d'abstention ; range après as_of en ATR 1D : abstention — vs autres jours 0.876.

## Limites

- Brier : 0 = parfait, 0,25 = prévision à 50 % ; plus bas = mieux. Jours 'undecided' exclus du Brier.
- Scénarios : zone touchée puis 1er atteint entre invalidation et objectif 1 (déclencheurs textuels non évalués).
- Échantillon de 21 jours : indicatif, pas statistiquement concluant.
