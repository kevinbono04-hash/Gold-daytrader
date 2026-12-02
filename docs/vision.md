# Cahier des charges — Gold Daytrader

> Rédigé en Phase 4 à la demande de l'utilisateur (le document d'origine n'a pas été fourni).
> Il complète `docs/SPEC.md` ; en cas de conflit, les règles non négociables de `CLAUDE.md` priment.

## 1. Objet

Un **assistant de direction** pour le day trading et le scalping de l'or (XAUUSD), lu sur
iPhone le matin et en cours de séance. Il dit **où regarder, quoi attendre et quand
s'abstenir**. Il ne passe aucun ordre et **ne gère pas le capital** de l'utilisateur : la
décision, la taille et l'exécution restent entièrement manuelles.

## 2. Principes

1. **Des directions, pas des consignes.** Le rapport propose des scénarios conditionnels
   (« si … alors … »), jamais une instruction d'achat ou de vente.
2. **Informer plutôt qu'interdire.** Le Risk Manager signale (WARN) ; il ne bloque (BLOCK) que
   ce qui est objectivement impossible : scénario déjà invalidé par le prix, géométrie absurde
   (stop nul, objectif du mauvais côté).
3. **L'honnêteté avant l'opinion.** Un biais `undecided` à 30 % est un résultat valable.
   Chaque chiffre est calculé par le code ou sourcé ; chaque limite des données est affichée.
4. **Lisible en 2 minutes.** L'essentiel tient dans la section A ; le reste se consulte au besoin.

## 3. Utilisateur et usage

- Un trader discrétionnaire, sur iPhone, qui exécute chez son broker (MT5).
- **Matin** (07:00 Paris) : `/plan-du-jour` → rapport complet.
- **Intraday** : `/maj-intraday` après une publication importante.
- **Soir** : `/journal-du-soir` (Phase 5) → plan vs réalité, calibration de la confiance.

## 4. Le rapport (sections A à E)

Une colonne, police lisible, mode sombre automatique, aucun script, tableaux défilables.

### A. Direction du jour
- Biais (bullish / bearish / neutral / **undecided**) et confiance en %.
- **Prix de référence** à `as_of` et sa position (dans la zone de valeur de la veille, au-dessus,
  en dessous).
- En 3 lignes maximum : ce qui compte aujourd'hui, ce qui invaliderait la lecture.
- Abstention éventuelle, en tête, avec sa raison.

### B. Agenda et fenêtres à éviter
- Événements du jour et du lendemain (heure de Paris, rang, consensus sourcé ou `not_found`).
- Fenêtres de blackout (rang 1 : ±15 min, rang 2 : ±5 min, réglables).
- Sessions Asie / Londres / New York en heure de Paris, fixings LBMA, alerte de décalage
  d'heure été/hiver US/UE.

### C. Carte des niveaux
- Niveaux calculés triés par prix **autour du prix de référence**, avec la distance en dollars
  et en ATR 15 minutes (calculées par le code).
- Zones de valeur (veille, jour en cours, 5 jours), pools de liquidité et leur statut
  (intact, balayé, cassé).
- Tendance par unité de temps et conflits entre unités de temps.

### D. Scénarios
Pour chaque scénario : zone, déclencheur, confirmation, invalidation, objectifs, et les
**chiffres du Risk Manager** :
- R:R vers chaque objectif (entrée prise au bord de zone le moins favorable, glissement inclus) ;
- distance du stop en dollars et en ATR (stop « dans le bruit » ou « large » signalé) ;
- **risque par lot** en USD (taille de contrat du broker) — à titre d'information : la taille
  de position reste la décision de l'utilisateur ;
- verdict PASS / WARN / BLOCK avec ses raisons.
Puis les zones de scalping et leur fenêtre horaire.

### E. Vigilance et limites
- Preuves pour / contre, nombre de groupes de preuves indépendants, conflits non résolus.
- Objections du contradicteur et réponse du Director.
- Qualité des données (Data Steward), données manquantes, modules dégradés (TPO au lieu de
  volume, order flow indisponible), sources à vérifier.
- Rappels de discipline (nombre de trades, perte journalière configurés) — indicatifs.

## 5. Règles du Risk Manager (Phase 4)

| Règle | Verdict |
|---|---|
| Prix de référence déjà au-delà de l'invalidation | **BLOCK** (scénario caduc) |
| Géométrie impossible (stop nul, R:R ≤ 0) | **BLOCK** |
| R:R vers le 1er objectif < `min_reward_risk` (1,5) | WARN |
| Stop < 0,5 ATR 15m (« dans le bruit ») ou > 3 ATR 1H (« large ») | WARN |
| 1er objectif déjà atteint par le prix de référence | WARN |
| News de rang 1 ou 2 aujourd'hui | WARN avec les fenêtres à éviter |
| Spread : bid/ask indisponible | non évalué, rappel dans la section E |
| Nombre de trades, perte journalière | rappels informatifs (suivi réel en Phase 5) |

Tous les seuils sont dans `config/risk.yaml`.

## 6. Hors périmètre

Passage d'ordres, gestion du capital, suivi de positions, conseil en investissement.
