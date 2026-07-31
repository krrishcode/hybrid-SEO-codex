#!/usr/bin/env python3
"""Verify Phase-7 benchmarks, maintenance, defects, and signed release integrity."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import benchmark_suite
import release_integrity
import sync_claude_knowledge
import verify_phase6

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "planning" / "phase7-manifest.json"


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}
    phase6 = verify_phase6.verify()
    checks["phase6"] = phase6["status"]
    if phase6["status"] != "PASS":
        errors.append(f"Phase-6 verifier failed: {phase6['errors']}")

    required = [
        MANIFEST,
        ROOT / "planning" / "benchmark-suite.json",
        ROOT / "planning" / "upstream-lag-policy.json",
        ROOT / "planning" / "upstream-status.json",
        ROOT / "planning" / "known-defects.json",
        ROOT / "planning" / "knowledge-sync.json",
        ROOT / "planning" / "final-comparison.json",
        ROOT / "planning" / "release-public-key.pem",
        ROOT / "planning" / "release-manifest.json",
        ROOT / "contracts" / "benchmark-result.schema.json",
        ROOT / "contracts" / "release-manifest.schema.json",
        ROOT / "docs" / "PHASE-7-RELEASE.md",
        ROOT / "docs" / "CLAUDE-VS-HYBRID-EVIDENCE.md",
        ROOT / "scripts" / "benchmark_suite.py",
        ROOT / "scripts" / "upstream_lag.py",
        ROOT / "scripts" / "release_integrity.py",
        ROOT / "scripts" / "sync_claude_knowledge.py",
        ROOT / ".github" / "workflows" / "upstream-lag.yml",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-7 deliverables: {missing}")
        return {"status": "FAIL", "errors": errors, "checks": checks}

    try:
        phase7 = json.loads(MANIFEST.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
        upstream = json.loads(
            (ROOT / "planning" / "upstream-status.json").read_text(encoding="utf-8")
        )
        defects = json.loads(
            (ROOT / "planning" / "known-defects.json").read_text(encoding="utf-8")
        )
        comparison = json.loads(
            (ROOT / "planning" / "final-comparison.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-7 artifact: {exc}"], "checks": checks}

    if phase7.get("phase") != 7 or phase7.get("status") != "implementation-complete":
        errors.append("Phase-7 manifest status is invalid")
    for name in ("codex", "claude"):
        if phase7.get("source", {}).get(f"{name}_commit") != lock["repositories"][name]["commit"]:
            errors.append(f"Phase-7 {name} source does not match lock")

    benchmark = benchmark_suite.run()
    checks["benchmark"] = benchmark["metrics"]
    checks["benchmark_status"] = benchmark["status"]
    expected_metrics = {
        "precision": 1.0,
        "recall": 1.0,
        "false_positive_rate": 0.0,
        "expectation_coverage": 1.0,
        "reproducibility": 1.0,
    }
    if benchmark["status"] != "PASS" or benchmark["metrics"] != expected_metrics:
        errors.append(f"benchmark gate failed or thresholds were weakened: {benchmark}")

    knowledge = sync_claude_knowledge.check_sync()
    checks["knowledge_sync"] = knowledge
    if knowledge["status"] != "PASS":
        errors.append(f"Claude SEO knowledge sync failed: {knowledge['errors']}")

    checks["upstream_status"] = upstream["status"]
    for name, locked in lock["repositories"].items():
        record = upstream.get("repositories", {}).get(name, {})
        if record.get("latest_commit") != locked["commit"] or record.get("status") != "current":
            errors.append(f"{name} upstream snapshot is stale or requires review")
    if upstream.get("automatic_merge") is not False:
        errors.append("upstream monitor must never auto-merge")

    summary = defects.get("summary", {})
    checks["defect_summary"] = summary
    for key in ("critical_open", "high_open", "critical_waived", "high_waived"):
        if summary.get(key) != 0:
            errors.append(f"defect exit gate is not clear: {key}={summary.get(key)}")
    unresolved = [
        item.get("defect_id")
        for item in defects.get("defects", [])
        if item.get("severity") in {"critical", "high"} and item.get("status") != "resolved"
    ]
    if unresolved:
        errors.append(f"unresolved Critical/High defects: {unresolved}")

    actual_inventory = {
        "skills": sum(
            1 for path in (ROOT / "skills").iterdir()
            if path.is_dir() and (path / "SKILL.md").is_file()
        ),
        "toml_agents": len(list((ROOT / "agents").glob("seo-*.toml"))),
        "extensions": len([path for path in (ROOT / "extensions").iterdir() if path.is_dir()]),
    }
    checks["hybrid_inventory"] = actual_inventory
    if comparison.get("hybrid_inventory") != actual_inventory:
        errors.append("final comparison Hybrid inventory does not match disk")
    if comparison.get("claude_inventory") != {
        "skills": 25, "markdown_agents": 18, "extensions": 8
    }:
        errors.append("final comparison Claude inventory does not match locked Phase-0 evidence")

    release = release_integrity.verify()
    checks["release_integrity"] = release
    if release["status"] != "PASS":
        errors.append(f"signed release integrity failed: {release['errors']}")
    else:
        release_manifest = json.loads(
            (ROOT / "planning" / "release-manifest.json").read_text(encoding="utf-8")
        )
        try:
            from jsonschema import Draft202012Validator, FormatChecker

            release_schema = json.loads(
                (ROOT / "contracts" / "release-manifest.schema.json").read_text(encoding="utf-8")
            )
            schema_errors = sorted(
                Draft202012Validator(
                    release_schema, format_checker=FormatChecker()
                ).iter_errors(release_manifest),
                key=lambda item: list(item.path),
            )
        except (OSError, json.JSONDecodeError) as exc:
            schema_errors = [exc]
        checks["release_schema_errors"] = [str(item) for item in schema_errors]
        if schema_errors:
            errors.append(f"signed release manifest schema failed: {schema_errors[0]}")
        for name, locked in lock["repositories"].items():
            if release_manifest["locked_inputs"][name]["commit"] != locked["commit"]:
                errors.append(f"signed release {name} input does not match lock")

    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if "Hybrid Phase 7 release candidate" not in changelog:
        errors.append("CHANGELOG is missing the Phase-7 release candidate")
    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = verify()
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else f"Phase 7: {result['status']}")
    if not args.json:
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
