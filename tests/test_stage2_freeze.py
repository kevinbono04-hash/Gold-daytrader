"""Gel des plans de l'étape 2 : empreintes et détection de modification après gel."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gold_daytrader.research.stage2 import evaluate_stage2, freeze


def _runs(tmp_path: Path) -> Path:
    root = tmp_path / "runs"
    for d in ("2026-03-04", "2026-03-13"):
        (root / d).mkdir(parents=True)
        for name in ("plan_B.json", "plan_C.json", "plan_C_draft.json", "evidence_matrix.json"):
            (root / d / name).write_text(json.dumps({"jour": d, "f": name}))
    return root


def test_freeze_covers_b_c_and_draft_only(tmp_path: Path) -> None:
    root = _runs(tmp_path)
    man = freeze(root, tmp_path / "manifest.json")
    assert len(man) == 6
    assert all(k.endswith(("plan_B.json", "plan_C.json", "plan_C_draft.json")) for k in man)
    saved = json.loads((tmp_path / "manifest.json").read_text())
    assert saved["plans"] == man


def test_evaluate_refuses_plan_modified_after_freeze(tmp_path: Path) -> None:
    root = _runs(tmp_path)
    freeze(root, tmp_path / "manifest.json")
    (root / "2026-03-13" / "plan_C.json").write_text("{}")
    with pytest.raises(RuntimeError, match="modifié après gel"):
        evaluate_stage2(root, [], {}, None, tmp_path / "manifest.json")
