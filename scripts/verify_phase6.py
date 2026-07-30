#!/usr/bin/env python3
"""Verify Phase-6 packaging, bounded execution, and report parity."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

import packaging_smoke
import report_artifacts
import seo_orchestrate
import verify_phase5

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "planning" / "phase6-manifest.json"


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase5 = verify_phase5.verify()
    checks["phase5"] = phase5["status"]
    if phase5["status"] != "PASS":
        errors.append(f"Phase-5 verifier failed: {phase5['errors']}")

    required = [
        MANIFEST,
        ROOT / "docs" / "PHASE-6-PRODUCTION.md",
        ROOT / "planning" / "performance-budgets.json",
        ROOT / "contracts" / "report-artifact-manifest.schema.json",
        ROOT / "scripts" / "install_manager.py",
        ROOT / "scripts" / "packaging_smoke.py",
        ROOT / "scripts" / "runtime_limits.py",
        ROOT / "scripts" / "report_artifacts.py",
        ROOT / "tests" / "test_phase6_installation.py",
        ROOT / "tests" / "test_phase6_reports.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-6 deliverables: {missing}")

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        budgets = json.loads(
            (ROOT / "planning" / "performance-budgets.json").read_text(encoding="utf-8")
        )
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-6 artifact: {exc}"], "checks": checks}
    if manifest.get("phase") != 6 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-6 manifest status is invalid")
    if manifest.get("source", {}).get("codex_commit") != lock["repositories"]["codex"]["commit"]:
        errors.append("Phase-6 Codex source does not match lock")
    if manifest.get("source", {}).get("claude_commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("Phase-6 Claude source does not match lock")
    checks["budgets"] = budgets
    if budgets.get("audit", {}).get("hard_max_pages") != 500:
        errors.append("audit hard page budget is missing or invalid")

    installer_text = (ROOT / "install.sh").read_text(encoding="utf-8")
    installer_ps = (ROOT / "install.ps1").read_text(encoding="utf-8")
    uninstaller_text = (ROOT / "uninstall.sh").read_text(encoding="utf-8")
    ci_text = (ROOT / ".github" / "workflows" / "runners-ci.yml").read_text(encoding="utf-8")
    checks["transactional_entrypoints"] = all(
        "install_manager.py" in text for text in (installer_text, installer_ps, uninstaller_text)
    )
    if not checks["transactional_entrypoints"]:
        errors.append("a root install/uninstall entrypoint bypasses install_manager.py")
    for os_name in ("ubuntu-latest", "windows-latest", "macos-latest"):
        if os_name not in ci_text:
            errors.append(f"CI matrix is missing {os_name}")
    if "packaging_smoke.py" not in ci_text:
        errors.append("CI does not execute packaging smoke")

    smoke = packaging_smoke.run()
    checks["packaging_smoke"] = smoke["status"]
    if smoke["status"] != "PASS":
        errors.append(f"packaging smoke failed: {smoke}")

    fixture = json.loads(
        (ROOT / "tests" / "fixtures" / "phase4" / "multi-specialist-audit.json").read_text(
            encoding="utf-8"
        )
    )
    report = seo_orchestrate.orchestrate(fixture)
    with tempfile.TemporaryDirectory(prefix="codex-seo-phase6-report-") as raw:
        first = Path(raw) / "first"
        second = Path(raw) / "second"
        one = report_artifacts.generate(report, first)
        two = report_artifacts.generate(report, second)
        deterministic = all(
            report_artifacts.sha256_file(first / name) == report_artifacts.sha256_file(second / name)
            for name in ("report.json", "report.html", "report.pdf")
        )
        checks["report_parity"] = one["verification"]
        checks["report_deterministic"] = deterministic
        if one["status"] != "PASS" or two["status"] != "PASS" or not deterministic:
            errors.append("JSON/HTML/PDF report parity or determinism failed")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = verify()
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else f"Phase 6: {result['status']}")
    if not args.json:
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
