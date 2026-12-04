# GOLD DESK — Addendum v1.1, étape A : audit (données, fréquence, hébergement)

> Rédigé le 2026-12-04, mesures faites le même jour depuis la session cloud. Aucun code modifié pour cet audit.

## 1. Pourquoi rien n'est « en continu » aujourd'hui

Tout tourne **dans les sessions Claude Code** : une session cloud démarre, calcule, écrit des fichiers
dans git, puis s'arrête. Il n'existe **aucun processus permanent** : ni serveur, ni base de données, ni
worker. La page Gold Desk est une page statique republiée à la main. C'est le choix des phases 1 à 6
(hors ligne, testable, sans infrastructure) ; il ne permet pas le suivi en temps réel.

Le moteur de suivi (`desk/tracker.py`) est déjà du **code pur, sans IA**. Il suffit de l'exécuter en
boucle sur un serveur : c'est l'essentiel du « worker ».

## 2. Données réellement disponibles (mesuré)

| Source | Type | Fréquence réelle | Retard mesuré | Limites |
|---|---|---|---|---|
| Twelve Data XAU/USD (plan **Basic gratuit**) | spot OTC agrégé, bougies 5m + cotation | interrogation à la demande | dernière bougie 5m disponible **< 30 s** après sa clôture (17:15:26 pour la bougie close à 17:15) | **8 appels/min, 800/jour** ; pas de bid/ask ; pas de volume ; pas de WebSocket sur ce plan |
| OANDA v20 (adapter existant) | spot avec bid/ask, flux continu possible | — | — | **désactivé** : pas d'accès API sur un compte démo OANDA France |
| FRED (taux, GVZ) | historique quotidien | 1×/jour | J-1 à J-2 | jamais temps réel |
| Calendrier | saisie manuelle + recherche web des agents | — | — | consensus souvent `not_found` |
| COMEX GC/MGC | futures (volume, order flow réels) | — | — | **aucune source branchée** (stub) |

Conséquences :
- **Quasi temps réel possible** sur le spot : une requête par minute = 1 440/jour > 800. Budget réaliste :
  une requête toutes les **2 minutes** pendant la séance active (07:00–22:00 Paris) ≈ 450 appels, plus
  les calculs du matin. Les règles des scénarios portent sur des **clôtures 5m/15m/1h** : un événement
  est donc détecté **0 à 2 minutes après la clôture** de la bougie qui le constate. C'est la limite
  honnête du « instantané » avec ces données.
- Stop et objectifs « intrabougie » (mèches) : détectés à la clôture de la bougie 5m, pas au tick.
- Pour du vrai temps réel avec bid/ask : un plan Twelve Data payant (WebSocket) ou un autre fournisseur
  (à étudier : coût, accès depuis la France). Pour COMEX : fournisseur payant à l'usage (ex. Databento)
  à étudier à part. Le spot OTC ne sera jamais présenté comme un carnet d'ordres.

## 3. Hébergement permanent : options

Besoin : un worker Python toujours actif, une base persistante, une API lue par l'app, une
authentification, des notifications iPhone, et rien qui dépende de ton ordinateur.

| Option | Worker Python continu | Coût indicatif | Avis |
|---|---|---|---|
| **A. Petit serveur (VPS Hetzner ou Fly.io) : Python + FastAPI + SQLite + SSE, derrière Cloudflare Access** | oui, le tracker existant tel quel | ≈ 4–6 €/mois | **Recommandé** : un seul langage, le moteur testé est réutilisé sans réécriture |
| B. Cloudflare Workers + D1 + Cron (1 min) | non (JavaScript ; le tracker devrait être réécrit) | gratuit à quelques € | Deux implémentations des règles = risque d'écart |
| C. GitHub Actions planifiées | non (exécutions toutes les 5 min au mieux, souvent en retard de 5–15 min) | gratuit | Pas du temps réel ; acceptable seulement en secours |
| D. Sessions Claude planifiées | non (horaire au plus, consomme des tokens) | tokens | À réserver aux réanalyses des agents |

**Diffusion vers l'app** : SSE (Server-Sent Events) suffit. Les mises à jour vont du serveur vers l'app,
au rythme d'une par minute au plus ; WebSocket n'apporte rien ici.

**Notifications iPhone** : (1) bot Telegram ou ntfy : simple et fiable, aucune app à installer côté
serveur ; (2) Web Push : exige d'ajouter l'app à l'écran d'accueil (iOS 16.4+), plus fragile.
Recommandé : **Telegram ou ntfy** d'abord.

**Agents IA** : ils restent dans les sessions Claude, déclenchés seulement sur événement important
(publication, invalidation du biais, cassure structurelle). Le worker peut **déclencher** une session
via une tâche planifiée, mais ne lance jamais d'agent à chaque variation de prix.

## 4. Ce qui existe déjà face à l'addendum

| Exigence | Existant | Écart |
|---|---|---|
| Fiche opérationnelle | `desk/signals.py` : entrée, vérification, confirmation, stop, T1/T2, R:R, moments interdits, étiquette, base de données | manque : TP3, entrée anticipée, justification par fiche, sources par champ |
| Statuts | EN ATTENTE, DÉCLENCHÉ, OBJECTIF ATTEINT, INVALIDÉ, EXPIRÉ + événements horodatés | manque : BROUILLON, ZONE ATTEINTE comme statut, CONFIRMÉ, TP1/TP2/TP3 distincts, STOP ATTEINT distinct |
| Priorité dans une même bougie | documentée (stop avant objectif) | à documenter pour déclencheur et confirmation sur la même bougie |
| Fenêtre d'activité | `active_from` / `active_until` (ajoutés aujourd'hui) | — |
| Plan immuable, versions | gel SHA-256, `plan_update_N` | — |
| Positions manuelles | `decisions.jsonl` (texte libre) | manque : champs structurés (prix, stop, sortie, résultat) |
| Qualité des données | Data Steward : fraîcheur, trous, doublons, cohérence | manque : registre continu (dernière réception, fréquence réelle), alerte de déconnexion |
| Performances | journal du soir, Brier | manque : agrégats par type d'entrée, timeframe, type de scénario |

## 5. Ordre proposé (une étape validée à la fois)

1. **B. Signaux** : modèle de scénario v1.3 (BUY/SELL, entrée anticipée et confirmée, TP1–TP3,
   expiration), statuts et transitions de l'addendum, cas limites testés. Rien d'externe.
2. **C. Worker** : `python -m gold_daytrader.watch` en boucle (2 min), qui écrit les événements dans
   SQLite, avec contrôle de fraîcheur (pas de confirmation si la donnée a plus de N minutes).
   Testable en local sur fixtures.
3. **D. En ligne** : serveur (option A), Cloudflare Access, SSE, notifications Telegram/ntfy, saisie
   des positions manuelles.
4. **E. Agents sur événement** et journal enrichi.

## 6. Décisions nécessaires de ta part

1. Hébergement : **option A** (≈ 5 €/mois, compte Hetzner ou Fly.io + Cloudflare à créer par toi) ?
2. Notifications : **Telegram** ou **ntfy** ?
3. Données : rester sur Twelve Data gratuit (quasi temps réel, 2 min) pour commencer, ou étudier tout
   de suite une source payante avec bid/ask ?
4. Le dépôt doit passer **en privé** avant de mettre des positions réelles dans une base reliée à git.
