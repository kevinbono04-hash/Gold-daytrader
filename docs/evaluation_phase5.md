# Évaluation du système — Phase 5

*Rejeu strict (`as_of` 07:00 Paris) sur 21 jours ouvrés, du 3 novembre au 1er décembre 2026,
avec les vrais agents (macro sans web, market-structure, contradicteur), le Director, le Risk
Manager et le journal. Backtest des setups sur 6 mois (juin → décembre 2026).*

## 1. En bref

| Question | Réponse | Confiance dans la réponse |
|---|---|---|
| Le biais directionnel est-il souvent juste ? | **9 sur 12** jours (75 %, IC 95 % : 47–91 %) | faible : 12 jours |
| Fait-il mieux qu'une règle naïve ? | **Non démontré** : « suivre la tendance 4H » fait 14/21 (67 %), « toujours baissier » 13/21 (62 %) | faible |
| La confiance affichée est-elle calibrée ? | **Non** : 42 % affichés pour 75 % réalisés (sous-confiance) ; Brier 0,306, pire que 0,25 (pièce à pile ou face) | moyenne |
| Les scénarios rapportent-ils ? | **Non** : 19 invalidés contre 13 objectifs atteints, **−0,27 R** par scénario en moyenne | moyenne |
| Les verdicts du Risk Manager aident-ils ? | **Pas encore** : PASS → 1 objectif sur 8 résolus ; WARN → 12 sur 24 | faible |
| Les jours « undecided » étaient-ils des jours sans direction ? | **Un peu** : mouvement moyen 0,42 ATR contre 0,54 les jours directionnels | faible |
| Les abstentions sont-elles pertinentes ? | **Non testable** : aucune abstention sur la période (aucune news de rang 1 à 07:00) | — |

**Conclusion honnête : sur cette période, le système produit une lecture du marché cohérente et
bien documentée, mais il n'apporte pas encore d'avantage mesurable sur des règles simples, et
ses scénarios tels qu'ils sont construits perdent de l'argent.** C'est exactement ce que la
Phase 5 devait révéler avant que tu t'appuies dessus.

## 2. Backtest des setups (6 mois, barres 5 minutes réelles)

| Setup | Trades | R moyen (IC 95 %) | Hors échantillon | Verdict |
|---|---|---|---|---|
| Rejet de la zone de valeur | 133 | +0,13 (−0,18 ; +0,48) | −0,31 R | non significatif |
| Cassure du range Asie à Londres | 49 | +0,19 (−0,19 ; +0,55) | +0,43 R | non significatif, stable |
| Sweep d'equal highs/lows | 51 | +0,02 | −0,10 R | non significatif, fragile |
| **Retest après BOS** | 544 | **−0,15 (−0,26 ; −0,04)** | −0,21 R | **significativement négatif** |

Le seul résultat statistiquement solide est **négatif** : entrer sur le retest d'un niveau cassé
perd de l'argent sur cet or. Or une bonne partie des scénarios du rejeu avaient cette forme
(« repli sur le BOS / CHoCH puis clôture au-dessus »), ce qui explique en partie leur résultat.

## 3. Ce que le rejeu a appris (et corrigé en route)

- **Le contradicteur est l'agent le plus utile** : 21 rapports sur 21, objections toujours
  prouvées. Il a fait corriger trois erreurs de raisonnement du Director : compter plusieurs
  unités de temps comme plusieurs preuves (mêmes bougies) ; compter les taux comme preuve alors
  que la corrélation or/taux est faible ; garder un biais directionnel sur un groupe « mixte ».
- **Mais il a poussé la confiance trop bas** : un biais directionnel à 40–45 % est incohérent
  (si la confiance est « probabilité que le biais soit juste », un biais sous 50 % devrait être
  `undecided`). D'où la sous-confiance mesurée.
- **Défauts de code trouvés par les agents pendant le rejeu, corrigés et testés** : statut
  `pierced` (pool dépassé, issue indécise) ; matrice des preuves non transitive ; pool balayé
  puis accepté → `broken`.

## 4. Limites de cette évaluation

- **21 jours, dont 12 directionnels** : aucune conclusion n'est statistiquement solide.
- **Période particulière** : forte baisse mi-novembre (−9 % en une semaine) ; un biais baissier
  y était facile.
- **Scénarios évalués sans leurs confirmations** : un scénario compte dès que sa zone est touchée ;
  la confirmation exigée (clôture, BOS 5m…) aurait filtré une partie des pertes — ou des gains.
- **Rejeu sans web** : macro sans consensus, gold-drivers et order-flow omis (aucune donnée).
- **Le Director a appris en cours de rejeu** (règle de confiance affinée lot après lot) : les
  premiers jours ne sont pas jugés avec la même règle que les derniers.
- Prix Twelve Data (agrégat), pas ceux de ton broker.

## 5. Recommandations (à valider)

1. **Redéfinir la confiance** : « probabilité que le biais soit juste », donc ≥ 50 % pour un
   biais directionnel, sinon `undecided` — avec une règle dans le schéma. Puis recalibrer avec
   le journal du soir au fil des semaines réelles (le score de Brier sert à ça).
2. **Ne plus proposer de scénario « retest après BOS »** comme scénario principal (backtest
   négatif significatif) ; privilégier les formes neutres ou positives (cassure du range Asie,
   rejet de zone de valeur) tout en les traitant comme non prouvées.
3. **Évaluer les confirmations** : rendre les déclencheurs et confirmations des scénarios
   lisibles par le code (ex. « clôture 15m au-dessus de <id de niveau> ») pour que le journal
   mesure de vrais trades et non de simples touchers de zone.
4. **Prolonger la mesure** : faire tourner `/journal-du-soir` chaque jour réel ; réévaluer après
   40–60 jours. C'est la seule façon d'obtenir une réponse fiable.
