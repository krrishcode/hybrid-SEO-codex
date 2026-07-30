from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_phase0  # noqa: E402


def test_phase0_verifier_passes() -> None:
    result = verify_phase0.verify()
    assert result["status"] == "PASS", result["errors"]


def test_upstream_commits_are_full_sha256_length() -> None:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    for repository in lock["repositories"].values():
        assert len(repository["commit"]) == 40
        assert all(character in "0123456789abcdef" for character in repository["commit"])


def test_phase0_records_clean_historical_feature_boundary() -> None:
    manifest = json.loads((ROOT / "planning" / "phase0-manifest.json").read_text(encoding="utf-8"))
    assert manifest["phase1_entry_gate"]["working_tree_contains_no_feature_ports"] is True
    assert not (ROOT / "providers").exists()
    phase4 = json.loads((ROOT / "planning" / "phase4-manifest.json").read_text(encoding="utf-8"))
    assert phase4["status"] == "implementation-complete"
    assert (ROOT / "skills" / "seo-refuter").exists()
