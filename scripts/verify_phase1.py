#!/usr/bin/env python3
"""Verify Phase-1 secure acquisition, compatibility and portability gates.

Usage:
    python scripts/verify_phase1.py
    python scripts/verify_phase1.py --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import verify_phase0

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "planning" / "phase1-manifest.json"


def cli_help(path: Path) -> tuple[bool, str]:
    """Run a script's help command without invoking network operations."""
    completed = subprocess.run(
        [sys.executable, str(path), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0, (completed.stderr or completed.stdout).strip()[:300]


def verify() -> dict[str, Any]:
    """Return a structured Phase-1 verification result."""
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase0 = verify_phase0.verify()
    checks["phase0"] = phase0["status"]
    if phase0["status"] != "PASS":
        errors.append("Phase-0 verifier failed")

    required = [
        MANIFEST_PATH,
        ROOT / "docs" / "PHASE-1-SECURE-ACQUISITION.md",
        ROOT / "scripts" / "url_safety.py",
        ROOT / "scripts" / "render_page.py",
        ROOT / "scripts" / "sitemap_discovery.py",
        ROOT / "scripts" / "verify_runners.py",
        ROOT / "tests" / "test_phase1_contract.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-1 deliverables: {', '.join(missing)}")

    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-1 JSON: {exc}"], "checks": checks}

    if manifest.get("phase") != 1 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-1 manifest status is invalid")
    if manifest.get("source", {}).get("commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("Phase-1 source commit does not match upstream lock")

    fetch_text = (ROOT / "scripts" / "fetch_page.py").read_text(encoding="utf-8")
    fetch_markers = ["--json", "--render", "safe_requests_session", "_decode_response_content"]
    missing_fetch = [marker for marker in fetch_markers if marker not in fetch_text]
    checks["missing_fetch_contracts"] = missing_fetch
    if missing_fetch:
        errors.append(f"fetch_page compatibility/security markers missing: {missing_fetch}")

    safety_text = (ROOT / "scripts" / "url_safety.py").read_text(encoding="utf-8")
    safety_markers = [
        "validate_url_strict",
        "safe_requests_session",
        "make_safe_playwright_route_handler",
        "_reject_authority_confusion",
        "_pin_dns",
    ]
    missing_safety = [marker for marker in safety_markers if marker not in safety_text]
    checks["missing_safety_contracts"] = missing_safety
    if missing_safety:
        errors.append(f"URL safety contracts missing: {missing_safety}")

    workflow = (ROOT / ".github" / "workflows" / "runners-ci.yml").read_text(encoding="utf-8")
    operating_systems = ["ubuntu-latest", "windows-latest", "macos-latest"]
    missing_os = [name for name in operating_systems if name not in workflow]
    checks["missing_ci_operating_systems"] = missing_os
    if missing_os:
        errors.append(f"CI matrix missing operating systems: {missing_os}")
    if "python - <<" in workflow:
        errors.append("CI contains a Unix-only Python heredoc")
    if "python scripts/verify_runners.py --check compile" not in workflow:
        errors.append("CI does not run the portable compile verifier")
    if "python scripts/verify_runners.py --check help" not in workflow:
        errors.append("CI does not run the portable help verifier")

    cli_results: dict[str, bool] = {}
    for name in ["url_safety.py", "render_page.py", "sitemap_discovery.py", "fetch_page.py"]:
        ok, detail = cli_help(ROOT / "scripts" / name)
        cli_results[name] = ok
        if not ok:
            errors.append(f"{name} --help failed: {detail}")
    checks["cli_help"] = cli_results

    later_paths = [
        (ROOT / "contracts", 2),
        (ROOT / "knowledge", 3),
        (ROOT / "providers", 5),
    ]
    unowned_later_paths = []
    for path, owning_phase in later_paths:
        if not path.exists():
            continue
        later_manifest = ROOT / "planning" / f"phase{owning_phase}-manifest.json"
        try:
            later_data = json.loads(later_manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            unowned_later_paths.append(str(path.relative_to(ROOT)))
            continue
        if later_data.get("phase") != owning_phase:
            unowned_later_paths.append(str(path.relative_to(ROOT)))
    checks["unowned_later_phase_paths"] = unowned_later_paths
    if unowned_later_paths:
        errors.append(f"later-phase paths lack their owning manifest: {unowned_later_paths}")

    branded_files = [
        ROOT / "scripts" / "url_safety.py",
        ROOT / "scripts" / "render_page.py",
        ROOT / "scripts" / "sitemap_discovery.py",
        ROOT / "scripts" / "fetch_page.py",
    ]
    stale_runtime_paths = [
        str(path.relative_to(ROOT))
        for path in branded_files
        if ".claude" in path.read_text(encoding="utf-8")
    ]
    checks["claude_runtime_paths"] = stale_runtime_paths
    if stale_runtime_paths:
        errors.append(f"Claude runtime paths remain in Phase-1 files: {stale_runtime_paths}")

    test_text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((ROOT / "tests").glob("test_*.py"))
    )
    skip_markers = [marker for marker in ("pytest.mark.skip", "pytest.skip(") if marker in test_text]
    checks["test_skip_markers"] = skip_markers
    if skip_markers:
        errors.append(f"test skip markers remain: {skip_markers}")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 1: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
