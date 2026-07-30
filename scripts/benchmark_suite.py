#!/usr/bin/env python3
"""Run deterministic Phase-7 offline SEO quality benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import evidence_contracts
import seo_orchestrate

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SUITE = ROOT / "planning" / "benchmark-suite.json"


class BenchmarkError(ValueError):
    """Raised when a benchmark definition is invalid."""


def _ratio(numerator: int, denominator: int, *, empty: float = 1.0) -> float:
    return round(numerator / denominator, 6) if denominator else empty


def run(suite_path: Path = DEFAULT_SUITE) -> dict[str, Any]:
    suite_path = suite_path.resolve()
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    cases = suite.get("cases")
    runs_per_case = int(suite.get("runs_per_case", 0))
    if suite.get("schema_version") != "1.0" or not isinstance(cases, list) or not cases:
        raise BenchmarkError("benchmark suite requires at least one case")
    if not 2 <= runs_per_case <= 10:
        raise BenchmarkError("runs_per_case must be between 2 and 10")

    true_positive = false_positive = false_negative = true_negative = 0
    expectations_total = expectations_passed = reproducible_cases = 0
    case_results: list[dict[str, Any]] = []
    for case in cases:
        fixture_path = ROOT / str(case["fixture"])
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        reports = [seo_orchestrate.orchestrate(fixture) for _ in range(runs_per_case)]
        canonical = [evidence_contracts.canonical_json(item) for item in reports]
        reproducible = len(set(canonical)) == 1
        reproducible_cases += int(reproducible)
        report = reports[0]

        actual = {str(item["title"]) for item in report["findings"]}
        expected = {str(item) for item in case.get("expected_finding_titles", [])}
        forbidden = {str(item) for item in case.get("forbidden_finding_titles", [])}
        matched = actual & expected
        unexpected = actual - expected
        missing = expected - actual
        forbidden_present = actual & forbidden
        tp = len(matched)
        fp = len(unexpected | forbidden_present)
        fn = len(missing)
        slots = int(case.get("negative_control_slots", 0))
        tn = max(slots - fp, 0)
        true_positive += tp
        false_positive += fp
        false_negative += fn
        true_negative += tn

        assertions = [
            not missing,
            not unexpected,
            not forbidden_present,
            report["health"]["status"] == case["expected_health_status"],
            len(report["contradictions"]) == int(case["expected_contradictions"]),
            len(report["rejected_candidates"]) == int(case["expected_rejected_candidates"]),
            report["health"]["missing_is_zero"] is False,
            reproducible,
        ]
        expectations_total += len(assertions)
        expectations_passed += sum(int(item) for item in assertions)
        case_results.append({
            "case_id": case["case_id"],
            "fixture_sha256": evidence_contracts.sha256_identity("benchmark-fixture", fixture),
            "report_id": report["report_id"],
            "runs": runs_per_case,
            "reproducible": reproducible,
            "expected_findings": sorted(expected),
            "actual_findings": sorted(actual),
            "missing_findings": sorted(missing),
            "unexpected_findings": sorted(unexpected),
            "forbidden_findings_present": sorted(forbidden_present),
            "health_status": report["health"]["status"],
            "contradiction_count": len(report["contradictions"]),
            "rejected_candidate_count": len(report["rejected_candidates"]),
            "assertions_passed": sum(int(item) for item in assertions),
            "assertions_total": len(assertions),
        })

    metrics = {
        "precision": _ratio(true_positive, true_positive + false_positive),
        "recall": _ratio(true_positive, true_positive + false_negative),
        "false_positive_rate": _ratio(false_positive, false_positive + true_negative, empty=0.0),
        "expectation_coverage": _ratio(expectations_passed, expectations_total),
        "reproducibility": _ratio(reproducible_cases, len(cases)),
    }
    thresholds = suite["thresholds"]
    comparisons = {
        "precision": metrics["precision"] >= float(thresholds["minimum_precision"]),
        "recall": metrics["recall"] >= float(thresholds["minimum_recall"]),
        "false_positive_rate": metrics["false_positive_rate"] <= float(thresholds["maximum_false_positive_rate"]),
        "expectation_coverage": metrics["expectation_coverage"] >= float(thresholds["minimum_expectation_coverage"]),
        "reproducibility": metrics["reproducibility"] >= float(thresholds["minimum_reproducibility"]),
    }
    failures = sorted(name for name, passed in comparisons.items() if not passed)
    return {
        "schema_version": "1.0",
        "suite_id": suite["suite_id"],
        "status": "PASS" if not failures else "FAIL",
        "metrics": metrics,
        "thresholds": thresholds,
        "cases": case_results,
        "threshold_failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", type=Path, default=DEFAULT_SUITE)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.suite)
    except (OSError, json.JSONDecodeError, BenchmarkError, evidence_contracts.ContractError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    if args.json or not args.output:
        sys.stdout.write(rendered)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
