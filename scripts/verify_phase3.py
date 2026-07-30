#!/usr/bin/env python3
"""Verify Phase-3 specialist capability provenance, safety, and executability."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import verify_phase2

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "planning" / "phase3-capabilities.json"
MANIFEST = ROOT / "planning" / "phase3-manifest.json"

EXPECTED_IDS = {
    "content-quality", "content-humanize", "content-verify", "content-brief",
    "schema-generate", "schema-ecommerce-validate", "preload-check",
    "lcp-subparts", "indexnow-submit", "parasite-risk", "agent-ux",
    "ucp-check", "iptc-ai-label", "gbp-deprecation-lint", "seo-updates",
}
SAFE_MARKERS = ("safe_requests_get", "validate_url_strict", "render_page")


def _help(path: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, str(path), "--help"], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    return result.returncode == 0, (result.stderr or result.stdout).strip()[:300]


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase2 = verify_phase2.verify()
    checks["phase2"] = phase2["status"]
    if phase2["status"] != "PASS":
        errors.append(f"Phase-2 verifier failed: {phase2['errors']}")

    required = [
        REGISTRY, MANIFEST, ROOT / "docs" / "PHASE-3-SPECIALIST-MERGE.md",
        ROOT / "scripts" / "specialist_evidence.py",
        ROOT / "tests" / "test_specialist_evidence.py",
        ROOT / "tests" / "test_phase3_contract.py",
        ROOT / "skills" / "seo-content-brief" / "SKILL.md",
        ROOT / "agents" / "seo-content-brief.toml",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-3 deliverables: {missing}")

    try:
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-3 artifact: {exc}"], "checks": checks}

    source_commit = registry.get("source_commit")
    if source_commit != lock["repositories"]["claude"]["commit"]:
        errors.append("capability registry does not match locked Claude commit")
    if manifest.get("phase") != 3 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-3 manifest status is invalid")

    capabilities = registry.get("capabilities", [])
    ids = {item.get("id") for item in capabilities if isinstance(item, dict)}
    checks["capability_count"] = len(capabilities)
    checks["missing_capability_ids"] = sorted(EXPECTED_IDS - ids)
    if ids != EXPECTED_IDS:
        errors.append(f"Phase-3 capability set mismatch: {sorted(ids ^ EXPECTED_IDS)}")

    help_results: dict[str, bool] = {}
    safety_results: dict[str, bool] = {}
    provenance_results: dict[str, bool] = {}
    for item in capabilities:
        capability_id = item.get("id", "<missing>")
        for field in ("source_file", "codex_path", "json_output", "evidence_type", "inclusion_reason"):
            if not item.get(field):
                errors.append(f"{capability_id}: missing {field}")
        if not item.get("target_skills") or not item.get("tests"):
            errors.append(f"{capability_id}: missing target skill or unit test mapping")
        for relative in [item.get("codex_path"), *(item.get("tests") or [])]:
            if relative and not (ROOT / relative).is_file():
                errors.append(f"{capability_id}: missing mapped path {relative}")

        source_file = item.get("source_file")
        if source_file:
            result = subprocess.run(
                ["git", "cat-file", "-e", f"{source_commit}:{source_file}"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            provenance_results[capability_id] = result.returncode == 0
            if result.returncode != 0:
                errors.append(f"{capability_id}: source path absent at locked commit")

        runner = item.get("runner")
        if runner:
            runner_path = ROOT / runner
            ok, detail = _help(runner_path)
            help_results[runner] = ok
            if not ok:
                errors.append(f"{runner} --help failed: {detail}")
            if item.get("networked"):
                text = runner_path.read_text(encoding="utf-8")
                safe = any(marker in text for marker in SAFE_MARKERS)
                safety_results[runner] = safe
                if not safe:
                    errors.append(f"{runner} bypasses Phase-1 URL safety")

    checks["cli_help"] = help_results
    checks["url_safety"] = safety_results
    checks["locked_source_paths"] = provenance_results

    brief = (ROOT / "skills" / "seo-content-brief" / "SKILL.md").read_text(encoding="utf-8")
    if "provider_coverage" not in brief or "not_measured" not in brief:
        errors.append("content-brief JSON/provider coverage contract is missing")

    phase4_manifest = ROOT / "planning" / "phase4-manifest.json"
    phase4_owned = False
    if phase4_manifest.is_file():
        try:
            phase4_owned = json.loads(phase4_manifest.read_text(encoding="utf-8")).get("status") == "implementation-complete"
        except (OSError, json.JSONDecodeError):
            pass
    phase5_manifest = ROOT / "planning" / "phase5-manifest.json"
    phase5_owned = False
    if phase5_manifest.is_file():
        try:
            phase5_owned = json.loads(phase5_manifest.read_text(encoding="utf-8")).get("status") == "implementation-complete"
        except (OSError, json.JSONDecodeError):
            pass
    forbidden = [ROOT / "providers"]
    if not phase5_owned:
        forbidden.append(ROOT / "scripts" / "unlighthouse_run.py")
    if not phase4_owned:
        forbidden.append(ROOT / "skills" / "seo-refuter")
    present = [str(path.relative_to(ROOT)) for path in forbidden if path.exists()]
    checks["unowned_phase4_5_paths"] = present
    if present:
        errors.append(f"unowned Phase-4/5 scope present: {present}")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 3: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
