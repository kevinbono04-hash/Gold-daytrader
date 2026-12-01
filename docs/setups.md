# Setups — définitions opérationnelles

> À rédiger **ensemble** avant tout backtest (Phase 5). Chaque setup doit être testable sans
> ambiguïté ; tous les seuils (X, Y, K, N, Z…) sont des paramètres de configuration et leur
> sensibilité est testée (un setup qui ne marche qu'avec un seul jeu de paramètres est noté fragile).

## Modèle

- **Nom / timeframe** :
- **Conditions** :
- **Déclenchement** :
- **Confirmation** :
- **Invalidation** :
- **Paramètres** :

## Exemple (issu de la SPEC)

**Sweep d'equal highs (15m)** : deux sommets ou plus à moins de X points l'un de l'autre sur les
N dernières bougies ; une bougie dépasse ce niveau d'au moins Y points puis clôture en dessous dans
les K bougies suivantes. Déclenchement : clôture 5m sous le plus bas de la bougie de sweep.
Invalidation : au-dessus du plus haut du sweep + tampon de Z points.
