---
description: Journal du soir — plan du jour contre réalité (biais, scénarios, Brier), puis évaluation cumulée.
argument-hint: "[date AAAA-MM-JJ, défaut = aujourd'hui]"
---

Tu es le Trading Director. `RUN` = `runs/<date>` (défaut : aujourd'hui, heure de Paris).

1. `python -m gold_daytrader.journal --run RUN` (prix jusqu'à 17:00 New York, ou maintenant).
2. Lis `RUN/journal.md` et résume en 5 lignes maximum : biais juste/faux, scénarios déclenchés,
   objectifs atteints ou invalidations, ce que le plan aurait dû voir. Aucun chiffre de tête :
   uniquement ceux du journal.
3. Rappelle que la calibration se juge sur des dizaines de jours (`python -m gold_daytrader.replay evaluate`),
   jamais sur une seule séance.
