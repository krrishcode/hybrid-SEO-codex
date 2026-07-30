#!/usr/bin/env python3
"""Wrap an already captured payload in the normalized Phase-2 evidence contract.

The collector never opens a network connection. Use Phase-1 fetch/render tools
to capture a payload, then pass the saved JSON or text file here.

Usage:
    python scripts/collect_evidence.py --input page.json --evidence-type http_response --provider codex-fetch --method raw-http --target https://example.com --json
    python scripts/collect_evidence.py --state not_measured --evidence-type provider_status --provider gsc --method api --target example.com --reason "credentials unavailable" --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from evidence_contracts import ContractError, normalize_evidence


def _read_payload(path: Path, payload_format: str) -> Any:
    text = path.read_text(encoding="utf-8")
    if payload_format == "text":
        return text
    if payload_format == "json":
        return json.loads(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, help="captured payload file")
    parser.add_argument("--payload-format", choices=("auto", "json", "text"), default="auto")
    parser.add_argument("--evidence-type", required=True)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--method", required=True)
    parser.add_argument("--target", required=True, help="target URL or domain")
    parser.add_argument(
        "--state",
        choices=("measured", "partial", "failed", "not_measured"),
        default="measured",
    )
    parser.add_argument("--reason", help="required for failed/not_measured states")
    parser.add_argument("--captured-at", help="optional capture timestamp metadata")
    parser.add_argument("--output", type=Path, help="write normalized evidence JSON")
    parser.add_argument("--json", action="store_true", help="emit normalized evidence as JSON")
    args = parser.parse_args()

    try:
        if args.state in {"measured", "partial"} and not args.input:
            raise ContractError(f"{args.state} evidence requires --input")
        payload = _read_payload(args.input, args.payload_format) if args.input else None
        target = {"url": args.target} if "://" in args.target else {"domain": args.target}
        raw = {
            "evidence_type": args.evidence_type,
            "state": args.state,
            "source": {
                "provider": args.provider,
                "method": args.method,
                "reason": args.reason,
            },
            "target": target,
            "payload": payload,
            "captured_at": args.captured_at,
        }
        result = normalize_evidence(raw)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        if args.json or not args.output:
            print(rendered, end="")
        return 0
    except (ContractError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
