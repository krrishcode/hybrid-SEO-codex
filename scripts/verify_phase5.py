#!/usr/bin/env python3
"""Verify Phase-5 provider readiness, fallback, provenance, and secret safety."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import provider_extension
import provider_registry
import verify_phase4

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "planning" / "phase5-manifest.json"
REGISTRY = ROOT / "planning" / "provider-capabilities.json"
FIXTURE = ROOT / "tests" / "fixtures" / "phase5" / "provider-states.json"
EXTENSIONS = {
    "ahrefs": "seo-ahrefs",
    "bing-webmaster": "seo-bing",
    "seranking": "seo-seranking",
    "profound": "seo-profound",
    "unlighthouse": "seo-unlighthouse",
}


def _help(path: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, str(path), "--help"], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    return result.returncode == 0, (result.stderr or result.stdout).strip()[:300]


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase4 = verify_phase4.verify()
    checks["phase4"] = phase4["status"]
    if phase4["status"] != "PASS":
        errors.append(f"Phase-4 verifier failed: {phase4['errors']}")

    required = [
        MANIFEST, REGISTRY, FIXTURE,
        ROOT / "docs" / "PHASE-5-PROVIDERS.md",
        ROOT / "contracts" / "provider-status.schema.json",
        ROOT / "scripts" / "provider_registry.py",
        ROOT / "scripts" / "provider_extension.py",
        ROOT / "scripts" / "unlighthouse_run.py",
        ROOT / "scripts" / "bing_webmaster.py",
        ROOT / "scripts" / "moz_api.py",
        ROOT / "scripts" / "commoncrawl_graph.py",
        ROOT / "tests" / "test_phase5_providers.py",
        ROOT / "tests" / "test_phase5_adapters.py",
        ROOT / "tests" / "test_phase5_contract.py",
    ]
    for extension, skill in EXTENSIONS.items():
        base = ROOT / "extensions" / extension
        required.extend([
            base / "install.sh", base / "install.ps1",
            base / "uninstall.sh", base / "uninstall.ps1",
            base / "skills" / skill / "SKILL.md",
        ])
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-5 deliverables: {missing}")

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
        registry = provider_registry.load_registry(REGISTRY)
        fixture_root = json.loads(FIXTURE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, provider_registry.ProviderContractError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-5 artifact: {exc}"], "checks": checks}

    if manifest.get("phase") != 5 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-5 manifest status is invalid")
    if manifest.get("source", {}).get("codex_commit") != lock["repositories"]["codex"]["commit"]:
        errors.append("Phase-5 Codex source does not match lock")
    if manifest.get("source", {}).get("claude_commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("Phase-5 Claude source does not match lock")
    if registry.get("source", {}).get("locked_claude_commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("provider registry Claude source does not match lock")

    scenario = fixture_root["scenarios"]["mixed"]
    env, adapters, failures, versions = provider_registry._fixture_scenario(FIXTURE, "mixed")
    status = provider_registry.inspect_registry(
        registry, env=env, adapters=adapters, failures=failures,
        executable_versions=versions,
    )
    states = {item["provider"]: item["state"] for item in status["states"]}
    checks["fixture_states"] = states
    checks["state_counts"] = status["summary"]
    for provider, expected in scenario["expect"].items():
        if states.get(provider) != expected:
            errors.append(f"{provider} state is {states.get(provider)}, expected {expected}")
    if not all(status["summary"].get(state, 0) > 0 for state in provider_registry.READINESS_STATES):
        errors.append("fixture does not cover all four readiness states")
    artifact = json.dumps(status, sort_keys=True)
    leaked = [value for value in env.values() if value in artifact]
    checks["credential_values_leaked"] = len(leaked)
    if leaked or status.get("secrets_emitted") is not False:
        errors.append("credential value leaked into provider status artifact")

    fallback_env, fallback_adapters, fallback_failures, fallback_versions = provider_registry._fixture_scenario(
        FIXTURE, "backlink_fallback"
    )
    fallback = provider_registry.resolve_capability(
        registry, "backlinks.metrics", env=fallback_env,
        adapters=fallback_adapters, failures=fallback_failures,
        executable_versions=fallback_versions,
    )
    checks["backlink_fallback"] = fallback["selected_provider"]
    if fallback["selected_provider"] != "commoncrawl" or fallback["missing_is_zero"] is not False:
        errors.append("deterministic Common Crawl fallback contract failed")

    installer_forbidden = (".claude", "settings.json", "read-host", "read -r", "read -s", "mcpservers")
    unsafe_installers: list[str] = []
    skill_issues: list[str] = []
    dry_runs: dict[str, bool] = {}
    for extension, skill in EXTENSIONS.items():
        base = ROOT / "extensions" / extension
        for name in ("install.sh", "install.ps1", "uninstall.sh", "uninstall.ps1"):
            text = (base / name).read_text(encoding="utf-8").lower()
            if any(token in text for token in installer_forbidden):
                unsafe_installers.append(f"{extension}/{name}")
        skill_path = base / "skills" / skill / "SKILL.md"
        text = skill_path.read_text(encoding="utf-8")
        if len(text.splitlines()) >= 500 or ".seo-cache/" not in text or "provider_registry.py" not in text:
            skill_issues.append(extension)
        try:
            result = provider_extension.apply("install", extension, dry_run=True)
            dry_runs[extension] = result["credential_values_written"] is False
        except Exception:
            dry_runs[extension] = False
    checks["unsafe_installers"] = unsafe_installers
    checks["skill_issues"] = skill_issues
    checks["installer_dry_runs"] = dry_runs
    if unsafe_installers:
        errors.append(f"credential-unsafe optional installers: {unsafe_installers}")
    if skill_issues:
        errors.append(f"invalid optional skill contracts: {skill_issues}")
    if not all(dry_runs.values()):
        errors.append(f"optional installer dry-run failed: {dry_runs}")

    unlighthouse = (ROOT / "scripts" / "unlighthouse_run.py").read_text(encoding="utf-8")
    commoncrawl = (ROOT / "scripts" / "commoncrawl_graph.py").read_text(encoding="utf-8")
    checks["unlighthouse_current_pin"] = "unlighthouse@0.18.0" in unlighthouse and "22.18" in unlighthouse
    checks["commoncrawl_graphinfo"] = "graphinfo.json" in commoncrawl
    if not checks["unlighthouse_current_pin"]:
        errors.append("Unlighthouse pin/runtime requirement is stale")
    if not checks["commoncrawl_graphinfo"]:
        errors.append("Common Crawl release discovery is not current")

    cli: dict[str, bool] = {}
    for name in ("provider_registry.py", "provider_extension.py", "unlighthouse_run.py"):
        ok, detail = _help(ROOT / "scripts" / name)
        cli[name] = ok
        if not ok:
            errors.append(f"{name} --help failed: {detail}")
    checks["cli_help"] = cli

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 5: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
