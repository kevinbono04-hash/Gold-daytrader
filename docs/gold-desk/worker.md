# Worker de surveillance (étape C)

`python -m gold_daytrader.watch` — boucle Python, sans IA, sans ordre. Code : `gold_daytrader/watch/`,
tests : `tests/test_watch.py` (hors ligne).

## Ce que fait un cycle
1. Prend le **dernier plan gelé** du jour (`runs/<date Paris>/`) et vérifie son SHA-256 (plan modifié → refus).
2. Rappel macro : au début du blackout d'une publication de rang 1 → notification (sans appel API).
3. Si un scénario est encore actif, que le marché est ouvert et que le budget le permet : **1 appel** Twelve Data
   (bougies 5m depuis `as_of`).
4. Contrôle de fraîcheur : dernière bougie close il y a plus de 10 min → « données périmées » (une fois), puis
   « données rétablies ». Les règles n'utilisent que des bougies **closes** : une donnée périmée ne peut pas
   produire de déclencheur ni de confirmation.
5. Cycle de vie v1.3 → `lifecycle.json` ; chaque **nouvel** événement est enregistré dans SQLite (append-only,
   unique, jamais réécrit) et notifié par ntfy (sujet secret `NTFY_TOPIC`).
6. Quand tous les scénarios sont terminés, plus aucun appel n'est fait ce jour-là pour ce plan.

## Budget API — phase de TEST (Twelve Data gratuit, plan « basic »)
Limites mesurées le 2026-12-04 (`/api_usage`) : **800 appels/jour, 8/minute**.

| Intervalle | Appels/heure | Séance de 14 h | 23 h de marché |
|---|---|---|---|
| 60 s | 60 | 840 (dépasse) | 1 380 (dépasse) |
| **120 s (défaut)** | **30** | **420** | 690 |
| 180 s | 20 | 280 | 460 |

- Plafond du worker : **600 appels/jour** (`DAILY_CAP`), plus ≈ 40 pour le calcul du matin et les commandes
  manuelles = 640 / 800, soit **20 % de marge**. Au plafond, 120 s couvrent 20 h de suivi actif.
- Le jour du 2026-12-04, avec deux calculs complets et plusieurs suivis manuels : 28 appels consommés.
- Un appel compté même si la requête échoue (prudence).

## Ce que ces données permettent — et ne permettent pas
- **Quasi temps réel** : un événement est constaté **à la clôture** de la bougie 5m qui le contient, puis
  détecté au cycle suivant, donc **0 à 2 min après la clôture** (jusqu'à environ 7 min après le prix réel pour
  une mèche en début de bougie). **Ce n'est pas du temps réel** et l'app ne le présentera jamais comme tel.
- Spot OTC agrégé, sans bid/ask ni volume. Le prix de ton broker peut différer de quelques dixièmes.
- **Usage opérationnel** : il faudra une source payante en flux continu (WebSocket) avec bid/ask, à choisir
  une fois le worker stable et les besoins mesurés. COMEX GC/MGC (volume réel) : étude séparée.

## Exécution
```bash
export TWELVEDATA_API_KEY=...        # jamais dans le dépôt
export NTFY_TOPIC=<sujet-long-et-secret>   # facultatif ; s'abonner au même sujet dans l'app ntfy (iPhone)
python -m gold_daytrader.watch --interval 120 --db data/watch.sqlite
```
Hébergement prévu (étape D) : VM Oracle Cloud « Always Free », service systemd, `git pull` des plans.
