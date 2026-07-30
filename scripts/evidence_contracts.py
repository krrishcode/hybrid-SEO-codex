#!/usr/bin/env python3
"""Normalize replayable SEO evidence and deterministic structured findings.

This module is intentionally network-free. Phase-1 acquisition captures data;
Phase 2 turns those captures into stable analyzer inputs and finding identities.

Usage:
    python scripts/evidence_contracts.py --fixture capture.json --json
    python scripts/evidence_contracts.py --fixture capture.json --output replay.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

SCHEMA_VERSION = "1.0"
EVIDENCE_TYPES = {
    "http_response",
    "rendered_dom",
    "robots",
    "sitemap",
    "structured_data",
    "performance",
    "search_console",
    "serp",
    "backlink",
    "visual",
    "manual",
    "provider_status",
}
PROVIDER_STATES = {"measured", "partial", "failed", "not_measured"}
SEVERITIES = ("info", "low", "medium", "high", "critical")
DIRECT_EVIDENCE_TYPES = EVIDENCE_TYPES - {"manual", "provider_status"}


class ContractError(ValueError):
    """Raised when evidence or a finding violates a Phase-2 contract."""


def _normalize_json(value: Any) -> Any:
    """Return a Unicode- and number-normalized JSON-compatible value."""
    if value is None or isinstance(value, bool) or isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractError("non-finite numbers are not valid contract data")
        if value == 0:
            return 0
        if value.is_integer():
            return int(value)
        return value
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, list):
        return [_normalize_json(item) for item in value]
    if isinstance(value, dict):
        normalized: dict[str, Any] = {}
        for raw_key, raw_value in value.items():
            if not isinstance(raw_key, str):
                raise ContractError("contract object keys must be strings")
            key = unicodedata.normalize("NFC", raw_key)
            if key in normalized:
                raise ContractError(f"duplicate key after Unicode normalization: {key}")
            normalized[key] = _normalize_json(raw_value)
        return normalized
    raise ContractError(f"unsupported contract value type: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Serialize JSON deterministically for hashing and replay comparison."""
    return json.dumps(
        _normalize_json(value),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_identity(prefix: str, value: Any) -> str:
    """Return a namespaced SHA-256 identity over canonical JSON."""
    digest = hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    return f"{prefix}_{digest}"


def _normalize_url(url: str) -> str:
    """Normalize a target URL without DNS or network access."""
    value = unicodedata.normalize("NFC", str(url).strip())
    if "://" not in value:
        value = "https://" + value
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ContractError(f"invalid target URL: {url!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ContractError("target URL userinfo is not allowed")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ContractError(f"invalid target URL port: {url!r}") from exc
    host = parsed.hostname.lower().rstrip(".")
    if ":" in host:
        host = f"[{host}]"
    default_port = (parsed.scheme.lower() == "http" and port == 80) or (
        parsed.scheme.lower() == "https" and port == 443
    )
    authority = host if port is None or default_port else f"{host}:{port}"
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), authority, path, parsed.query, ""))


def normalize_target(raw: Any) -> dict[str, str]:
    """Normalize a target object containing a URL and/or domain."""
    if not isinstance(raw, dict):
        raise ContractError("target must be an object")
    target: dict[str, str] = {}
    if raw.get("url"):
        target["url"] = _normalize_url(str(raw["url"]))
    if raw.get("domain"):
        target["domain"] = str(raw["domain"]).strip().lower().rstrip(".")
    elif "url" in target:
        target["domain"] = urlsplit(target["url"]).hostname or ""
    if not target.get("url") and not target.get("domain"):
        raise ContractError("target requires url or domain")
    return target


