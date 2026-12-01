from __future__ import annotations

import pytest
from pydantic import ValidationError

from gold_daytrader.schemas import DataQualityReport, RiskCheckReport, SourceRef

TS = "2026-12-02T06:30:00+01:00"


def _dq(status: str, check_statuses: list[str]) -> dict[str, object]:
    return {
        "run_id": TS,
        "as_of": TS,
        "status": status,
        "checks": [{"name": "freshness", "feed": "xauusd_bars", "status": s} for s in check_statuses],
    }


@pytest.mark.parametrize(
    ("checks", "status"),
    [([], "ok"), (["ok", "warn"], "degraded"), (["warn", "fail"], "failed")],
)
def test_status_derived_from_checks(checks: list[str], status: str) -> None:
    r = DataQualityReport.model_validate(_dq(status, checks))
    assert r.report_allowed is (status != "failed")


def test_inconsistent_status_rejected() -> None:
    with pytest.raises(ValidationError, match="incohérent"):
        DataQualityReport.model_validate(_dq("ok", ["fail"]))


def test_found_source_needs_timestamp() -> None:
    with pytest.raises(ValidationError):
        SourceRef(name="FRED:DGS10", status="ok")
    SourceRef(name="FRED:DGS10", status="not_found")


def test_risk_verdict_is_worst_rule() -> None:
    base = {
        "run_id": TS,
        "as_of": TS,
        "account_currency": "EUR",
        "scenarios": [
            {
                "scenario_id": "S1",
                "verdict": "WARN",
                "rules": [
                    {"rule": "min_reward_risk", "verdict": "PASS", "detail": "R:R 2.1 >= 1.5"},
                    {"rule": "news_blackout", "verdict": "BLOCK", "detail": "CPI à 14:30"},
                ],
            }
        ],
    }
    with pytest.raises(ValidationError, match="pire règle"):
        RiskCheckReport.model_validate(base)
    base["scenarios"][0]["verdict"] = "BLOCK"  # type: ignore[index]
    RiskCheckReport.model_validate(base)
