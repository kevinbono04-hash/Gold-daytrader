from __future__ import annotations

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from gold_daytrader.schemas import AgentReport
from gold_daytrader.schemas.common import count_sentences


def test_example_is_valid(macro_report: dict[str, Any]) -> None:
    r = AgentReport.model_validate(macro_report)
    assert r.events[0].consensus.status == "not_found"


@pytest.mark.parametrize("strength", [-1, 4])
def test_strength_bounds(macro_report: dict[str, Any], strength: int) -> None:
    macro_report["findings"][0]["strength"] = strength
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_fact_without_evidence_rejected(macro_report: dict[str, Any]) -> None:
    macro_report["findings"][0]["evidence"] = []
    with pytest.raises(ValidationError, match="au moins une preuve"):
        AgentReport.model_validate(macro_report)


def test_hypothesis_may_have_no_evidence(macro_report: dict[str, Any]) -> None:
    f = macro_report["findings"][0]
    f.update(type="hypothesis", evidence=[], depends_on_data=[])
    AgentReport.model_validate(macro_report)


def test_found_consensus_requires_source_and_timestamp(macro_report: dict[str, Any]) -> None:
    macro_report["events"][0]["consensus"] = {"status": "found", "value": 53.0}
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_not_found_cannot_carry_value(macro_report: dict[str, Any]) -> None:
    macro_report["events"][0]["consensus"] = {"status": "not_found", "value": 53.0}
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_lookahead_evidence_rejected(macro_report: dict[str, Any]) -> None:
    macro_report["findings"][0]["evidence"][0]["timestamp"] = "2026-12-02T08:00:00+01:00"
    with pytest.raises(ValidationError, match="look-ahead"):
        AgentReport.model_validate(macro_report)


def test_naive_datetime_rejected(macro_report: dict[str, Any]) -> None:
    macro_report["as_of"] = "2026-12-02T06:30:00"
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_blackout_must_contain_event(macro_report: dict[str, Any]) -> None:
    macro_report["events"][0]["blackout"] = {
        "start": "2026-12-02T16:01:00+01:00",
        "end": "2026-12-02T16:05:00+01:00",
    }
    with pytest.raises(ValidationError, match="blackout"):
        AgentReport.model_validate(macro_report)


def test_challenge_requires_evidence(macro_report: dict[str, Any]) -> None:
    macro_report["challenges"] = [
        {
            "target_agent": "market-structure",
            "finding_id": "MS-03",
            "argument": "Par principe",
            "evidence": [],
        }
    ]
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_unknown_field_rejected(macro_report: dict[str, Any]) -> None:
    macro_report["opinion"] = "ça va monter"
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)


def test_duplicate_finding_ids(macro_report: dict[str, Any]) -> None:
    macro_report["findings"].append(copy.deepcopy(macro_report["findings"][0]))
    with pytest.raises(ValidationError, match="dupliqués"):
        AgentReport.model_validate(macro_report)


def test_summary_max_three_sentences(macro_report: dict[str, Any]) -> None:
    macro_report["summary"] = "Un. Deux. Trois. Quatre."
    with pytest.raises(ValidationError, match="3 phrases"):
        AgentReport.model_validate(macro_report)


@pytest.mark.parametrize(
    ("text", "n"),
    [("", 0), ("Une phrase.", 1), ("Une. Deux", 2), ("Le taux est à 1.85 %. Ok.", 2)],
)
def test_count_sentences(text: str, n: int) -> None:
    assert count_sentences(text) == n


def test_failed_report_has_no_findings(macro_report: dict[str, Any]) -> None:
    macro_report["status"] = "failed"
    with pytest.raises(ValidationError):
        AgentReport.model_validate(macro_report)
