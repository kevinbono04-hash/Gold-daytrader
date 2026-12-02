"""data_quality.json écrit par le Data Steward."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .common import SCHEMA_VERSION, RunStatus, SourceRef, StrictModel

CheckStatus = Literal["ok", "warn", "fail", "skipped"]  # skipped = contrôle impossible (source absente)


class QualityCheck(StrictModel):
    name: str = Field(min_length=1, description="Ex. 'freshness', 'gaps', 'duplicates', 'dst_offset', 'spread'")
    feed: str = Field(min_length=1)
    status: CheckStatus
    detail: str = ""
    metric: float | None = None
    threshold: float | None = None


class DataQualityReport(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    run_id: AwareDatetime
    as_of: AwareDatetime
    status: RunStatus
    checks: list[QualityCheck] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _status_matches_checks(self) -> DataQualityReport:
        statuses = {c.status for c in self.checks}
        expected: RunStatus = "failed" if "fail" in statuses else "degraded" if "warn" in statuses else "ok"
        if self.status != expected:
            raise ValueError(f"status '{self.status}' incohérent avec les contrôles (attendu '{expected}')")
        return self

    @property
    def report_allowed(self) -> bool:
        """Si 'failed', seul un avis d'abstention est produit."""
        return self.status != "failed"
