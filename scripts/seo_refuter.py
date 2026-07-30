#!/usr/bin/env python3
"""Independent deterministic refuter for normalized SEO findings.

The refuter is network-free and does not gather new evidence. It challenges
severity gates, defers unresolved contradictions, and downgrades findings that
are supported only by partial evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import evidence_contracts

POLICY_VERSION = "1.0"
SEVERITY_DOWN = {
    "critical": "high",
    "high": "medium",
    "medium": "low",
    "low": "info",
    "info": "info",
}


def _decision(
    *,
    subject_type: str,
    subject_id: str,
    decision: str,
    original_severity: str,
    final_severity: str | None,
    evidence_ids: list[str],
    reasons: list[str],
) -> dict[str, Any]:
    material = {
        "schema_version": evidence_contracts.SCHEMA_VERSION,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "decision": decision,
        "original_severity": original_severity,
        "final_severity": final_severity,
        "evidence_ids": sorted(set(evidence_ids)),
        "reasons": sorted(set(reasons)),
        "policy_version": POLICY_VERSION,
    }
    return {
        **material,
        "decision_id": evidence_contracts.sha256_identity("decision", material),
    }


def review_finding(
    finding: dict[str, Any],
    evidence_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Return one evidence-only decision for a normalized finding."""
    evidence_ids = list(finding.get("evidence_ids", []))
    try:
        evidence_contracts._validate_finding_gate(finding, evidence_by_id)
    except (evidence_contracts.ContractError, KeyError) as exc:
        return _decision(
            subject_type="finding",
            subject_id=finding["finding_id"],
            decision="reject",
            original_severity=finding["severity"],
            final_severity=None,
            evidence_ids=evidence_ids,
            reasons=[f"severity-gate-failed: {exc}"],
        )

    if finding.get("status") == "contradicted" or finding.get("contradiction_ids"):
        return _decision(
            subject_type="finding",
            subject_id=finding["finding_id"],
            decision="defer",
            original_severity=finding["severity"],
            final_severity=None,
            evidence_ids=evidence_ids,
            reasons=["unresolved contradiction requires additional evidence"],
        )

    if finding.get("status") == "not_measured":
        return _decision(
            subject_type="finding",
            subject_id=finding["finding_id"],
            decision="defer",
            original_severity=finding["severity"],
            final_severity=None,
            evidence_ids=evidence_ids,
            reasons=["provider was not measured; no actionable conclusion is allowed"],
        )

    evidence = [evidence_by_id[item] for item in evidence_ids]
    measured = [item for item in evidence if item["state"] == "measured"]
    if not measured and finding["severity"] in {"low", "medium"}:
        final = SEVERITY_DOWN[finding["severity"]]
        return _decision(
            subject_type="finding",
            subject_id=finding["finding_id"],
            decision="downgrade",
            original_severity=finding["severity"],
            final_severity=final,
            evidence_ids=evidence_ids,
            reasons=["only partial evidence is available"],
        )

    return _decision(
        subject_type="finding",
        subject_id=finding["finding_id"],
        decision="uphold",
        original_severity=finding["severity"],
        final_severity=finding["severity"],
        evidence_ids=evidence_ids,
        reasons=["finding satisfies Phase-2 evidence and confidence gates"],
    )


def review_rejected_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    return _decision(
        subject_type="candidate",
        subject_id=candidate["candidate_id"],
        decision="reject",
        original_severity=candidate["severity"],
        final_severity=None,
        evidence_ids=list(candidate.get("evidence_ids", [])),
        reasons=[candidate["reason"]],
    )


def review(
    findings: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    rejected_candidates: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Review normalized findings and previously rejected candidate groups."""
    evidence_by_id = {item["evidence_id"]: item for item in evidence}
    decisions = [review_finding(item, evidence_by_id) for item in findings]
    decisions.extend(
        review_rejected_candidate(item) for item in (rejected_candidates or [])
    )
    return sorted(decisions, key=lambda item: item["decision_id"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path, help="JSON with findings, evidence, and optional rejected_candidates")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--json", action="store_true", help="emit JSON (default behavior)")
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        decisions = review(
            payload["findings"], payload["evidence"], payload.get("rejected_candidates")
        )
    except (OSError, json.JSONDecodeError, KeyError, evidence_contracts.ContractError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps({"policy_version": POLICY_VERSION, "decisions": decisions}, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
