from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_contracts  # noqa: E402
import verify_phase2  # noqa: E402


def test_phase2_verifier_passes() -> None:
    result = verify_phase2.verify()
    assert result["status"] == "PASS", result["errors"]


def test_phase2_sources_match_both_locked_commits() -> None:
    lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "planning" / "phase2-manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"]["codex_commit"] == lock["repositories"]["codex"]["commit"]
    assert manifest["source"]["claude_commit"] == lock["repositories"]["claude"]["commit"]


def test_phase2_fixture_replays_to_same_ids() -> None:
    fixture = evidence_contracts.load_fixture(
        ROOT / "tests" / "fixtures" / "phase2" / "captured-homepage.json"
    )
    first = evidence_contracts.build_replay_bundle(fixture)
    second = evidence_contracts.build_replay_bundle(fixture)
    assert first["analyzer_input_sha256"] == second["analyzer_input_sha256"]
    assert first["output_sha256"] == second["output_sha256"]
    assert [item["finding_id"] for item in first["findings"]] == [
        item["finding_id"] for item in second["findings"]
    ]


def test_later_phase_paths_are_owned_or_absent() -> None:
    assert not (ROOT / "knowledge").exists()
    assert not (ROOT / "providers").exists()
    phase4 = json.loads((ROOT / "planning" / "phase4-manifest.json").read_text(encoding="utf-8"))
    assert phase4["status"] == "implementation-complete"
    assert (ROOT / "skills" / "seo-refuter").exists()
