from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import benchmark_suite  # noqa: E402

jsonschema = pytest.importorskip("jsonschema")


def test_golden_benchmark_thresholds_pass() -> None:
    result = benchmark_suite.run()
    assert result["status"] == "PASS", result["threshold_failures"]
    assert result["metrics"] == {
        "precision": 1.0,
        "recall": 1.0,
        "false_positive_rate": 0.0,
        "expectation_coverage": 1.0,
        "reproducibility": 1.0,
    }
    assert all(case["reproducible"] for case in result["cases"])


def test_benchmark_result_matches_schema() -> None:
    result = benchmark_suite.run()
    schema = json.loads(
        (ROOT / "contracts" / "benchmark-result.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(result, schema)


def test_clean_and_missing_controls_emit_no_false_findings() -> None:
    result = benchmark_suite.run()
    controls = {
        case["case_id"]: case
        for case in result["cases"]
        if case["case_id"] in {"clean-site-control", "missing-data-is-not-zero"}
    }
    assert set(controls) == {"clean-site-control", "missing-data-is-not-zero"}
    assert all(not case["actual_findings"] for case in controls.values())
    assert controls["missing-data-is-not-zero"]["health_status"] == "insufficient_coverage"


def test_weakened_threshold_fails_the_expected_metric(tmp_path: Path) -> None:
    suite = json.loads(
        (ROOT / "planning" / "benchmark-suite.json").read_text(encoding="utf-8")
    )
    suite["cases"][0]["expected_finding_titles"].append("Deliberately missing golden issue")
    path = tmp_path / "failing-suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")
    result = benchmark_suite.run(path)
    assert result["status"] == "FAIL"
    assert "recall" in result["threshold_failures"]
    assert "expectation_coverage" in result["threshold_failures"]
