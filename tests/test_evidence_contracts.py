from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "phase2" / "captured-homepage.json"
sys.path.insert(0, str(SCRIPTS))

import evidence_contracts as contracts  # noqa: E402


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def measured(key: str, provider: str = "fetch", method: str = "raw") -> dict:
    return {
        "key": key,
        "evidence_type": "http_response",
        "state": "measured",
        "source": {"provider": provider, "method": method},
        "target": {"url": "https://example.com"},
        "payload": {"status": 200, "key": key},
    }


def candidate(severity: str, confidence: float, evidence_keys: list[str]) -> dict:
    return {
        "rule_id": "technical.example",
        "category": "technical",
        "title": "Example finding",
        "description": "Fixture-backed finding used to test severity gates.",
        "severity": severity,
        "confidence": confidence,
        "evidence_keys": evidence_keys,
        "assertion": {"subject": "https://example.com/", "predicate": "works", "value": False},
    }


def fixture_with(evidence: list[dict], findings: list[dict]) -> dict:
    return {
        "capture_version": "1.0",
        "target": {"url": "https://example.com"},
        "evidence": evidence,
        "finding_candidates": findings,
    }


def test_canonical_json_is_order_and_unicode_stable() -> None:
    decomposed = "Cafe\u0301"
    composed = "Caf\u00e9"
    left = {"z": [1.0, -0.0], "name": decomposed}
    right = {"name": composed, "z": [1, 0]}
    assert contracts.canonical_json(left) == contracts.canonical_json(right)
    assert contracts.sha256_identity("test", left) == contracts.sha256_identity("test", right)


def test_non_finite_numbers_are_rejected() -> None:
    with pytest.raises(contracts.ContractError, match="non-finite"):
        contracts.canonical_json({"value": float("nan")})


def test_evidence_identity_ignores_capture_timestamp_but_not_payload() -> None:
    raw = measured("raw")
    raw["captured_at"] = "2026-07-31T00:00:00Z"
    first = contracts.normalize_evidence(raw)
    later = copy.deepcopy(raw)
    later["captured_at"] = "2026-08-01T00:00:00Z"
    assert contracts.normalize_evidence(later)["evidence_id"] == first["evidence_id"]
    changed = copy.deepcopy(raw)
    changed["payload"]["status"] = 404
    assert contracts.normalize_evidence(changed)["evidence_id"] != first["evidence_id"]


def test_missing_provider_is_explicitly_not_measured() -> None:
    raw = {
        "evidence_type": "provider_status",
        "state": "not_measured",
        "source": {"provider": "gsc", "method": "api", "reason": "no credentials"},
        "target": {"domain": "example.com"},
        "payload": None,
    }
    result = contracts.normalize_evidence(raw)
    assert result["state"] == "not_measured"
    assert result["payload"] is None
    assert result["payload_sha256"] is None


def test_not_measured_rejects_fake_zero_payload() -> None:
    raw = {
        "evidence_type": "provider_status",
        "state": "not_measured",
        "source": {"provider": "gsc", "method": "api", "reason": "no credentials"},
        "target": {"domain": "example.com"},
        "payload": {"clicks": 0},
    }
    with pytest.raises(contracts.ContractError, match="payload must be null"):
        contracts.normalize_evidence(raw)


def test_high_finding_requires_measured_direct_evidence() -> None:
    status = {
        "key": "missing",
        "evidence_type": "provider_status",
        "state": "not_measured",
        "source": {"provider": "gsc", "method": "api", "reason": "missing"},
        "target": {"domain": "example.com"},
        "payload": None,
    }
    with pytest.raises(contracts.ContractError, match="unmeasured evidence"):
        contracts.build_replay_bundle(fixture_with([status], [candidate("high", 0.9, ["missing"])]))


def test_critical_finding_requires_two_independent_direct_sources() -> None:
    with pytest.raises(contracts.ContractError, match="two independent"):
        contracts.build_replay_bundle(
            fixture_with([measured("one")], [candidate("critical", 0.95, ["one"])])
        )
    bundle = contracts.build_replay_bundle(
        fixture_with(
            [measured("one", "fetch", "raw"), measured("two", "browser", "dom")],
            [candidate("critical", 0.95, ["one", "two"])],
        )
    )
    assert bundle["findings"][0]["severity"] == "critical"


def test_confidence_gate_fails_closed() -> None:
    with pytest.raises(contracts.ContractError, match="confidence"):
        contracts.build_replay_bundle(
            fixture_with([measured("one")], [candidate("high", 0.74, ["one"])])
        )


