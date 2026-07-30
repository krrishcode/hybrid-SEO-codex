from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from evidence_contracts import ContractError  # noqa: E402
import specialist_evidence  # noqa: E402


def test_measured_specialist_output_is_deterministic_and_provenanced() -> None:
    first = specialist_evidence.wrap(
        "content-quality", "https://example.com/page", result={"score": 81}
    )
    second = specialist_evidence.wrap(
        "content-quality", "https://example.com/page", result={"score": 81}
    )
    assert first == second
    assert first["state"] == "measured"
    assert first["source"] == {
        "provider": "hybrid-codex-seo", "method": "content-quality"
    }
    assert first["payload"]["source_commit"] == (
        "09d37c7b66ed3ca9c6efbdb765a805a6c76a8f01"
    )
    assert first["payload"]["codex_path"] == "scripts/content_quality.py"


def test_not_measured_preserves_reason_and_null_payload() -> None:
    item = specialist_evidence.wrap(
        "lcp-subparts",
        "example.com",
        state="not_measured",
        reason="Google API key unavailable",
    )
    assert item["state"] == "not_measured"
    assert item["payload"] is None
    assert item["source"]["reason"] == "Google API key unavailable"


def test_unknown_capability_fails_closed() -> None:
    with pytest.raises(ContractError, match="unknown Phase-3 capability"):
        specialist_evidence.wrap("not-real", "example.com", result={})


def test_measured_result_is_required() -> None:
    with pytest.raises(ContractError, match="require a JSON result"):
        specialist_evidence.wrap("content-quality", "example.com")