def normalize_evidence(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize one captured evidence record."""
    if not isinstance(raw, dict):
        raise ContractError("evidence must be an object")
    evidence_type = str(raw.get("evidence_type", "")).strip().lower()
    if evidence_type not in EVIDENCE_TYPES:
        raise ContractError(f"unsupported evidence_type: {evidence_type!r}")
    state = str(raw.get("state", "measured")).strip().lower()
    if state not in PROVIDER_STATES:
        raise ContractError(f"unsupported provider state: {state!r}")
    source_raw = raw.get("source")
    if not isinstance(source_raw, dict):
        raise ContractError("evidence source must be an object")
    provider = str(source_raw.get("provider", "")).strip().lower()
    method = str(source_raw.get("method", "")).strip().lower()
    if not provider or not method:
        raise ContractError("evidence source requires provider and method")
    reason = source_raw.get("reason")
    if state in {"not_measured", "failed"} and not reason:
        raise ContractError(f"{state} evidence requires source.reason")
    if evidence_type == "provider_status" and state == "measured":
        raise ContractError("provider_status evidence cannot use measured state")

    payload = raw.get("payload")
    if state in {"measured", "partial"} and "payload" not in raw:
        raise ContractError(f"{state} evidence requires payload")
    if state == "not_measured" and payload is not None:
        raise ContractError("not_measured evidence payload must be null")
    normalized_payload = _normalize_json(payload)
    payload_sha256 = (
        hashlib.sha256(canonical_json(normalized_payload).encode("utf-8")).hexdigest()
        if state in {"measured", "partial"}
        else None
    )
    source = {"provider": provider, "method": method}
    if reason:
        source["reason"] = unicodedata.normalize("NFC", str(reason).strip())
    target = normalize_target(raw.get("target", {}))
    identity_material = {
        "schema_version": SCHEMA_VERSION,
        "evidence_type": evidence_type,
        "state": state,
        "source": source,
        "target": target,
        "payload_sha256": payload_sha256,
    }
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "evidence_id": sha256_identity("ev", identity_material),
        "evidence_type": evidence_type,
        "state": state,
        "source": source,
        "target": target,
        "payload_sha256": payload_sha256,
        "payload": normalized_payload,
    }
    if raw.get("captured_at"):
        result["captured_at"] = str(raw["captured_at"])
    return result


def _confidence(score: Any) -> dict[str, Any]:
    try:
        value = round(float(score), 4)
    except (TypeError, ValueError) as exc:
        raise ContractError("finding confidence must be numeric") from exc
    if not 0 <= value <= 1:
        raise ContractError("finding confidence must be between 0 and 1")
    level = "high" if value >= 0.85 else "moderate" if value >= 0.60 else "low"
    return {"score": value, "level": level}


def _validate_finding_gate(finding: dict[str, Any], evidence_by_id: dict[str, dict[str, Any]]) -> None:
    """Fail closed when severity is unsupported by measured evidence."""
    severity = finding["severity"]
    confidence = finding["confidence"]["score"]
    evidence = [evidence_by_id[item] for item in finding["evidence_ids"]]
    measured = [item for item in evidence if item["state"] == "measured"]
    usable = [item for item in evidence if item["state"] in {"measured", "partial"}]
    direct = [item for item in measured if item["evidence_type"] in DIRECT_EVIDENCE_TYPES]
    sources = {(item["source"]["provider"], item["source"]["method"]) for item in measured}

    minimum_confidence = {"info": 0.0, "low": 0.25, "medium": 0.50, "high": 0.75, "critical": 0.90}
    if confidence < minimum_confidence[severity]:
        raise ContractError(
            f"{severity} finding requires confidence >= {minimum_confidence[severity]:.2f}"
        )
    if severity == "critical" and (len(direct) < 2 or len(sources) < 2):
        raise ContractError("critical finding requires two independent measured direct evidence sources")
    if severity == "high" and not direct:
        raise ContractError("high finding requires measured direct evidence")
    if severity in {"medium", "low"} and not usable:
        raise ContractError(f"{severity} finding requires measured or partial evidence")
    if severity != "info" and all(item["evidence_type"] == "provider_status" for item in evidence):
        raise ContractError("provider status alone cannot support an actionable finding")


def _candidate_finding(
    raw: dict[str, Any],
    evidence_key_to_id: dict[str, str],
    default_target: dict[str, str],
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ContractError("finding candidate must be an object")
    severity = str(raw.get("severity", "")).strip().lower()
    if severity not in SEVERITIES:
        raise ContractError(f"unsupported severity: {severity!r}")
    rule_id = str(raw.get("rule_id", "")).strip().lower()
    category = str(raw.get("category", "")).strip().lower()
    title = str(raw.get("title", "")).strip()
    description = str(raw.get("description", "")).strip()
    if not rule_id or not category or not title or not description:
        raise ContractError("finding requires rule_id, category, title and description")
    assertion_raw = raw.get("assertion")
    if not isinstance(assertion_raw, dict):
        raise ContractError("finding assertion must be an object")
    subject = str(assertion_raw.get("subject", "")).strip()
    predicate = str(assertion_raw.get("predicate", "")).strip().lower()
    if not subject or not predicate or "value" not in assertion_raw:
        raise ContractError("finding assertion requires subject, predicate and value")
    assertion = {
        "subject": unicodedata.normalize("NFC", subject),
        "predicate": predicate,
        "value": _normalize_json(assertion_raw["value"]),
    }
    evidence_keys = raw.get("evidence_keys", [])
    if not isinstance(evidence_keys, list) or not evidence_keys:
        raise ContractError("finding requires at least one evidence_key")
    try:
        evidence_ids = sorted({evidence_key_to_id[str(key)] for key in evidence_keys})
    except KeyError as exc:
        raise ContractError(f"finding references unknown evidence key: {exc.args[0]}") from exc
    target = normalize_target(raw.get("target", default_target))
    dedupe_material = {
        "rule_id": rule_id,
        "category": category,
        "target": target,
        "assertion": assertion,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "dedupe_key": sha256_identity("dedupe", dedupe_material),
        "rule_id": rule_id,
        "category": category,
        "target": target,
        "title": title,
        "description": description,
        "severity": severity,
        "confidence": _confidence(raw.get("confidence")),
        "status": "confirmed",
        "evidence_ids": evidence_ids,
        "assertion": assertion,
        "contradiction_ids": [],
    }


def normalize_findings(
    candidates: list[dict[str, Any]],
    evidence_key_to_id: dict[str, str],
    evidence_by_id: dict[str, dict[str, Any]],
    default_target: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deduplicate candidates, enforce gates and expose contradictions."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for raw in candidates:
        candidate = _candidate_finding(raw, evidence_key_to_id, default_target)
        grouped.setdefault(candidate["dedupe_key"], []).append(candidate)

    findings: list[dict[str, Any]] = []
    severity_rank = {name: index for index, name in enumerate(SEVERITIES)}
    for dedupe_key in sorted(grouped):
        group = grouped[dedupe_key]
        base = min(group, key=lambda item: canonical_json([item["title"], item["description"]])).copy()
        base["severity"] = max(group, key=lambda item: severity_rank[item["severity"]])["severity"]
        base["confidence"] = max(group, key=lambda item: item["confidence"]["score"])["confidence"]
        base["evidence_ids"] = sorted({item for candidate in group for item in candidate["evidence_ids"]})
        states = {evidence_by_id[item]["state"] for item in base["evidence_ids"]}
        if states <= {"not_measured", "failed"}:
            if base["severity"] != "info":
                raise ContractError("unmeasured evidence can only produce an info finding")
            base["status"] = "not_measured"
        _validate_finding_gate(base, evidence_by_id)
        id_material = {
            "dedupe_key": dedupe_key,
            "severity": base["severity"],
            "confidence": base["confidence"],
            "status": base["status"],
            "evidence_ids": base["evidence_ids"],
        }
        base["finding_id"] = sha256_identity("finding", id_material)
        findings.append(base)

    contradiction_groups: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        assertion = finding["assertion"]
        signature = canonical_json(
            {
                "target": finding["target"],
                "subject": assertion["subject"],
                "predicate": assertion["predicate"],
            }
        )
        contradiction_groups.setdefault(signature, []).append(finding)

    contradictions: list[dict[str, Any]] = []
    for signature in sorted(contradiction_groups):
        group = contradiction_groups[signature]
        values: dict[str, list[str]] = {}
        for finding in group:
            values.setdefault(canonical_json(finding["assertion"]["value"]), []).append(
                finding["finding_id"]
            )
        if len(values) < 2:
            continue
        finding_ids = sorted(item["finding_id"] for item in group)
        contradiction_id = sha256_identity(
            "contradiction", {"signature": json.loads(signature), "finding_ids": finding_ids}
        )
        contradiction = {
            "schema_version": SCHEMA_VERSION,
            "contradiction_id": contradiction_id,
            "subject": group[0]["assertion"]["subject"],
            "predicate": group[0]["assertion"]["predicate"],
            "finding_ids": finding_ids,
            "values": [
                {"value": json.loads(value), "finding_ids": sorted(ids)}
                for value, ids in sorted(values.items())
            ],
            "status": "unresolved",
        }
        contradictions.append(contradiction)
        for finding in group:
            finding["status"] = "contradicted"
            finding["contradiction_ids"].append(contradiction_id)

    return sorted(findings, key=lambda item: item["finding_id"]), contradictions


def build_replay_bundle(fixture: dict[str, Any]) -> dict[str, Any]:
    """Build the same normalized bundle for every replay of a fixture."""
    if not isinstance(fixture, dict):
        raise ContractError("fixture root must be an object")
    target = normalize_target(fixture.get("target", {}))
    raw_evidence = fixture.get("evidence")
    candidates = fixture.get("finding_candidates")
    if not isinstance(raw_evidence, list) or not isinstance(candidates, list):
        raise ContractError("fixture requires evidence and finding_candidates arrays")

    evidence_key_to_id: dict[str, str] = {}
    evidence_by_id: dict[str, dict[str, Any]] = {}
    for raw in raw_evidence:
        if not isinstance(raw, dict) or not str(raw.get("key", "")).strip():
            raise ContractError("every fixture evidence item requires a key")
        key = str(raw["key"])
        if key in evidence_key_to_id:
            raise ContractError(f"duplicate fixture evidence key: {key}")
        normalized = normalize_evidence(raw)
        evidence_key_to_id[key] = normalized["evidence_id"]
        existing = evidence_by_id.get(normalized["evidence_id"])
        if existing is None or canonical_json(normalized) < canonical_json(existing):
            evidence_by_id[normalized["evidence_id"]] = normalized

    evidence = sorted(evidence_by_id.values(), key=lambda item: item["evidence_id"])
    findings, contradictions = normalize_findings(
        candidates, evidence_key_to_id, evidence_by_id, target
    )
    providers: dict[str, set[str]] = {}
    for item in evidence:
        providers.setdefault(item["source"]["provider"], set()).add(item["state"])
    state_rank = {"measured": 3, "partial": 2, "failed": 1, "not_measured": 0}
    coverage = [
        {
            "provider": provider,
            "state": max(states, key=lambda state: state_rank[state]),
            "observed_states": sorted(states),
        }
        for provider, states in sorted(providers.items())
    ]
    analyzer_input = {
        "schema_version": SCHEMA_VERSION,
        "target": target,
        "evidence": evidence,
        "provider_coverage": coverage,
    }
    result_material = {
        "analyzer_input": analyzer_input,
        "findings": findings,
        "contradictions": contradictions,
    }
    output_sha256 = hashlib.sha256(canonical_json(result_material).encode("utf-8")).hexdigest()
    return {
        "schema_version": SCHEMA_VERSION,
        "bundle_id": f"bundle_{output_sha256}",
        "fixture_sha256": hashlib.sha256(canonical_json(fixture).encode("utf-8")).hexdigest(),
        "analyzer_input_sha256": hashlib.sha256(
            canonical_json(analyzer_input).encode("utf-8")
        ).hexdigest(),
        "output_sha256": output_sha256,
        **result_material,
    }


def load_fixture(path: Path) -> dict[str, Any]:
    """Load a UTF-8 JSON fixture without accessing the network."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(f"unable to load fixture {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ContractError("fixture root must be an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fixture", type=Path, required=True, help="captured JSON fixture")
    parser.add_argument("--output", type=Path, help="write normalized replay bundle")
    parser.add_argument("--json", action="store_true", help="emit normalized bundle as JSON")
    args = parser.parse_args()
    try:
        result = build_replay_bundle(load_fixture(args.fixture))
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if args.json or not args.output:
            print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except ContractError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
