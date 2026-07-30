#!/usr/bin/env python3
"""Verify Phase-4 routing, refutation, synthesis, and report contracts."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import evidence_contracts
import seo_orchestrate
import verify_phase3

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "planning" / "phase4-manifest.json"
FIXTURE = ROOT / "tests" / "fixtures" / "phase4" / "multi-specialist-audit.json"


def _help(path: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, str(path), "--help"], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    return result.returncode == 0, (result.stderr or result.stdout).strip()[:300]


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase3 = verify_phase3.verify()
    checks["phase3"] = phase3["status"]
    if phase3["status"] != "PASS":
        errors.append(f"Phase-3 verifier failed: {phase3['errors']}")

    required = [
        MANIFEST, ROOT / "docs" / "PHASE-4-ORCHESTRATION.md",
        ROOT / "planning" / "phase4-routes.json",
        ROOT / "contracts" / "specialist-output.schema.json",
        ROOT / "contracts" / "refuter-decision.schema.json",
        ROOT / "contracts" / "audit-report.schema.json",
        ROOT / "contracts" / "AGENT-OUTPUT.md",
        ROOT / "scripts" / "seo_orchestrate.py",
        ROOT / "scripts" / "seo_refuter.py",
        ROOT / "skills" / "seo-refuter" / "SKILL.md",
        ROOT / "agents" / "seo-refuter.toml",
        FIXTURE,
        ROOT / "tests" / "test_phase4_orchestration.py",
        ROOT / "tests" / "test_phase4_contract.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-4 deliverables: {missing}")

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-4 artifact: {exc}"], "checks": checks}

    if manifest.get("phase") != 4 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-4 manifest status is invalid")
    if manifest.get("source", {}).get("codex_commit") != lock["repositories"]["codex"]["commit"]:
        errors.append("Phase-4 Codex source does not match lock")
    if manifest.get("source", {}).get("claude_commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("Phase-4 Claude source does not match lock")

    try:
        first = seo_orchestrate.orchestrate(fixture)
        second = seo_orchestrate.orchestrate(fixture)
    except Exception as exc:
        return {"status": "FAIL", "errors": [f"Phase-4 replay failed: {exc}"], "checks": checks}
    identical = evidence_contracts.canonical_json(first) == evidence_contracts.canonical_json(second)
    checks["offline_replay_identical"] = identical
    checks["report_id"] = first["report_id"]
    checks["evidence_count"] = len(first["evidence"])
    checks["finding_count"] = len(first["findings"])
    checks["contradiction_count"] = len(first["contradictions"])
    checks["rejected_candidate_count"] = len(first["rejected_candidates"])
    checks["actionable_count"] = len(first["actionable_finding_ids"])
    checks["health"] = first["health"]
    if not identical:
        errors.append("Phase-4 fixture replay is not deterministic")
    if not first["contradictions"] or any(item["status"] != "unresolved" for item in first["contradictions"]):
        errors.append("fixture does not preserve an unresolved contradiction")
    critical_rejections = [
        item for item in first["rejected_candidates"] if item["severity"] == "critical"
    ]
    if not critical_rejections:
        errors.append("fixture does not reject an unsupported Critical candidate")
    decision_by_subject = {item["subject_id"]: item for item in first["refuter_decisions"]}
    if any(decision_by_subject[item["candidate_id"]]["decision"] != "reject" for item in critical_rejections):
        errors.append("unsupported Critical candidate was not rejected by refuter")
    if first["health"].get("missing_is_zero") is not False:
        errors.append("health score does not preserve missing-is-not-zero policy")

    agent_paths = sorted((ROOT / "agents").glob("seo-*.toml"))
    missing_markers = [
        path.name for path in agent_paths
        if "PHASE4_SHARED_CONTRACT_V1" not in path.read_text(encoding="utf-8")
    ]
    checks["agent_contract_count"] = len(agent_paths)
    checks["agents_missing_contract"] = missing_markers
    if len(agent_paths) != 26 or missing_markers:
        errors.append(f"shared TOML agent contract incomplete: {missing_markers}")

    cli = {}
    for name in ("seo_orchestrate.py", "seo_refuter.py"):
        ok, detail = _help(ROOT / "scripts" / name)
        cli[name] = ok
        if not ok:
            errors.append(f"{name} --help failed: {detail}")
    checks["cli_help"] = cli

    network_imports = {}
    for name in ("seo_orchestrate.py", "seo_refuter.py"):
        source = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        found = [token for token in ("import requests", "urllib.request", "http.client") if token in source]
        network_imports[name] = found
        if found:
            errors.append(f"{name} is not network-free: {found}")
    checks["network_imports"] = network_imports

    phase5_manifest = ROOT / "planning" / "phase5-manifest.json"
    phase5_owned = False
    if phase5_manifest.is_file():
        try:
            phase5_owned = json.loads(phase5_manifest.read_text(encoding="utf-8")).get("status") == "implementation-complete"
        except (OSError, json.JSONDecodeError):
            pass
    phase5_paths = [ROOT / "providers"]
    if not phase5_owned:
        phase5_paths.append(ROOT / "scripts" / "unlighthouse_run.py")
    present = [str(path.relative_to(ROOT)) for path in phase5_paths if path.exists()]
    checks["unowned_phase5_paths"] = present
    if present:
        errors.append(f"Phase-5 scope introduced early: {present}")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 4: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
