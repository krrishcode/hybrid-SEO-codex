#!/usr/bin/env python3
"""Compare locked upstream commits with local refs or live remote heads."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "upstream.lock.json"
POLICY_PATH = ROOT / "planning" / "upstream-lag-policy.json"
REMOTE_NAMES = {"codex": "codex-upstream", "claude": "claude-upstream"}


class UpstreamLagError(RuntimeError):
    """Raised when an upstream head cannot be inspected safely."""


def _git(*args: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True,
            timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpstreamLagError(str(exc)) from exc


def _local_head(remote: str, branch: str) -> str:
    result = _git("rev-parse", f"{remote}/{branch}")
    if result.returncode != 0:
        raise UpstreamLagError(f"local ref {remote}/{branch} is unavailable")
    return result.stdout.strip()


def _remote_head(url: str, branch: str) -> str:
    result = _git("ls-remote", "--heads", url, f"refs/heads/{branch}", timeout=30)
    if result.returncode != 0 or not result.stdout.strip():
        detail = (result.stderr or result.stdout).strip()[:300]
        raise UpstreamLagError(f"ls-remote failed: {detail or 'no branch result'}")
    return result.stdout.split()[0]


def _commit_count(locked: str, latest: str) -> int | None:
    exists = _git("cat-file", "-e", f"{latest}^{{commit}}")
    if exists.returncode != 0:
        return None
    result = _git("rev-list", "--count", f"{locked}..{latest}")
    return int(result.stdout.strip()) if result.returncode == 0 else None


def inspect(*, refresh: bool = False) -> dict[str, Any]:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    repositories: dict[str, Any] = {}
    errors: list[str] = []
    for name, locked in sorted(lock["repositories"].items()):
        branch = str(policy["branches"][name])
        try:
            latest = (
                _remote_head(str(locked["url"]), branch)
                if refresh
                else _local_head(REMOTE_NAMES[name], branch)
            )
            changed = latest != locked["commit"]
            repositories[name] = {
                "url": locked["url"],
                "branch": branch,
                "locked_commit": locked["commit"],
                "latest_commit": latest,
                "status": "review_required" if changed else "current",
                "unreviewed_commit_count": _commit_count(locked["commit"], latest) if changed else 0,
            }
        except (OSError, json.JSONDecodeError, UpstreamLagError) as exc:
            repositories[name] = {
                "url": locked["url"],
                "branch": branch,
                "locked_commit": locked["commit"],
                "latest_commit": None,
                "status": "unavailable",
                "unreviewed_commit_count": None,
            }
            errors.append(f"{name}: {exc}")
    statuses = {item["status"] for item in repositories.values()}
    overall = "current" if statuses == {"current"} else (
        "review_required" if "review_required" in statuses else "unavailable"
    )
    return {
        "schema_version": "1.0",
        "checked_on": date.today().isoformat(),
        "mode": "remote-read-only" if refresh else "offline-local-refs",
        "policy": policy["policy"],
        "status": overall,
        "repositories": repositories,
        "errors": errors,
        "automatic_merge": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refresh", action="store_true", help="read remote heads with git ls-remote")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--fail-on-lag", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect(refresh=args.refresh)
    except (OSError, json.JSONDecodeError, UpstreamLagError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    if args.json or not args.output:
        sys.stdout.write(rendered)
    return 1 if args.fail_on_lag and result["status"] != "current" else 0


if __name__ == "__main__":
    raise SystemExit(main())
