# Fiche signal v1.3 et cycle de vie (addendum GOLD DESK v1.1, étape B)

Code : `gold_daytrader/desk/lifecycle.py` (statuts), `desk/signals.py` (fiche), `schemas/plan.py` (`EarlyEntry`,
v1.3), `schemas/desk.py` (`LifecycleReport`, `ManualPosition`). Tests : `tests/test_lifecycle.py`.
Les règles quantitatives existantes (déclencheur sur clôture, invalidation, stop avant objectif) sont inchangées.

## Champs de la fiche (plan `schema_version: "1.3"`)
| Champ | Source |
|---|---|
| Instrument, BUY / SELL / RANGE, timeframe | plan (`name`, `trigger_rule.timeframe`) |
| Zone d'intérêt, déclencheur, confirmation | plan (`zone_of_interest`, `trigger_rule`, `confirmation_rule`) |
| Entrée confirmée | clôture du déclencheur, puis de la confirmation si elle est codée |
| Entrée anticipée (facultative) | `early_entry` : prix, stop propre, condition — marquée ANTICIPÉE / AGRESSIVE |
| Stop, TP1–TP3 | plan (`invalidation`, `targets` ≤ 3), niveaux calculés uniquement |
| R:R par objectif | Risk Manager (code) |
| Expiration | `active_until` (obligatoire en v1.3) ; `active_from` après une news de rang 1 |
| Après TP1 | `after_tp1` (obligatoire en v1.3) |
| Ne pas entrer | fenêtres de news, T1 déjà atteint, statut terminé, donnée périmée, `no_entry_if` |
| Classement | TESTÉ / NON TESTÉ (code) |
| Données | prix de référence, heure, source (spot OTC, pas de volume) |

Si un niveau ne peut pas être fondé sur un calcul (ex. pas de niveau pour une entrée anticipée), le champ est
absent : « aucune prévue ». Aucun prix n'est inventé.

## Statuts et transitions
`BROUILLON` (plan non gelé) → `EN ATTENTE` → `ZONE ATTEINTE` → `DÉCLENCHEUR OBSERVÉ` → `CONFIRMÉ` →
`TP1 ATTEINT` → `TP2 ATTEINT` → `TP3 ATTEINT`. Terminaux : `INVALIDÉ` (avant déclencheur), `STOP ATTEINT`
(après), `EXPIRÉ` (sans déclencheur), TP final. Un statut ne recule jamais ; les événements sont horodatés
(clôture de la bougie 5m qui les constate) et jamais réécrits.

Mode d'entrée affiché : `AUCUNE ENTRÉE`, `ENTRÉE ANTICIPÉE POSSIBLE (non confirmée, agressive)`,
`AUCUNE ENTRÉE CONFIRMÉE (déclencheur observé, confirmation attendue)`, `ENTRÉE CONFIRMÉE`,
`AUCUNE ENTRÉE (TP1 atteint avant la confirmation)`.

## Cas ambigus dans une même bougie
R1 déclencheur/confirmation sur clôture, bougie 15m/1h incomplète ignorée · R2 avant déclencheur, invalidation
sur clôture 5m · R3 après déclencheur, stop/TP sur mèche à partir de la bougie suivante · R4 stop et TP dans la
même bougie : stop d'abord · R5 déclencheur et confirmation sur la même clôture : les deux, déclencheur d'abord ·
R6 entrée anticipée seulement sur une bougie antérieure à celle du déclencheur ; son stop dans la même bougie
compte · R7 confirmation après TP1 : entrée confirmée NON EXPLOITABLE · R8 rien avant `active_from` ; EXPIRÉ
après `active_until` · R9 le statut ne recule jamais.

## Scénario théorique et position réelle
`desk position` enregistre une position réelle (`positions.jsonl`) ; le code la classe d'après les horodatages :
ANTICIPÉE (prévue au plan / hors plan), SUR DÉCLENCHEUR (non confirmée), CONFIRMÉE, TARDIVE (TP1 déjà atteint),
APRÈS INVALIDATION, HORS SCÉNARIO. La position ne modifie jamais le cycle de vie du scénario.

## Exemple de validation : S1 du 4 décembre (plan_update_1, test `test_real_case_s1_2026_12_04`)
| UTC (Paris +1) | Événement | Statut |
|---|---|---|
| 13:55 | zone atteinte | ZONE ATTEINTE |
| 13:58 | **ta position BUY** → classée ANTICIPÉE (hors plan) | (inchangé) |
| 14:15 | déclencheur : clôture 15m 3728.86 > 3712.50 | DÉCLENCHEUR OBSERVÉ |
| 14:45 | TP1 3733.67 | TP1 ATTEINT |
| 15:00 | confirmation 1h 3727.04 → entrée confirmée NON EXPLOITABLE | reste TP1 ATTEINT |
| 16:10 | TP2 3752.91 (objectif final) | TP2 ATTEINT |

Un résultat favorable isolé ne démontre aucun avantage statistique.
