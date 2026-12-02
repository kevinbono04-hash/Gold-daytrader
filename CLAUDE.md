# Gold Daytrader — règles du projet

Système d'**aide à la décision** pour le day trading / scalping de l'or (XAUUSD).
Spécification complète : `docs/SPEC.md`. On avance **par phases** ; à la fin de chaque
phase : résumé (fait / testé / incertain) puis **arrêt et attente de validation**.

## Règles non négociables

1. **Aucun ordre n'est jamais passé.** Pas de connecteur broker en écriture, pas de
   fonction `place_order` (ni équivalent), pas même en mode papier. Exécution 100 % manuelle.
   Un test (`tests/test_guardrails.py`) refuse ces motifs dans le code.
2. **Le code calcule, les agents interprètent.** Aucun niveau, prix, ratio, taille de
   position, statistique ou probabilité n'est calculé « de tête » par un LLM. Tout chiffre
   vient d'un script Python testé, ou d'une source citée avec horodatage.
3. **Pas de chiffre inventé.** Donnée manquante → `"status": "not_found"`. Jamais d'estimation.
4. **Le CVD broker est un proxy.** Volume/delta issus du broker XAUUSD (OTC) → `proxy: true`,
   jamais présenté comme le flux global du marché.
5. **Pas de biais forcé.** Le Director peut et doit conclure `"bias": "undecided"`.
6. **Pas de look-ahead.** Toute lecture de données passe par `as_of` ; rien de postérieur
   à `as_of` n'est accessible.
7. **Modularité.** Ajouter/retirer/remplacer un agent ou une source = un fichier + une ligne
   de configuration (`config/settings.yaml`, `config/sources.yaml`).
8. Python 3.11+, typage strict (`mypy --strict`), `pydantic` v2, `pytest`. Tests hors ligne
   sur fixtures figées ; **aucun test ne dépend du réseau**.

## Conventions

- Heures stockées en **UTC**, affichées en **Europe/Paris**. Datetimes toujours avec fuseau.
- Clés d'API : variables d'environnement uniquement, **jamais dans le dépôt**.
- Les sous-agents ne lancent pas d'autres sous-agents : le Trading Director est la
  session principale (`/plan-du-jour`).
- Toute sortie d'agent est validée contre `gold_daytrader/schemas/` (JSON Schema exportés
  dans `gold_daytrader/schemas/json/`).
- Le rapport doit être lisible sur iPhone (HTML responsive, une colonne).

## Commandes utiles

```bash
pip install -e ".[dev]"
pytest                                   # tests
mypy                                     # typage strict
ruff check . && ruff format --check .    # lint
python -m gold_daytrader.schemas.export  # régénère les JSON Schema après modif d'un modèle
python -m gold_daytrader.compute --as-of 2026-12-01T07:00:00+01:00 \
    --sources tests/fixtures/sources.fixtures.yaml   # Steward + compute sur fixtures réelles
```
