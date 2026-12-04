---
description: Journal du soir — plan du matin contre réalité (suivi des scénarios, biais, Brier, décisions manuelles).
argument-hint: "[date AAAA-MM-JJ, défaut = aujourd'hui]"
---

Tu es le Trading Director. `RUN` = `runs/<date>` (défaut : aujourd'hui, heure de Paris).

1. `python -m gold_daytrader.desk track --run RUN --final` : chronologie des déclencheurs,
   confirmations, invalidations et objectifs (code, bougies 5m jusqu'à 17:00 New York).
2. `python -m gold_daytrader.journal --run RUN` : biais juste/faux, Brier, scénarios du catalogue.
3. Lis `RUN/tracking.json`, `RUN/journal.md` et `RUN/decisions.jsonl` (décisions de l'utilisateur).
   Résume en 5 lignes maximum : biais, scénarios déclenchés ou non, ce que le plan aurait dû voir,
   l'agent dont la lecture a été la plus fausse. Aucun chiffre de tête : uniquement ceux des fichiers.
4. Commit + push de `RUN`. La calibration se juge sur des dizaines de jours, jamais sur une séance.

Pour enregistrer une décision manuelle de l'utilisateur à tout moment :
`python -m gold_daytrader.desk decision --run RUN --text "<sa phrase>" [--scenario S1]`.

## GOLD DESK
`python -m gold_daytrader.export --run RUN --bars`, puis republier `web/build/gold-desk.html` sur la page Gold Desk existante (https://claude.ai/artifact/E9T5HaC2tLnR7SCpwCXmAJ, même URL).