def test_fixture_replay_is_byte_deterministic() -> None:
    first = contracts.build_replay_bundle(load_fixture())
    second = contracts.build_replay_bundle(load_fixture())
    assert contracts.canonical_json(first) == contracts.canonical_json(second)
    assert first["analyzer_input_sha256"] == second["analyzer_input_sha256"]
    assert [item["finding_id"] for item in first["findings"]] == [
        item["finding_id"] for item in second["findings"]
    ]


def test_input_order_does_not_change_analyzer_or_finding_output() -> None:
    original = load_fixture()
    reordered = copy.deepcopy(original)
    reordered["evidence"].reverse()
    reordered["finding_candidates"].reverse()
    left = contracts.build_replay_bundle(original)
    right = contracts.build_replay_bundle(reordered)
    assert left["analyzer_input"] == right["analyzer_input"]
    assert left["findings"] == right["findings"]
    assert left["contradictions"] == right["contradictions"]
    assert left["bundle_id"] == right["bundle_id"]


def test_duplicate_evidence_aliases_choose_metadata_deterministically() -> None:
    first_evidence = measured("first")
    second_evidence = copy.deepcopy(first_evidence)
    second_evidence["key"] = "second"
    first_evidence["captured_at"] = "2026-08-02T00:00:00Z"
    second_evidence["captured_at"] = "2026-08-01T00:00:00Z"
    finding = candidate("high", 0.9, ["first", "second"])
    left = contracts.build_replay_bundle(fixture_with([first_evidence, second_evidence], [finding]))
    right = contracts.build_replay_bundle(fixture_with([second_evidence, first_evidence], [finding]))
    assert left["analyzer_input"] == right["analyzer_input"]
    assert left["findings"] == right["findings"]


def test_duplicates_merge_and_contradictions_remain_explicit() -> None:
    bundle = contracts.build_replay_bundle(load_fixture())
    assert len(bundle["findings"]) == 3
    indexability = [item for item in bundle["findings"] if item["category"] == "technical"]
    assert len(indexability) == 2
    merged = next(item for item in indexability if item["assertion"]["value"] is True)
    assert len(merged["evidence_ids"]) == 2
    assert len(bundle["contradictions"]) == 1
    contradiction = bundle["contradictions"][0]
    assert contradiction["status"] == "unresolved"
    assert {item["status"] for item in indexability} == {"contradicted"}
    assert all(contradiction["contradiction_id"] in item["contradiction_ids"] for item in indexability)


def test_provider_coverage_preserves_not_measured() -> None:
    bundle = contracts.build_replay_bundle(load_fixture())
    coverage = {item["provider"]: item["state"] for item in bundle["analyzer_input"]["provider_coverage"]}
    assert coverage["google-search-console"] == "not_measured"


def test_replay_cli_is_offline_and_deterministic() -> None:
    command = [sys.executable, str(SCRIPTS / "replay_evidence.py"), str(FIXTURE), "--json"]
    first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert json.loads(first.stdout) == json.loads(second.stdout)


def test_collect_cli_wraps_saved_payload_deterministically(tmp_path: Path) -> None:
    payload = tmp_path / "capture.json"
    payload.write_text('{"status": 200, "title": "Example"}', encoding="utf-8")
    command = [
        sys.executable,
        str(SCRIPTS / "collect_evidence.py"),
        "--input",
        str(payload),
        "--evidence-type",
        "http_response",
        "--provider",
        "codex-fetch",
        "--method",
        "raw-http",
        "--target",
        "https://example.com",
        "--json",
    ]
    first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert json.loads(first.stdout)["evidence_id"] == json.loads(second.stdout)["evidence_id"]


def test_contract_schema_documents_are_valid_json() -> None:
    schema_dir = ROOT / "contracts"
    for name in (
        "evidence.schema.json",
        "finding.schema.json",
        "contradiction.schema.json",
        "replay-bundle.schema.json",
    ):
        schema = json.loads((schema_dir / name).read_text(encoding="utf-8"))
        assert schema["$schema"].endswith("2020-12/schema")
        assert schema["type"] == "object"


def test_replay_bundle_validates_against_draft_2020_12_schemas() -> None:
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    schemas = {}
    for path in (ROOT / "contracts").glob("*.schema.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        schemas[schema["$id"]] = schema
    registry = Registry().with_resources(
        (schema_id, Resource.from_contents(schema)) for schema_id, schema in schemas.items()
    )
    bundle_schema = schemas["https://codex-seo.local/contracts/replay-bundle.schema.json"]
    bundle = contracts.build_replay_bundle(load_fixture())
    Draft202012Validator(bundle_schema, registry=registry).validate(bundle)
