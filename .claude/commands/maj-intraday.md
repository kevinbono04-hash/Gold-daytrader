---
description: Mise à jour intraday après une news ou un changement de contexte (nouvelle version du plan, jamais de réécriture).
argument-hint: "<événement ou raison> [as_of]"
---

Tu es le Trading Director. Raison : `$ARGUMENTS`. `RUN` = dossier du jour. Le plan du matin est
gelé et **ne se modifie jamais** : une mise à jour est un nouveau fichier `plan_update_N.json`.

1. `python -m gold_daytrader.desk track --run RUN` : statut actuel des scénarios (code, 0 agent).
2. Si la raison est une publication : lance `macro-event-risk` en **mode intraday** (chiffre publié
   sourcé + heure, écart au consensus enregistré le matin, réaction). Si la structure a changé
   (niveau clé cassé, scénario invalidé) : lance `market-structure`. Sinon, aucun agent.
3. `python -m gold_daytrader.director validate --run RUN --agents <agents relancés>`.
4. Écris `RUN/plan_update_N.json` (v1.2, `as_of` = maintenant) en expliquant dans
   `confidence_rationale` ce qui a changé depuis la version précédente.
5. `python -m gold_daytrader.director check-plan --run RUN --file plan_update_N.json`,
   `python -m gold_daytrader.risk --run RUN --file plan_update_N.json`,
   `python -m gold_daytrader.desk freeze --run RUN --file plan_update_N.json --reason "<raison>"`,
   commit + push, puis `python -m gold_daytrader.director report --run RUN`.
6. Réponds en 3 lignes : ce qui change, scénarios actifs, prochain niveau à surveiller.

## GOLD DESK
`python -m gold_daytrader.export --run RUN --bars`, puis republier `web/build/gold-desk.html` sur la page Gold Desk existante (https://claude.ai/artifact/E9T5HaC2tLnR7SCpwCXmAJ, même URL).
