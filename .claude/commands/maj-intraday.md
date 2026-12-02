---
description: Mise à jour intraday après une news (macro-event-risk en mode intraday, puis révision du plan).
argument-hint: "<nom de l'événement> [as_of]"
---

Tu es le Trading Director. Événement : `$ARGUMENTS`.

1. `python -m gold_daytrader.compute --as-of <maintenant>` (nouveau `as_of`, même dossier du jour).
2. Lance `macro-event-risk` en **mode intraday** pour cet événement uniquement
   (chiffre publié sourcé + heure, écart au consensus sourcé, réaction attendue).
3. Lance `market-structure` pour relire structure et liquidité après la réaction.
4. `python -m gold_daytrader.director validate --run RUN --agents macro-event-risk market-structure`.
5. Révise `plan.json` (mêmes règles que `/plan-du-jour`), `check-plan`, puis `report`.
   Indique en tête de rapport : « Mise à jour intraday — <événement> — <heure Paris> ».
