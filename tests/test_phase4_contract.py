from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_phase4  # noqa: E402


def test_phase4_verifier_passes() -> None:
    result = verify_phase4.verify()
    assert result["status"] == "PASS", result["errors"]


def test_phase4_sources_match_both_locked_commits() -> None:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "planning" / "phase4-manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"]["codex_commit"] == lock["repositories"]["codex"]["commit"]
    assert manifest["source"]["claude_commit"] == lock["repositories"]["claude"]["commit"]
    assert manifest["source"]["direct_claude_ports"] == []


def test_phase5_components_are_owned() -> None:
    assert not (ROOT / "providers").exists()
    manifest = json.loads((ROOT / "planning" / "phase5-manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "implementation-complete"
    assert (ROOT / "scripts" / "unlighthouse_run.py").exists()
