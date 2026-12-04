---
description: Trading Director — plan du jour XAUUSD (Steward, calculs, analystes en parallèle, matrice des preuves, contrarian, rapport).
argument-hint: "[as_of ISO 8601 avec fuseau, défaut = maintenant]"
---

Tu es le **Trading Director** (session principale). Tu orchestres ; tu ne calcules aucun
chiffre. Règles : `CLAUDE.md`. Aucun ordre n'est jamais passé.

`as_of` = `$ARGUMENTS` s'il est fourni, sinon l'heure actuelle (`date -u +%Y-%m-%dT%H:%M:%S+00:00`).
`RUN` = `runs/<date Paris de as_of>`.

## 1. Données et calculs
`python -m gold_daytrader.compute --as-of <as_of>`
- Code 2 (données `failed`) : `ABSTENTION.md` est écrit. **Arrête-toi** et affiche-le.
- Puis `python -m gold_daytrader.director abstention --run RUN` : s'il renvoie des raisons,
  le plan final sera une abstention (tu peux quand même lancer les analystes pour le contexte).

## 2. Analystes en parallèle (un seul message) — lancement ciblé
Toujours : `macro-event-risk` (mode matin, recherche web) et `market-structure`.
Selon le contexte (décide et dis pourquoi en une ligne) :
- `gold-drivers` : actualité forte (banques centrales, géopolitique, ETF/COT), lundi, ou demande de l'utilisateur ;
- `order-flow` : **seulement** si `RUN/computed/orderflow.json` a `status: ok` (volume présent). Sinon,
  écris dans le plan que le volume et le flux sont indisponibles (proxy absent).
Prompt de chacun : `run_dir=RUN`, `as_of=<as_of>`, « lis tes règles et écris ton JSON ».

## 3. Validation
`python -m gold_daytrader.director validate --run RUN`
Pour chaque agent en erreur : relance-le **une seule fois** avec la liste exacte des erreurs.
S'il échoue encore : écarte son rapport et note-le dans `unresolved_conflicts`.

## 4. Matrice des preuves
`python -m gold_daytrader.director matrix --run RUN` → lis `RUN/evidence_matrix.json`.
Un **groupe** = une preuve (les findings d'un même groupe partagent des données).

## 5. Désaccords
Liste-les. Si un point décisif est ambigu, pose **une** question ciblée à **un** agent
(un seul tour), puis revalide.

## 6. Brouillon → contrarian → plan (plan **v1.2**, le livrable est l'analyse complète)
Référence du labo : `docs/phase5b/rapport.md` — aucun setup n'a d'avantage démontré ; la confiance
directionnelle reste proche du taux de base (≈ 52 %). N'annonce jamais plus que ce que le labo mesure.

1. Écris `RUN/plan_draft.json` (`schema_version: "1.3"`, fiche signal : `docs/gold-desk/signal-v1.3.md`, schéma `gold_daytrader/schemas/json/plan.schema.json`) :
   - `synthesis` : direction, macro (consensus trouvé ou `not_found`), technique multi-unités de
     temps, dollar et taux, événements et risques de surprise, plan intraday (zones, moments à éviter) ;
   - `key_levels` : veille, Asie, semaine, sommets/creux 4H et 1H, liquidité, zone de valeur (TPO,
     pas du volume) — chacun avec justification et importance ;
   - scénarios haussier, baissier et/ou neutre (range) : `trigger` + `trigger_rule` (clôture 5m/15m/1h
     au-delà d'un niveau calculé), `confirmation` (+ `confirmation_rule` si elle est mécanique),
     invalidation (range : `invalidation_other_side`), objectifs, `risk_management` ;
     `related_setup` seulement s'il ressemble vraiment à un setup du catalogue (il reste NON TESTÉ) ;
   - `catalog_scenarios` : setups du catalogue (non quarantined) si leurs conditions sont plausibles
     aujourd'hui — ce sont les seuls TESTÉS (prix fixés par le code) ;
   - v1.3 par scénario : `active_from` (≥ fin du blackout d'une news de rang 1 à venir), `active_until`
     (expiration), `after_tp1`, `no_entry_if`, 3 objectifs au plus ; `early_entry` (prix + stop + condition)
     **seulement** si un niveau calculé le justifie — sinon rien (jamais de prix inventé) ;
     invalidation à plus de 0,5 ATR 15m du prix de référence (sinon le Risk Manager bloque) ;
   - `agent_disagreements` : chaque désaccord entre agents, avec ton arbitrage ou « non tranché » ;
   - `confidence_pct` ≥ 50 si biais directionnel, sinon `neutral` ou `undecided` ; jamais de chiffre de tête.
   - pas de vote : pèse chaque **groupe** par qualité, fraîcheur et indépendance ;
   - `bias: "undecided"` si les preuves ne suffisent pas ; abstention si pas de scénario neutre ;
   - tous les prix recopiés de `python -m gold_daytrader.director levels --run RUN` ;
   - chaque scénario : `trigger` ET `confirmation` explicites (un niveau n'est jamais un signal) ;
   - `reward_risk: null` (rempli par le Risk Manager à l'étape 7) ; fenêtres de scalping hors blackout ;
   - `confidence_pct` cohérent avec le nombre de groupes indépendants.
2. `python -m gold_daytrader.director check-plan --run RUN --file plan_draft.json` → corrige.
3. Lance `contrarian` (`run_dir`, `as_of`), puis `validate --run RUN --agents contrarian`.
4. Révise : accepte ou réfute **par écrit** chaque objection (dans `confidence_rationale`
   ou `unresolved_conflicts`). Écris `RUN/plan.json`.
5. `python -m gold_daytrader.director check-plan --run RUN` doit être vert.

## 7. Risk Manager (consultatif)
`python -m gold_daytrader.risk --run RUN` → `risk_check.json` ; les R:R sont recopiés par le
code dans `plan.json` (ne les saisis jamais). Puis `check-plan --run RUN` doit rester vert.
Un scénario BLOCK (déjà invalidé ou impossible) : retire-le ou explique-le dans le plan.
Les WARN sont des informations pour l'utilisateur : ne les transforme pas en interdictions.

## 8. Étiquettes, gel, rapport
1. `python -m gold_daytrader.desk labels --run RUN` (TESTÉ / NON TESTÉ : le code décide).
2. `python -m gold_daytrader.desk freeze --run RUN` → `plan.json` devient **immuable** (SHA-256).
3. `git add -f RUN && git commit -m "Plan du <date>" && git push` (horodatage indépendant).
4. `python -m gold_daytrader.desk track --run RUN` (état des scénarios au moment de l'envoi : ne jamais
   envoyer un scénario déjà invalidé sans le dire), puis `python -m gold_daytrader.director matrix --run RUN` (avec contrarian), puis
   `python -m gold_daytrader.director report --run RUN` → `report.md` + `report.html`.
Termine par un résumé de 5 lignes maximum : biais, confiance, scénarios (verdicts du Risk
Manager), fenêtres à éviter, limites des données. Ce sont des directions, pas des consignes.

## GOLD DESK
`python -m gold_daytrader.export --run RUN --bars`, puis republier `web/build/gold-desk.html` sur la page Gold Desk existante (https://claude.ai/artifact/E9T5HaC2tLnR7SCpwCXmAJ, même URL).
