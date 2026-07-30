from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_phase3  # noqa: E402


def test_phase3_verifier_passes() -> None:
    result = verify_phase3.verify()
    assert result["status"] == "PASS", result["errors"]


def test_every_capability_has_locked_provenance_and_json_output() -> None:
    registry = json.loads(
        (ROOT / "planning" / "phase3-capabilities.json").read_text(encoding="utf-8")
    )
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    assert registry["source_commit"] == lock["repositories"]["claude"]["commit"]
    for item in registry["capabilities"]:
        assert item["codex_path"]
        assert item["json_output"]
        assert item["inclusion_reason"]
        assert item["tests"]


def test_later_phases_are_owned() -> None:
    assert not (ROOT / "providers").exists()
    phase4 = json.loads((ROOT / "planning" / "phase4-manifest.json").read_text(encoding="utf-8"))
    assert phase4["status"] == "implementation-complete"
    assert (ROOT / "skills" / "seo-refuter").exists()
    phase5 = json.loads((ROOT / "planning" / "phase5-manifest.json").read_text(encoding="utf-8"))
    assert phase5["status"] == "implementation-complete"
    assert (ROOT / "scripts" / "unlighthouse_run.py").exists()
