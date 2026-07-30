#!/usr/bin/env python3
"""Exercise clean install, integrity verification, smoke use, and uninstall."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import install_manager

ROOT = Path(__file__).resolve().parents[1]


def run() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="codex-seo-package-") as raw:
        codex_root = Path(raw) / "codex"
        sentinel = codex_root / "skills" / "user-owned" / "SKILL.md"
        sentinel.parent.mkdir(parents=True)
        sentinel.write_text("# User-owned sentinel\n", encoding="utf-8")

        installed = install_manager.install(ROOT, codex_root)
        integrity = install_manager.verify(codex_root)
        registry = codex_root / "skills" / "seo" / "scripts" / "provider_registry.py"
        smoke = subprocess.run(
            [sys.executable, str(registry), "--status", "--json"],
            cwd=codex_root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        uninstalled = install_manager.uninstall(codex_root)
        preserved = sentinel.read_text(encoding="utf-8") == "# User-owned sentinel\n"
        clean = not (codex_root / "skills" / "seo").exists()
        ok = (
            installed["status"] == "installed"
            and integrity["status"] == "PASS"
            and smoke.returncode == 0
            and preserved
            and clean
        )
        return {
            "status": "PASS" if ok else "FAIL",
            "install": installed,
            "integrity": integrity,
            "smoke_exit_code": smoke.returncode,
            "uninstall": uninstalled,
            "user_artifact_preserved": preserved,
            "managed_targets_removed": clean,
            "smoke_error": smoke.stderr[-1000:] if smoke.returncode else "",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else result["status"])
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
