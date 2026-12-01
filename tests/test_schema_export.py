from __future__ import annotations

from gold_daytrader.schemas import export


def test_exported_json_schemas_are_up_to_date() -> None:
    assert export.main(["--check"]) == 0, "lancer: python -m gold_daytrader.schemas.export"
