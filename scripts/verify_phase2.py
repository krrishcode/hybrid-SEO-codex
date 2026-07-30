#!/usr/bin/env python3
"""Verify Phase-2 evidence, finding and offline replay contracts.

Usage:
    python scripts/verify_phase2.py
    python scripts/verify_phase2.py --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import evidence_contracts
import verify_phase1

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "planning" / "phase2-manifest.json"
FIXTURE = ROOT / "tests" / "fixtures" / "phase2" / "captured-homepage.json"


def _cli_help(path: Path) -> tuple[bool, str]:
    completed = subprocess.run(
        [sys.executable, str(path), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0, (completed.stderr or completed.stdout).strip()[:300]


def verify() -> dict[str, Any]:
    errors: list[str] = []
    checks: dict[str, Any] = {}

    phase1 = verify_phase1.verify()
    checks["phase1"] = phase1["status"]
    if phase1["status"] != "PASS":
        errors.append(f"Phase-1 verifier failed: {phase1['errors']}")

    required = [
        MANIFEST,
        ROOT / "docs" / "PHASE-2-EVIDENCE-CONTRACTS.md",
        ROOT / "contracts" / "README.md",
        ROOT / "contracts" / "evidence.schema.json",
        ROOT / "contracts" / "finding.schema.json",
        ROOT / "contracts" / "contradiction.schema.json",
        ROOT / "contracts" / "replay-bundle.schema.json",
        ROOT / "scripts" / "evidence_contracts.py",
        ROOT / "scripts" / "collect_evidence.py",
        ROOT / "scripts" / "replay_evidence.py",
        FIXTURE,
        ROOT / "tests" / "test_evidence_contracts.py",
        ROOT / "tests" / "test_phase2_contract.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    checks["missing_deliverables"] = missing
    if missing:
        errors.append(f"missing Phase-2 deliverables: {missing}")

    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "upstream.lock.json").read_text(encoding="utf-8"))
        fixture = evidence_contracts.load_fixture(FIXTURE)
    except (OSError, json.JSONDecodeError, evidence_contracts.ContractError) as exc:
        return {"status": "FAIL", "errors": [f"invalid Phase-2 artifact: {exc}"], "checks": checks}

    if manifest.get("phase") != 2 or manifest.get("status") != "implementation-complete":
        errors.append("Phase-2 manifest status is invalid")
    source = manifest.get("source", {})
    if source.get("codex_commit") != lock["repositories"]["codex"]["commit"]:
        errors.append("Phase-2 Codex source does not match lock")
    if source.get("claude_commit") != lock["repositories"]["claude"]["commit"]:
        errors.append("Phase-2 Claude source does not match lock")

    schema_errors = []
    schemas = {}
    for path in sorted((ROOT / "contracts").glob("*.schema.json")):
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            schema_errors.append(f"{path.name}: {exc}")
            continue
        schemas[schema["$id"]] = schema
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            schema_errors.append(f"{path.name}: wrong JSON Schema draft")
    checks["schema_errors"] = schema_errors
    if schema_errors:
        errors.extend(schema_errors)

    first = evidence_contracts.build_replay_bundle(fixture)
    second = evidence_contracts.build_replay_bundle(fixture)
    replay_identical = evidence_contracts.canonical_json(first) == evidence_contracts.canonical_json(second)
    checks["offline_replay_identical"] = replay_identical
    checks["finding_ids"] = [item["finding_id"] for item in first["findings"]]
    checks["contradiction_count"] = len(first["contradictions"])
    if not replay_identical:
        errors.append("offline replay is not deterministic")
    if not first["findings"] or not first["contradictions"]:
        errors.append("replay fixture does not exercise findings and contradictions")
    coverage = first["analyzer_input"]["provider_coverage"]
    if not any(item["state"] == "not_measured" for item in coverage):
        errors.append("fixture does not preserve a not_measured provider")

    try:
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource

        registry = Registry().with_resources(
            (schema_id, Resource.from_contents(schema)) for schema_id, schema in schemas.items()
        )
        bundle_schema = schemas["https://codex-seo.local/contracts/replay-bundle.schema.json"]
        Draft202012Validator.check_schema(bundle_schema)
        Draft202012Validator(bundle_schema, registry=registry).validate(first)
        checks["schema_instance_validation"] = "PASS"
    except Exception as exc:
        checks["schema_instance_validation"] = f"FAIL: {exc}"
        errors.append(f"replay bundle schema validation failed: {exc}")

    cli_results = {}
    for name in ("evidence_contracts.py", "collect_evidence.py", "replay_evidence.py"):
        ok, detail = _cli_help(ROOT / "scripts" / name)
        cli_results[name] = ok
        if not ok:
            errors.append(f"{name} --help failed: {detail}")
    checks["cli_help"] = cli_results

    core_text = (ROOT / "scripts" / "evidence_contracts.py").read_text(encoding="utf-8")
    network_imports = [name for name in ("requests", "urllib.request", "http.client") if name in core_text]
    checks["network_imports"] = network_imports
    if network_imports:
        errors.append(f"offline contract engine imports network clients: {network_imports}")

    phase4_manifest = ROOT / "planning" / "phase4-manifest.json"
    phase4_owned = False
    if phase4_manifest.is_file():
        try:
            phase4_owned = json.loads(phase4_manifest.read_text(encoding="utf-8")).get("status") == "implementation-complete"
        except (OSError, json.JSONDecodeError):
            pass
    unowned_later = [
        path for path in (ROOT / "knowledge", ROOT / "providers") if path.exists()
    ]
    refuter = ROOT / "skills" / "seo-refuter"
    if refuter.exists() and not phase4_owned:
        unowned_later.append(refuter)
    present_later = [str(path.relative_to(ROOT)) for path in unowned_later]
    checks["unowned_later_phase_paths"] = present_later
    if present_later:
        errors.append(f"unowned later-phase paths present: {present_later}")

    return {"status": "PASS" if not errors else "FAIL", "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 2: {result['status']}")
        for error in result["errors"]:
            print(f"ERROR: {error}")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
