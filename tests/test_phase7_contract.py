from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_integrity  # noqa: E402
import verify_phase7  # noqa: E402


def test_phase7_verifier_passes() -> None:
    result = verify_phase7.verify()
    assert result["status"] == "PASS", result["errors"]


def test_phase6_historical_phase7_gate_remains_truthful() -> None:
    phase6 = json.loads((ROOT / "planning" / "phase6-manifest.json").read_text(encoding="utf-8"))
    phase7 = json.loads((ROOT / "planning" / "phase7-manifest.json").read_text(encoding="utf-8"))
    assert phase6["phase7_entry_gate"]["phase7_features_present"] is False
    assert phase7["phase"] == 7
    assert phase7["status"] == "implementation-complete"


def test_checked_in_release_manifest_signature_and_files_verify() -> None:
    result = release_integrity.verify()
    assert result["status"] == "PASS", result["errors"]
    assert result["signature_algorithm"] == "Ed25519"


def test_defect_gate_has_no_open_or_waived_critical_high_items() -> None:
    defects = json.loads((ROOT / "planning" / "known-defects.json").read_text(encoding="utf-8"))
    assert defects["summary"] == {
        "critical_open": 0,
        "high_open": 0,
        "critical_waived": 0,
        "high_waived": 0,
    }
