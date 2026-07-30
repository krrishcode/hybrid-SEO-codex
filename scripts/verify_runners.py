#!/usr/bin/env python3
"""Compile runner scripts and verify that every CLI exposes working help.

Usage:
    python scripts/verify_runners.py
    python scripts/verify_runners.py --check compile --json
    python scripts/verify_runners.py --check help --json
"""

from __future__ import annotations

import argparse
import json
import py_compile
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def verify(check: str = "all") -> dict[str, Any]:
    """Return deterministic compile/help results for repository runners."""
    scripts = sorted((ROOT / "scripts").glob("*.py"))
    compile_targets = [*scripts, ROOT / "hooks" / "validate-schema.py"]
    compile_failures: list[dict[str, str]] = []
    help_failures: list[dict[str, Any]] = []

    if check in ("all", "compile"):
        for path in compile_targets:
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError as exc:
                compile_failures.append(
                    {"path": str(path.relative_to(ROOT)), "error": str(exc)}
                )

    if check in ("all", "help"):
        for path in scripts:
            try:
                completed = subprocess.run(
                    [sys.executable, str(path), "--help"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )
            except subprocess.TimeoutExpired:
                help_failures.append(
                    {"path": str(path.relative_to(ROOT)), "returncode": None, "error": "timeout"}
                )
                continue
            if completed.returncode != 0:
                help_failures.append(
                    {
                        "path": str(path.relative_to(ROOT)),
                        "returncode": completed.returncode,
                        "error": (completed.stderr or completed.stdout).strip()[:500],
                    }
                )

    errors = []
    if compile_failures:
        errors.append(f"{len(compile_failures)} compile check(s) failed")
    if help_failures:
        errors.append(f"{len(help_failures)} help check(s) failed")

    return {
        "status": "PASS" if not errors else "FAIL",
        "check": check,
        "script_count": len(scripts),
        "compile_target_count": len(compile_targets),
        "compile_failures": compile_failures,
        "help_failures": help_failures,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        choices=("all", "compile", "help"),
        default="all",
        help="check group to run (default: all)",
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()
    result = verify(args.check)

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Runner verification: {result['status']}")
        print(
            f"Scripts: {result['script_count']}; "
            f"compile targets: {result['compile_target_count']}"
        )
        for failure in result["compile_failures"] + result["help_failures"]:
            print(f"ERROR: {failure['path']}: {failure['error']}")

    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
