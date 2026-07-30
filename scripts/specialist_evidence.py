#!/usr/bin/env python3
"""Wrap a Phase-3 specialist JSON result in the Phase-2 evidence contract.

The wrapper is network-free. Run the specialist first, save its JSON, then
bind the result to its locked source provenance and a normalized target.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from evidence_contracts import ContractError, normalize_evidence  # noqa: E402

REGISTRY_PATH = ROOT / "planning" / "phase3-capabilities.json"


def load_registry(path: Path = REGISTRY_PATH) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    capabilities = data.get("capabilities")
    if data.get("phase") != 3 or not isinstance(capabilities, list):
        raise ContractError("invalid Phase-3 capability registry")
    return data


def capability_by_id(capability_id: str, registry: dict[str, Any]) -> dict[str, Any]:
    for item in registry["capabilities"]:
        if item.get("id") == capability_id:
            return item
    raise ContractError(f"unknown Phase-3 capability: {capability_id}")


def _read_payload(path: str | None) -> Any:
    if path is None:
        raise ContractError("measured and partial evidence require --input")
    raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError(f"specialist output is not valid JSON: {exc}") from exc


def wrap(
    capability_id: str,
    target: str,
    *,
    state: str = "measured",
    reason: str | None = None,
    result: Any = None,
    registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    registry = registry or load_registry()
    capability = capability_by_id(capability_id, registry)
    if state in {"not_measured", "failed"}:
        payload = None
    else:
        if result is None:
            raise ContractError("measured and partial evidence require a JSON result")
        payload = {
            "capability_id": capability_id,
            "source_commit": registry["source_commit"],
            "source_file": capability["source_file"],
            "codex_path": capability["codex_path"],
            "result": result,
        }
    source: dict[str, str] = {
        "provider": "hybrid-codex-seo",
        "method": capability_id,
    }
    if reason:
        source["reason"] = reason
    return normalize_evidence({
        "evidence_type": capability["evidence_type"],
        "state": state,
        "source": source,
        "target": {"url": target} if "://" in target else {"domain": target},
        "payload": payload,
    })


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--capability", required=True, help="capability ID from the Phase-3 registry")
    parser.add_argument("--target", required=True, help="target URL or domain")
    parser.add_argument("--input", help="specialist JSON file, or - for stdin")
    parser.add_argument(
        "--state",
        choices=("measured", "partial", "failed", "not_measured"),
        default="measured",
    )
    parser.add_argument("--reason", help="required for failed or not_measured")
    parser.add_argument("--output", help="write the evidence JSON to this path")
    parser.add_argument("--json", action="store_true", help="emit JSON (default behavior)")
    args = parser.parse_args()

    try:
        if args.state in {"failed", "not_measured"} and not args.reason:
            raise ContractError(f"{args.state} evidence requires --reason")
        result = None if args.state in {"failed", "not_measured"} else _read_payload(args.input)
        evidence = wrap(
            args.capability,
            args.target,
            state=args.state,
            reason=args.reason,
            result=result,
        )
    except (OSError, json.JSONDecodeError, ContractError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
