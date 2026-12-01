from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "tests" / "fixtures" / "examples"


def load_example(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return data


@pytest.fixture
def macro_report() -> dict[str, Any]:
    return load_example("agent_macro.json")


@pytest.fixture
def plan_dict() -> dict[str, Any]:
    return load_example("plan.json")
