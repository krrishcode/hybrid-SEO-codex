#!/usr/bin/env python3
"""Load and enforce the checked-in Phase-6 runtime budgets."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUDGET_PATH = ROOT / "planning" / "performance-budgets.json"


class RuntimeLimitError(ValueError):
    """Raised when a requested runtime limit exceeds the supported budget."""


@lru_cache(maxsize=1)
def load_budgets() -> dict[str, Any]:
    value = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    if value.get("schema_version") != "1.0":
        raise RuntimeLimitError("unsupported performance budget schema")
    return value


def bounded_int(value: int, *, section: str, minimum_key: str | None, maximum_key: str) -> int:
    budget = load_budgets().get(section, {})
    minimum = int(budget.get(minimum_key, 1)) if minimum_key else 1
    maximum = int(budget[maximum_key])
    if not minimum <= value <= maximum:
        raise RuntimeLimitError(
            f"{section} value must be between {minimum} and {maximum}; received {value}"
        )
    return value


def default(section: str, key: str) -> int:
    return int(load_budgets()[section][key])
