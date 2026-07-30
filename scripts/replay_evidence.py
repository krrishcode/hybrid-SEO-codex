#!/usr/bin/env python3
"""Replay a Phase-2 capture fixture into deterministic offline artifacts.

Usage:
    python scripts/replay_evidence.py fixture.json --json
    python scripts/replay_evidence.py fixture.json --output replay-bundle.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evidence_contracts import ContractError, build_replay_bundle, load_fixture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("fixture", type=Path, help="captured fixture JSON")
    parser.add_argument("--output", type=Path, help="write normalized replay bundle")
    parser.add_argument("--json", action="store_true", help="emit replay bundle as JSON")
    args = parser.parse_args()
    try:
        result = build_replay_bundle(load_fixture(args.fixture))
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        if args.json or not args.output:
            print(rendered, end="")
        return 0
    except ContractError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
