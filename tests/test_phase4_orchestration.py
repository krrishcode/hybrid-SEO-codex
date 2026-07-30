from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "phase4" / "multi-specialist-audit.json"
sys.path.insert(0, str(SCRIPTS))

import evidence_contracts  # noqa: E402
import seo_orchestrate  # noqa: E402
import seo_refuter  # noqa: E402


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def build_report() -> dict:
    return seo_orchestrate.orchestrate(load_fixture())


def test_multi_specialist_report_is_byte_deterministic() -> None:
    first = build_report()
    second = build_report()
    assert evidence_contracts.canonical_json(first) == evidence_contracts.canonical_json(second)
    assert first["report_id"] == second["report_id"]


def test_report_is_traceable_and_schema_validated() -> None:
    report = build_report()
    assert report["report_id"].startswith("report_")
    assert len(report["evidence"]) == 8
    assert len(report["findings"]) == 7
    assert all(item["evidence_ids"] for item in report["findings"])
    assert all(item["source"]["provider"] for item in report["evidence"])


def test_unsupported_critical_candidate_is_rejected_not_published() -> None:
    report = build_report()
    rejected = report["rejected_candidates"]
    assert len(rejected) == 1
    assert rejected[0]["severity"] == "critical"
    assert "two independent" in rejected[0]["reason"]
    decision = next(
        item for item in report["refuter_decisions"]
        if item["subject_id"] == rejected[0]["candidate_id"]
    )
    assert decision["decision"] == "reject"
    assert decision["final_severity"] is None
    assert all(item["severity"] != "critical" for item in report["findings"])


def test_unresolved_conflict_remains_explicit_and_is_deferred() -> None:
    report = build_report()
    assert len(report["contradictions"]) == 1
    contradiction = report["contradictions"][0]
    assert contradiction["status"] == "unresolved"
    decisions = {
        item["subject_id"]: item for item in report["refuter_decisions"]
    }
    assert {
        decisions[finding_id]["decision"] for finding_id in contradiction["finding_ids"]
    } == {"defer"}
    assert not set(contradiction["finding_ids"]) & set(report["actionable_finding_ids"])


def test_root_cause_dedup_keeps_one_primary_action() -> None:
    report = build_report()
    group = next(
        item for item in report["root_cause_groups"]
        if item["root_cause"] == "weak-primary-content"
    )
    assert len(group["finding_ids"]) == 2
    assert group["primary_finding_id"] in report["actionable_finding_ids"]
    assert len(group["suppressed_action_finding_ids"]) == 1
    assert group["suppressed_action_finding_ids"][0] not in report["actionable_finding_ids"]
    assert group["specialists"] == ["seo-content", "seo-sxo"]


def test_health_score_is_coverage_aware_and_missing_is_not_zero() -> None:
    health = build_report()["health"]
    assert health["status"] == "provisional"
    assert health["measurement_coverage"] == 0.68
    assert health["health_score"] == health["observed_score"] == 81.85
    assert health["missing_is_zero"] is False
    categories = {item["category"]: item for item in health["categories"]}
    assert categories["technical"]["state"] == "contested"
    assert categories["technical"]["score"] is None
    assert categories["performance"]["state"] == "not_measured"
    assert categories["performance"]["score"] is None


def test_health_score_is_suppressed_below_minimum_coverage() -> None:
    fixture = load_fixture()
    fixture["specialists"] = [
        item for item in fixture["specialists"]
        if item["specialist"] in {"seo-content", "seo-performance"}
    ]
    health = seo_orchestrate.orchestrate(fixture)["health"]
    assert health["measurement_coverage"] == 0.23
    assert health["observed_score"] == 82
    assert health["health_score"] is None
    assert health["status"] == "insufficient_coverage"


def test_evidence_aware_routing_selects_defers_and_skips() -> None:
    routing = {item["agent"]: item for item in build_report()["routing"]}
    assert routing["seo-ecommerce"]["status"] == "selected"
    assert routing["seo-performance"]["status"] == "deferred"
    assert routing["seo-cluster"]["status"] == "deferred"
    assert routing["seo-google"]["status"] == "skipped"
    assert routing["seo-refuter"]["status"] == "selected"
    assert routing["seo-refuter"]["specialist_output_state"] == "internal"


def test_partial_only_medium_finding_is_downgraded() -> None:
    fixture = {
        "target": {"url": "https://example.com"},
        "evidence": [{
            "key": "partial",
            "evidence_type": "http_response",
            "state": "partial",
            "source": {"provider": "fetch", "method": "bounded"},
            "target": {"url": "https://example.com"},
            "payload": {"title": "Example"},
        }],
        "finding_candidates": [{
            "rule_id": "content.partial",
            "category": "content",
            "title": "Partial content issue",
            "description": "Only a bounded fragment was captured.",
            "severity": "medium",
            "confidence": 0.7,
            "evidence_keys": ["partial"],
            "assertion": {"subject": "https://example.com/", "predicate": "content_complete", "value": False},
        }],
    }
    bundle = evidence_contracts.build_replay_bundle(fixture)
    decision = seo_refuter.review(bundle["findings"], bundle["analyzer_input"]["evidence"])[0]
    assert decision["decision"] == "downgrade"
    assert decision["original_severity"] == "medium"
    assert decision["final_severity"] == "low"


def test_orchestration_cli_replays_identically() -> None:
    command = [sys.executable, str(SCRIPTS / "seo_orchestrate.py"), str(FIXTURE), "--json"]
    first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert json.loads(first.stdout) == json.loads(second.stdout)


def test_all_toml_agents_declare_shared_phase4_contract() -> None:
    agents = sorted((ROOT / "agents").glob("seo-*.toml"))
    assert len(agents) == 26
    for path in agents:
        assert "PHASE4_SHARED_CONTRACT_V1" in path.read_text(encoding="utf-8"), path.name


def test_specialist_schema_rejects_score_without_evidence() -> None:
    output = copy.deepcopy(load_fixture()["specialists"][0])
    output["category_scores"][0]["evidence_keys"] = []
    try:
        seo_orchestrate._validate_instance(output, seo_orchestrate.SPECIALIST_SCHEMA)
    except evidence_contracts.ContractError as exc:
        assert "evidence_keys" in str(exc)
    else:
        raise AssertionError("empty score evidence should fail the shared contract")
