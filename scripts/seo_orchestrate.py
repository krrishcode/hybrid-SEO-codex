#!/usr/bin/env python3
"""Build one deterministic Phase-4 report from multi-specialist JSON outputs.

This module is network-free. It normalizes specialist evidence, rejects
unsupported severity, preserves contradictions, runs the independent refuter,
groups related findings by root cause, and computes a coverage-aware score.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import evidence_contracts
import seo_refuter

ROOT = Path(__file__).resolve().parents[1]
ROUTES_PATH = ROOT / "planning" / "phase4-routes.json"
SPECIALIST_SCHEMA = ROOT / "contracts" / "specialist-output.schema.json"
REPORT_SCHEMA = ROOT / "contracts" / "audit-report.schema.json"
SEVERITY_RANK = {name: index for index, name in enumerate(evidence_contracts.SEVERITIES)}


def load_routes(path: Path = ROUTES_PATH) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != "1.0" or not isinstance(data.get("routes"), list):
        raise evidence_contracts.ContractError("invalid Phase-4 route registry")
    return data


def _schema_registry() -> tuple[dict[str, Any], Any]:
    from referencing import Registry, Resource

    schemas: dict[str, Any] = {}
    for path in (ROOT / "contracts").glob("*.schema.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        schemas[schema["$id"]] = schema
    registry = Registry().with_resources(
        (schema_id, Resource.from_contents(schema)) for schema_id, schema in schemas.items()
    )
    return schemas, registry


def _validate_instance(value: Any, schema_path: Path) -> None:
    from jsonschema import Draft202012Validator, FormatChecker

    schemas, registry = _schema_registry()
    schema_id = json.loads(schema_path.read_text(encoding="utf-8"))["$id"]
    validator = Draft202012Validator(
        schemas[schema_id], registry=registry, format_checker=FormatChecker()
    )
    errors = sorted(validator.iter_errors(value), key=lambda item: list(item.path))
    if errors:
        first = errors[0]
        location = ".".join(str(item) for item in first.path) or "root"
        raise evidence_contracts.ContractError(f"schema validation failed at {location}: {first.message}")


def _route_applies(rule: str, context: dict[str, Any]) -> bool:
    if rule in {"always", "post_synthesis"}:
        return True
    if rule.startswith("business_type:"):
        return context.get("business_type") == rule.split(":", 1)[1]
    if rule.startswith("flag:"):
        flags = context.get("flags", {})
        return bool(flags.get(rule.split(":", 1)[1]))
    return False


def route_specialists(
    context: dict[str, Any],
    evidence: list[dict[str, Any]],
    specialist_states: dict[str, str],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    usable_types = {
        item["evidence_type"]
        for item in evidence
        if item["state"] in {"measured", "partial"}
    }
    decisions = []
    for route in config["routes"]:
        agent = route["agent"]
        applies = _route_applies(route["when"], context)
        required = set(route.get("evidence_types", []))
        matching = sorted(required & usable_types)
        if not applies:
            status = "skipped"
            reason = f"condition not met: {route['when']}"
        elif route["when"] == "post_synthesis":
            status = "selected"
            reason = "mandatory independent post-synthesis review"
        elif required and not matching:
            status = "deferred"
            reason = "required evidence is not measured"
        else:
            status = "selected"
            reason = "applicable route has usable evidence"
        output_state = (
            "internal" if route["when"] == "post_synthesis"
            else specialist_states.get(agent, "missing")
        )
        material = {
            "agent": agent,
            "status": status,
            "reason": reason,
            "condition": route["when"],
            "categories": route.get("categories", []),
            "required_evidence_types": sorted(required),
            "matching_evidence_types": matching,
            "specialist_output_state": output_state,
        }
        decisions.append({
            "route_id": evidence_contracts.sha256_identity("route", material),
            **material,
        })
    return sorted(decisions, key=lambda item: item["agent"])


def _candidate_id(material: Any) -> str:
    return evidence_contracts.sha256_identity("candidate", material)


def _evidence_ids_for(raws: list[dict[str, Any]], key_to_id: dict[str, str]) -> list[str]:
    return sorted({
        key_to_id[key]
        for raw in raws
        for key in raw.get("evidence_keys", [])
        if key in key_to_id
    })


def _detect_contradictions(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        assertion = finding["assertion"]
        signature = evidence_contracts.canonical_json({
            "target": finding["target"],
            "subject": assertion["subject"],
            "predicate": assertion["predicate"],
        })
        groups.setdefault(signature, []).append(finding)

    contradictions = []
    for signature in sorted(groups):
        group = groups[signature]
        values: dict[str, list[str]] = {}
        for finding in group:
            values.setdefault(
                evidence_contracts.canonical_json(finding["assertion"]["value"]), []
            ).append(finding["finding_id"])
        if len(values) < 2:
            continue
        finding_ids = sorted(item["finding_id"] for item in group)
        contradiction_id = evidence_contracts.sha256_identity(
            "contradiction", {"signature": json.loads(signature), "finding_ids": finding_ids}
        )
        contradiction = {
            "schema_version": evidence_contracts.SCHEMA_VERSION,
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
            finding["contradiction_ids"] = sorted(
                set(finding["contradiction_ids"] + [contradiction_id])
            )
    return contradictions


def _normalize_candidate_groups(
    raw_candidates: list[dict[str, Any]],
    metadata: list[dict[str, str]],
    key_to_id: dict[str, str],
    evidence_by_id: dict[str, dict[str, Any]],
    target: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, set[str]]]]:
    groups: dict[str, list[tuple[dict[str, Any], dict[str, str]]]] = {}
    rejected: list[dict[str, Any]] = []
    meta_by_dedupe: dict[str, dict[str, set[str]]] = {}

    for raw, meta in zip(raw_candidates, metadata):
        try:
            normalized = evidence_contracts._candidate_finding(raw, key_to_id, target)
        except evidence_contracts.ContractError as exc:
            material = {"candidate": raw, "specialist": meta["specialist"]}
            rejected.append({
                "candidate_id": _candidate_id(material),
                "specialists": [meta["specialist"]],
                "root_causes": [meta["root_cause"]],
                "severity": raw.get("severity", "info") if raw.get("severity") in SEVERITY_RANK else "info",
                "evidence_ids": _evidence_ids_for([raw], key_to_id),
                "reason": f"candidate-contract-failed: {exc}",
            })
            continue
        dedupe_key = normalized["dedupe_key"]
        groups.setdefault(dedupe_key, []).append((raw, meta))
        item = meta_by_dedupe.setdefault(
            dedupe_key, {"specialists": set(), "root_causes": set()}
        )
        item["specialists"].add(meta["specialist"])
        item["root_causes"].add(meta["root_cause"])

    findings = []
    for dedupe_key in sorted(groups):
        pairs = groups[dedupe_key]
        raws = [item[0] for item in pairs]
        try:
            group_findings, _ = evidence_contracts.normalize_findings(
                raws, key_to_id, evidence_by_id, target
            )
            findings.extend(group_findings)
        except evidence_contracts.ContractError as exc:
            material = {
                "dedupe_key": dedupe_key,
                "specialists": sorted(item[1]["specialist"] for item in pairs),
                "candidates": raws,
            }
            rejected.append({
                "candidate_id": _candidate_id(material),
                "specialists": sorted({item[1]["specialist"] for item in pairs}),
                "root_causes": sorted({item[1]["root_cause"] for item in pairs}),
                "severity": max(
                    (raw["severity"] for raw in raws), key=lambda value: SEVERITY_RANK[value]
                ),
                "evidence_ids": _evidence_ids_for(raws, key_to_id),
                "reason": f"severity-gate-failed: {exc}",
            })

    findings = sorted(findings, key=lambda item: item["finding_id"])
    return findings, sorted(rejected, key=lambda item: item["candidate_id"]), meta_by_dedupe


def _provider_coverage(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    providers: dict[str, set[str]] = {}
    for item in evidence:
        providers.setdefault(item["source"]["provider"], set()).add(item["state"])
    rank = {"measured": 3, "partial": 2, "failed": 1, "not_measured": 0}
    return [
        {
            "provider": provider,
            "state": max(states, key=lambda state: rank[state]),
            "observed_states": sorted(states),
        }
        for provider, states in sorted(providers.items())
    ]


def _health_score(
    score_candidates: list[dict[str, Any]],
    evidence_by_id: dict[str, dict[str, Any]],
    findings: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any]:
    weights = config["health_weights"]
    contested = {item["category"] for item in findings if item["status"] == "contradicted"}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in score_candidates:
        evidence = [evidence_by_id[item] for item in candidate["evidence_ids"]]
        usable = [item for item in evidence if item["state"] in {"measured", "partial"}]
        if not usable:
            continue
        state = "measured" if any(item["state"] == "measured" for item in usable) else "partial"
        grouped.setdefault(candidate["category"], []).append({
            **candidate,
            "state": state,
            "quality_factor": 1.0 if state == "measured" else 0.5,
        })

    details = []
    numerator = 0.0
    effective_weight = 0.0
    for category, weight in weights.items():
        entries = grouped.get(category, [])
        if category in contested:
            details.append({"category": category, "weight": weight, "state": "contested", "score": None, "effective_weight": 0})
            continue
        if not entries:
            details.append({"category": category, "weight": weight, "state": "not_measured", "score": None, "effective_weight": 0})
            continue
        quality_total = sum(item["quality_factor"] for item in entries)
        score = round(
            sum(item["score"] * item["quality_factor"] for item in entries) / quality_total,
            2,
        )
        state = "measured" if any(item["state"] == "measured" for item in entries) else "partial"
        factor = 1.0 if state == "measured" else 0.5
        category_effective = weight * factor
        numerator += score * category_effective
        effective_weight += category_effective
        details.append({"category": category, "weight": weight, "state": state, "score": score, "effective_weight": category_effective})

    coverage = round(effective_weight / sum(weights.values()), 4)
    observed = round(numerator / effective_weight, 2) if effective_weight else None
    minimum = float(config["minimum_reportable_coverage"])
    if observed is None or coverage < minimum:
        status = "insufficient_coverage"
        health_score = None
    else:
        status = "final" if coverage == 1 else "provisional"
        health_score = observed
    return {
        "health_score": health_score,
        "observed_score": observed,
        "measurement_coverage": coverage,
        "minimum_reportable_coverage": minimum,
        "status": status,
        "missing_is_zero": False,
        "categories": details,
    }


def _root_cause_groups(
    findings: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
    meta_by_dedupe: dict[str, dict[str, set[str]]],
) -> tuple[list[dict[str, Any]], list[str]]:
    decision_by_id = {
        item["subject_id"]: item for item in decisions if item["subject_type"] == "finding"
    }
    groups: dict[str, list[dict[str, Any]]] = {}
    group_meta: dict[str, dict[str, set[str]]] = {}
    for finding in findings:
        meta = meta_by_dedupe[finding["dedupe_key"]]
        root_causes = sorted(meta["root_causes"])
        root_cause = root_causes[0]
        signature = evidence_contracts.canonical_json({
            "target": finding["target"], "root_cause": root_cause
        })
        groups.setdefault(signature, []).append(finding)
        aggregate = group_meta.setdefault(signature, {"specialists": set(), "aliases": set()})
        aggregate["specialists"].update(meta["specialists"])
        aggregate["aliases"].update(root_causes[1:])

    result = []
    actionable_primary_ids = []
    for signature in sorted(groups):
        findings_in_group = groups[signature]
        actionable = []
        for finding in findings_in_group:
            decision = decision_by_id[finding["finding_id"]]
            if decision["decision"] in {"uphold", "downgrade"} and decision["final_severity"] is not None:
                actionable.append((finding, decision))
        primary_id = None
        suppressed: list[str] = []
        if actionable:
            actionable.sort(key=lambda pair: (
                -SEVERITY_RANK[pair[1]["final_severity"]],
                -pair[0]["confidence"]["score"],
                -len(pair[0]["evidence_ids"]),
                pair[0]["finding_id"],
            ))
            primary_id = actionable[0][0]["finding_id"]
            actionable_primary_ids.append(primary_id)
            suppressed = sorted(pair[0]["finding_id"] for pair in actionable[1:])
        parsed = json.loads(signature)
        material = {
            "target": parsed["target"],
            "root_cause": parsed["root_cause"],
            "finding_ids": sorted(item["finding_id"] for item in findings_in_group),
        }
        result.append({
            "root_cause_id": evidence_contracts.sha256_identity("rootcause", material),
            "root_cause": parsed["root_cause"],
            "aliases": sorted(group_meta[signature]["aliases"]),
            "target": parsed["target"],
            "specialists": sorted(group_meta[signature]["specialists"]),
            "finding_ids": material["finding_ids"],
            "primary_finding_id": primary_id,
            "suppressed_action_finding_ids": suppressed,
        })
    return result, sorted(actionable_primary_ids)


def orchestrate(fixture: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fixture, dict) or fixture.get("schema_version") != "1.0":
        raise evidence_contracts.ContractError("Phase-4 fixture requires schema_version 1.0")
    target = evidence_contracts.normalize_target(fixture.get("target", {}))
    context = fixture.get("context", {})
    specialists = fixture.get("specialists")
    if not isinstance(context, dict) or not isinstance(specialists, list) or not specialists:
        raise evidence_contracts.ContractError("fixture requires context and specialists")

    config = load_routes()
    key_to_id: dict[str, str] = {}
    evidence_by_id: dict[str, dict[str, Any]] = {}
    raw_candidates: list[dict[str, Any]] = []
    candidate_meta: list[dict[str, str]] = []
    score_candidates: list[dict[str, Any]] = []
    limitations: set[str] = set()
    specialist_states: dict[str, str] = {}

    for output in specialists:
        _validate_instance(output, SPECIALIST_SCHEMA)
        specialist = output["specialist"]
        if specialist in specialist_states:
            raise evidence_contracts.ContractError(f"duplicate specialist output: {specialist}")
        specialist_states[specialist] = output["state"]
        limitations.update(f"{specialist}: {item}" for item in output["limitations"])
        local_keys: set[str] = set()
        for raw_evidence in output["evidence"]:
            local_key = raw_evidence["key"]
            if local_key in local_keys:
                raise evidence_contracts.ContractError(f"{specialist}: duplicate evidence key {local_key}")
            local_keys.add(local_key)
            namespaced = f"{specialist}:{local_key}"
            raw = copy.deepcopy(raw_evidence)
            raw.pop("key", None)
            normalized = evidence_contracts.normalize_evidence(raw)
            key_to_id[namespaced] = normalized["evidence_id"]
            existing = evidence_by_id.get(normalized["evidence_id"])
            if existing is None or evidence_contracts.canonical_json(normalized) < evidence_contracts.canonical_json(existing):
                evidence_by_id[normalized["evidence_id"]] = normalized

        for candidate in output["finding_candidates"]:
            raw = copy.deepcopy(candidate)
            root_cause = raw.pop("root_cause")
            raw["evidence_keys"] = [f"{specialist}:{key}" for key in raw["evidence_keys"]]
            raw.setdefault("target", output["target"])
            raw_candidates.append(raw)
            candidate_meta.append({"specialist": specialist, "root_cause": root_cause})
        for score in output["category_scores"]:
            keys = [f"{specialist}:{key}" for key in score["evidence_keys"]]
            try:
                evidence_ids = sorted({key_to_id[key] for key in keys})
            except KeyError as exc:
                raise evidence_contracts.ContractError(
                    f"{specialist}: category score references unknown evidence key {exc.args[0]}"
                ) from exc
            score_candidates.append({
                "specialist": specialist,
                "category": score["category"],
                "score": score["score"],
                "evidence_ids": evidence_ids,
            })

    evidence = sorted(evidence_by_id.values(), key=lambda item: item["evidence_id"])
    findings, rejected, meta_by_dedupe = _normalize_candidate_groups(
        raw_candidates, candidate_meta, key_to_id, evidence_by_id, target
    )
    contradictions = _detect_contradictions(findings)
    decisions = seo_refuter.review(findings, evidence, rejected)
    root_causes, actionable_ids = _root_cause_groups(findings, decisions, meta_by_dedupe)
    routing = route_specialists(context, evidence, specialist_states, config)
    for route in routing:
        if route["status"] == "selected" and route["specialist_output_state"] == "missing":
            limitations.add(f"selected specialist output missing: {route['agent']}")
    health = _health_score(score_candidates, evidence_by_id, findings, config)
    if health["status"] != "final":
        limitations.add(
            f"health score is {health['status']} at {health['measurement_coverage']:.0%} weighted coverage"
        )
    if contradictions:
        limitations.add(f"{len(contradictions)} contradiction(s) remain unresolved")

    material = {
        "schema_version": evidence_contracts.SCHEMA_VERSION,
        "input_sha256": hashlib.sha256(
            evidence_contracts.canonical_json(fixture).encode("utf-8")
        ).hexdigest(),
        "target": target,
        "routing": routing,
        "evidence": evidence,
        "provider_coverage": _provider_coverage(evidence),
        "findings": findings,
        "contradictions": contradictions,
        "rejected_candidates": rejected,
        "refuter_decisions": decisions,
        "root_cause_groups": root_causes,
        "actionable_finding_ids": actionable_ids,
        "health": health,
        "limitations": sorted(limitations),
    }
    report = {
        **material,
        "report_id": evidence_contracts.sha256_identity("report", material),
    }
    _validate_instance(report, REPORT_SCHEMA)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("fixture", type=Path, help="multi-specialist fixture JSON")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--json", action="store_true", help="emit JSON (default behavior)")
    args = parser.parse_args()
    try:
        fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
        report = orchestrate(fixture)
    except (OSError, json.JSONDecodeError, evidence_contracts.ContractError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
