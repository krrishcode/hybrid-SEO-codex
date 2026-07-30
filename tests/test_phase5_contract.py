from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_phase5  # noqa: E402


def test_phase5_verifier_passes() -> None:
    result = verify_phase5.verify()
    assert result["status"] == "PASS", result["errors"]


def test_phase5_sources_match_both_locked_commits() -> None:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "planning" / "phase5-manifest.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "planning" / "provider-capabilities.json").read_text(encoding="utf-8"))
    assert manifest["source"]["codex_commit"] == lock["repositories"]["codex"]["commit"]
    assert manifest["source"]["claude_commit"] == lock["repositories"]["claude"]["commit"]
    assert registry["source"]["locked_claude_commit"] == lock["repositories"]["claude"]["commit"]


def test_phase5_historical_phase6_gate_remains_truthful() -> None:
    manifest = json.loads((ROOT / "planning" / "phase5-manifest.json").read_text(encoding="utf-8"))
    assert manifest["phase6_entry_gate"]["phase6_features_present"] is False
    phase6 = json.loads((ROOT / "planning" / "phase6-manifest.json").read_text(encoding="utf-8"))
    assert phase6["phase"] == 6
    assert phase6["status"] == "implementation-complete"
