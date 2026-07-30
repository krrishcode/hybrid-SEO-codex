#!/usr/bin/env python3
"""Verify the Phase-0 lock, inventory, scope and roadmap contracts.

Usage:
    python scripts/verify_phase0.py
    python scripts/verify_phase0.py --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "upstream.lock.json"
MANIFEST_PATH = ROOT / "planning" / "phase0-manifest.json"


def git_output(*args: str) -> str:
    """Return stripped Git output for the repository."""
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def git_tree_names(treeish: str) -> list[str]:
    """Return names stored directly under a Git tree."""
    output = git_output("ls-tree", "--name-only", treeish)
    return [line for line in output.splitlines() if line]


def baseline_counts(commit: str) -> dict[str, int]:
    """Return immutable counts from the locked Codex Git tree."""
    skills = git_tree_names(f"{commit}:skills")
    agents = git_tree_names(f"{commit}:agents")
    extensions = git_tree_names(f"{commit}:extensions")
    scripts = git_tree_names(f"{commit}:scripts")
    tests = git_tree_names(f"{commit}:tests")
    return {
        "skills": len(skills),
        "agents": len([name for name in agents if name.startswith("seo-") and name.endswith(".toml")]),
        "extensions": len(extensions),
        "python_scripts": len([name for name in scripts if name.endswith(".py")]),
        "test_files": len([name for name in tests if name.startswith("test_") and name.endswith(".py")]),
    }


def verify() -> dict[str, Any]:
    """Validate Phase-0 artifacts and return a structured result."""
    errors: list[str] = []
    required = [
        LOCK_PATH,
        MANIFEST_PATH,
        ROOT / "docs" / "PHASE-0-BASELINE.md",
        ROOT / "docs" / "HYBRID-ROADMAP.md",
        ROOT / "tests" / "test_phase0_contract.py",
    ]
    for path in required:
        if not path.is_file():
            errors.append(f"missing deliverable: {path.relative_to(ROOT)}")

    try:
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "FAIL", "errors": [f"invalid phase0 JSON: {exc}"], "checks": {}}

    checks: dict[str, Any] = {}
    codex_lock = lock["repositories"]["codex"]
    claude_lock = lock["repositories"]["claude"]
    try:
        checks["head"] = git_output("rev-parse", "HEAD")
        checks["claude_head"] = git_output("rev-parse", "claude-upstream/main")
    except (OSError, subprocess.CalledProcessError) as exc:
        errors.append(f"git verification failed: {exc}")
    else:
        if checks["head"] != codex_lock["commit"]:
            errors.append("HEAD does not match locked Codex baseline commit")
        if checks["claude_head"] != claude_lock["commit"]:
            errors.append("claude-upstream/main does not match locked Claude commit")

    checks["baseline_counts"] = baseline_counts(codex_lock["commit"])
    expected_counts = manifest["baseline_inventory"]["codex"]
    if checks["baseline_counts"] != expected_counts:
        errors.append(
            f"baseline inventory changed: expected {expected_counts}, got {checks['baseline_counts']}"
        )

    phase_features = [
        (ROOT / "contracts", 2),
        (ROOT / "knowledge", 3),
        (ROOT / "providers", 5),
        (ROOT / "skills" / "seo-refuter", 4),
        (ROOT / "scripts" / "collect_evidence.py", 2),
        (ROOT / "scripts" / "provider_registry.py", 5),
    ]
    present_early = []
    for path, owning_phase in phase_features:
        if not path.exists():
            continue
        later_manifest = ROOT / "planning" / f"phase{owning_phase}-manifest.json"
        try:
            later_data = json.loads(later_manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            present_early.append(str(path.relative_to(ROOT)))
            continue
        if later_data.get("phase") != owning_phase:
            present_early.append(str(path.relative_to(ROOT)))
    checks["unowned_later_phase_paths"] = present_early
    if present_early:
        errors.append(f"later-phase paths lack their owning manifest: {', '.join(present_early)}")

    roadmap = (ROOT / "docs" / "HYBRID-ROADMAP.md").read_text(encoding="utf-8")
    missing_phases = [phase for phase in range(8) if f"Phase {phase}" not in roadmap]
    checks["missing_roadmap_phases"] = missing_phases
    if missing_phases:
        errors.append(f"roadmap missing phases: {missing_phases}")

    if manifest.get("status") != "complete" or manifest.get("phase") != 0:
        errors.append("phase0 manifest must declare phase 0 complete")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 0: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
