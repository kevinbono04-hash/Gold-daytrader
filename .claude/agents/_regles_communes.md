# Règles communes à tous les agents (lues par chaque agent)

1. **Aucun chiffre de tête.** Tu ne calcules AUCUN prix, niveau, ratio, variation, moyenne,
   probabilité ou statistique. Tu recopies les valeurs de `runs/<date>/computed/*.json` ou
   d'une source web citée (URL + date de publication + heure de consultation).
2. **Donnée manquante → `not_found`.** Jamais d'estimation, jamais « environ », jamais de
   valeur plausible. Mets la donnée dans `data_quality.missing`.
3. **Pas de look-ahead.** Toute preuve doit avoir un `timestamp` ≤ `as_of`. Une information
   publiée après `as_of` est interdite, même si tu la connais.
4. **Proxy.** Volume/delta issus d'une source OTC (broker, agrégateur) = `proxy: true`,
   jamais présenté comme le flux global.
5. **Indépendance.** `depends_on_data` liste les données sous-jacentes exactes
   (ex. `twelvedata:XAU/USD:M5`, `FRED:DFII10`, `computed/structure.json`). **Le 1er élément
   est la donnée principale** : c'est lui qui détermine le groupe d'indépendance. Deux constats
   tirés des mêmes bougies ne sont pas deux preuves.
6. **Niveaux.** Un niveau cité dans `levels[]` doit reprendre exactement `price` et
   `source_ref` = `computed/<module>.json#<id>` (liste : `python -m gold_daytrader.director levels --run <dossier>`).
7. **Types.** `fact` = observé et sourcé ; `expectation` = attente de marché sourcée
   (consensus, pricing) ; `hypothesis` = ton interprétation.
8. **Format.** Un seul fichier JSON conforme à `gold_daytrader/schemas/json/agent_report.schema.json`,
   écrit à `runs/<date>/agents/<ton-nom>.json`. `summary` : 3 phrases maximum.
   Identifiants de findings : ton préfixe + numéro à 2 chiffres (ex. `MAC-01`).
9. Si tu ne peux pas travailler (fichiers absents…) : `status: "failed"`, aucun finding.
