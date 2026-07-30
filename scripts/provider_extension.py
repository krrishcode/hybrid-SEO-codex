#!/usr/bin/env python3
"""Install or remove optional Phase-5 provider skills without handling secrets.

Credentials remain in the caller's environment or external secret manager. This
installer never prompts for, accepts, prints, or writes credential values.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENSIONS = {
    "ahrefs": ("seo-ahrefs", ["AHREFS_API_TOKEN"]),
    "bing-webmaster": ("seo-bing", ["BING_WEBMASTER_API_KEY", "BING_WEBMASTER_ACCESS_TOKEN", "INDEXNOW_KEY"]),
    "seranking": ("seo-seranking", ["SERANKING_API_KEY"]),
    "profound": ("seo-profound", ["PROFOUND_API_KEY"]),
    "unlighthouse": ("seo-unlighthouse", []),
}


def codex_root() -> Path:
    """Return the configured Codex root without exposing environment contents."""
    return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()


def apply(action: str, provider: str, *, dry_run: bool = False) -> dict[str, object]:
    """Install or uninstall one extension skill and return a secret-free result."""
    if provider not in EXTENSIONS:
        raise ValueError(f"unknown provider extension: {provider}")
    skill, credential_names = EXTENSIONS[provider]
    root = codex_root()
    skills_root = root / "skills"
    target = skills_root / skill
    source = ROOT / "extensions" / provider / "skills" / skill
    if action == "install":
        if not (skills_root / "seo" / "SKILL.md").is_file() and not dry_run:
            raise FileNotFoundError("Codex SEO base skill is not installed")
        if not (source / "SKILL.md").is_file():
            raise FileNotFoundError(f"extension skill source is missing: {source}")
        if not dry_run:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / "SKILL.md", target / "SKILL.md")
    elif action == "uninstall":
        if target.exists() and not dry_run:
            shutil.rmtree(target)
    else:
        raise ValueError(f"unsupported action: {action}")
    return {
        "status": "dry-run" if dry_run else "ok",
        "action": action,
        "provider": provider,
        "skill": skill,
        "target": str(target),
        "credential_names": credential_names,
        "credential_values_written": False,
        "next": "Set credentials in the process environment or a secret manager; then confirm runtime adapter readiness.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("provider", choices=tuple(EXTENSIONS))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = apply(args.action, args.provider, dry_run=args.dry_run)
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"{result['provider']}: {result['action']} {result['status']}")
        if result["credential_names"]:
            print("Configure credential environment names: " + ", ".join(result["credential_names"]))
        print("No credential values were read or written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
