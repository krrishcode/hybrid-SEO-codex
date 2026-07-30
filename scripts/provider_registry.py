#!/usr/bin/env python3
"""Probe provider readiness and resolve deterministic SEO capability fallbacks.

The probe is network-free. It inspects adapter presence and credential *names*,
never emits credential values, and accepts explicit runtime adapter/failure
signals for MCP and external providers.

Usage:
    python scripts/provider_registry.py --status --json
    python scripts/provider_registry.py --capability backlinks.metrics --json
    python scripts/provider_registry.py --capability ai.visibility --adapter profound --json
    python scripts/provider_registry.py --fixture tests/fixtures/phase5/provider-states.json --scenario mixed --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "planning" / "provider-capabilities.json"
READINESS_STATES = {"ready", "unavailable", "partial", "failed"}
EVIDENCE_STATE_MAP = {
    "ready": "measured",
    "partial": "partial",
    "unavailable": "not_measured",
    "failed": "failed",
}
TRUTHY = {"1", "true", "yes", "on", "available", "ready"}


class ProviderContractError(ValueError):
    """Raised when registry or fixture data violates the provider contract."""


def _version_tuple(value: str) -> tuple[int, ...]:
    match = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", value or "")
    if not match:
        return ()
    return tuple(int(part or 0) for part in match.groups())


def _node_version() -> str | None:
    node = shutil.which("node")
    if not node:
        return None
    try:
        result = subprocess.run(
            [node, "--version"], capture_output=True, text=True,
            timeout=3, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _credential_values(registry: Mapping[str, Any], env: Mapping[str, str]) -> list[str]:
    names: set[str] = set()
    for provider in registry.get("providers", []):
        for group in provider.get("credentials_any", []):
            names.update(str(name) for name in group)
        for groups in provider.get("capability_credentials", {}).values():
            for group in groups:
                names.update(str(name) for name in group)
    values = {str(env[name]) for name in names if env.get(name)}
    return sorted((value for value in values if len(value) >= 4), key=len, reverse=True)


def redact(value: Any, secrets: list[str]) -> Any:
    """Recursively redact known credential values from a JSON-compatible value."""
    if isinstance(value, str):
        redacted = value
        for secret in secrets:
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
    if isinstance(value, list):
        return [redact(item, secrets) for item in value]
    if isinstance(value, dict):
        return {str(key): redact(item, secrets) for key, item in value.items()}
    return value


def load_registry(path: Path = DEFAULT_REGISTRY) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProviderContractError(f"unable to load provider registry: {exc}") from exc
    providers = data.get("providers")
    routes = data.get("fallback_order")
    if not isinstance(providers, list) or not isinstance(routes, dict):
        raise ProviderContractError("registry requires providers and fallback_order")
    ids = [str(item.get("id", "")) for item in providers]
    if any(not item for item in ids) or len(ids) != len(set(ids)):
        raise ProviderContractError("provider ids must be non-empty and unique")
    known = set(ids)
    for capability, order in routes.items():
        if not isinstance(order, list) or not order:
            raise ProviderContractError(f"fallback order is empty: {capability}")
        unknown = [provider for provider in order if provider not in known]
        if unknown:
            raise ProviderContractError(f"unknown providers for {capability}: {unknown}")
    return data


def _credentials(
    provider: Mapping[str, Any], env: Mapping[str, str], capability: str | None = None,
) -> tuple[bool, bool, list[str]]:
    overrides = provider.get("capability_credentials", {})
    groups = overrides.get(capability, provider.get("credentials_any", [])) if capability else provider.get("credentials_any", [])
    if not groups:
        return True, True, []
    complete = any(all(bool(env.get(str(name))) for name in group) for group in groups)
    names = sorted({str(name) for group in groups for name in group})
    present = any(bool(env.get(name)) for name in names)
    missing = [] if complete else [name for name in names if not env.get(name)]
    return complete, present, missing


def _adapter_available(
    provider: Mapping[str, Any],
    env: Mapping[str, str],
    adapters: set[str],
    executable_versions: Mapping[str, str],
) -> tuple[bool, str]:
    provider_id = str(provider["id"])
    adapter = provider.get("adapter", {})
    kind = str(adapter.get("kind", ""))
    marker = str(adapter.get("session_marker", ""))
    if kind in {"mcp", "extension"}:
        available = provider_id in adapters or str(env.get(marker, "")).lower() in TRUTHY
        return available, "runtime adapter confirmed" if available else "runtime adapter not confirmed"

    path = adapter.get("path")
    if path and not (ROOT / str(path)).is_file():
        return False, f"adapter file missing: {path}"
    executable = adapter.get("executable")
    if executable and not shutil.which(str(executable)) and str(executable) not in executable_versions:
        return False, f"executable not found: {executable}"
    minimum = str(adapter.get("minimum_node", ""))
    if minimum:
        current = executable_versions.get("node") or _node_version()
        if not current:
            return False, "Node.js not found"
        if _version_tuple(current) < _version_tuple(minimum):
            return False, f"Node.js {minimum}+ required; found {current}"
    return True, "adapter available"


@dataclass(frozen=True)
class ProviderProbe:
    """One provider readiness result."""

    provider: str
    state: str
    evidence_state: str
    adapter_kind: str
    capabilities: tuple[str, ...]
    missing_credentials: tuple[str, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "state": self.state,
            "evidence_state": self.evidence_state,
            "adapter_kind": self.adapter_kind,
            "capabilities": list(self.capabilities),
            "missing_credentials": list(self.missing_credentials),
            "reason": self.reason,
        }


def probe_provider(
    provider: Mapping[str, Any],
    *,
    env: Mapping[str, str],
    adapters: set[str],
    failures: Mapping[str, str],
    executable_versions: Mapping[str, str],
    capability: str | None = None,
) -> ProviderProbe:
    """Return an honest network-free readiness state for one provider."""
    provider_id = str(provider["id"])
    credentials_complete, credentials_present, missing = _credentials(provider, env, capability)
    adapter_ok, adapter_reason = _adapter_available(provider, env, adapters, executable_versions)
    adapter_kind = str(provider.get("adapter", {}).get("kind", "unknown"))
    # A tool explicitly confirmed in the current session has already crossed
    # its external authentication boundary. Do not inspect persisted MCP config
    # or require the same credential to be duplicated into this process.
    if adapter_ok and adapter_kind in {"mcp", "extension"}:
        credentials_complete = True
        credentials_present = True
        missing = []
    failure = failures.get(provider_id)
    if failure:
        state = "failed"
        reason = str(failure)
    elif adapter_ok and credentials_complete:
        state = "ready"
        reason = "all local readiness requirements satisfied"
    elif adapter_ok or credentials_present:
        state = "partial"
        reason = adapter_reason if not adapter_ok else "credential set incomplete"
    else:
        state = "unavailable"
        reason = adapter_reason if not adapter_ok else "credentials not configured"
    if state not in READINESS_STATES:
        raise ProviderContractError(f"invalid readiness state: {state}")
    return ProviderProbe(
        provider=provider_id,
        state=state,
        evidence_state=EVIDENCE_STATE_MAP[state],
        adapter_kind=adapter_kind,
        capabilities=tuple(str(item) for item in provider.get("capabilities", [])),
        missing_credentials=tuple(missing),
        reason=reason,
    )


def inspect_registry(
    registry: Mapping[str, Any],
    *,
    env: Mapping[str, str] | None = None,
    adapters: set[str] | None = None,
    failures: Mapping[str, str] | None = None,
    executable_versions: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Probe all providers and return a redacted deterministic status artifact."""
    environment = dict(os.environ if env is None else env)
    active_adapters = set(adapters or ())
    failed = dict(failures or {})
    versions = dict(executable_versions or {})
    probes = [
        probe_provider(
            provider, env=environment, adapters=active_adapters,
            failures=failed, executable_versions=versions,
        )
        for provider in registry["providers"]
    ]
    result = {
        "schema_version": "1.0",
        "states": [probe.as_dict() for probe in sorted(probes, key=lambda item: item.provider)],
        "summary": {
            state: sum(probe.state == state for probe in probes)
            for state in ("ready", "partial", "unavailable", "failed")
        },
        "secrets_emitted": False,
    }
    return redact(result, _credential_values(registry, environment))


def resolve_capability(
    registry: Mapping[str, Any],
    capability: str,
    **probe_options: Any,
) -> dict[str, Any]:
    """Select the first ready provider, then partial, in locked fallback order."""
    order = registry["fallback_order"].get(capability)
    if not order:
        raise ProviderContractError(f"unknown capability: {capability}")
    environment = dict(os.environ if probe_options.get("env") is None else probe_options.get("env"))
    active_adapters = set(probe_options.get("adapters") or ())
    failures = dict(probe_options.get("failures") or {})
    versions = dict(probe_options.get("executable_versions") or {})
    providers = {str(item["id"]): item for item in registry["providers"]}
    candidates = [
        probe_provider(
            providers[provider], env=environment, adapters=active_adapters,
            failures=failures, executable_versions=versions, capability=capability,
        ).as_dict()
        for provider in order
    ]
    selected = next((item for item in candidates if item["state"] == "ready"), None)
    if selected is None:
        selected = next((item for item in candidates if item["state"] == "partial"), None)
    result = {
        "schema_version": "1.0",
        "capability": capability,
        "selected_provider": selected["provider"] if selected else None,
        "selected_state": selected["state"] if selected else "unavailable",
        "candidates": candidates,
        "fallback_order": list(order),
        "missing_is_zero": False,
        "secrets_emitted": False,
    }
    return redact(result, _credential_values(registry, environment))


def _fixture_scenario(path: Path, name: str) -> tuple[dict[str, str], set[str], dict[str, str], dict[str, str]]:
    try:
        root = json.loads(path.read_text(encoding="utf-8"))
        scenario = root["scenarios"][name]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ProviderContractError(f"unable to load fixture scenario {name!r}: {exc}") from exc
    return (
        {str(key): str(value) for key, value in scenario.get("env", {}).items()},
        {str(item) for item in scenario.get("adapters", [])},
        {str(key): str(value) for key, value in scenario.get("failures", {}).items()},
        {str(key): str(value) for key, value in scenario.get("executable_versions", {}).items()},
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--status", action="store_true", help="probe every provider")
    parser.add_argument("--capability", help="resolve one capability")
    parser.add_argument("--adapter", action="append", default=[], help="confirm a runtime adapter")
    parser.add_argument("--failed", action="append", default=[], metavar="PROVIDER=REASON")
    parser.add_argument("--fixture", type=Path, help="offline readiness fixture")
    parser.add_argument("--scenario", default="mixed", help="fixture scenario name")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()
    try:
        registry = load_registry(args.registry)
        failures: dict[str, str] = {}
        for item in args.failed:
            if "=" not in item:
                raise ProviderContractError("--failed requires PROVIDER=REASON")
            provider, reason = item.split("=", 1)
            failures[provider] = reason
        env: Mapping[str, str] | None = None
        adapters = set(args.adapter)
        versions: dict[str, str] = {}
        if args.fixture:
            env, fixture_adapters, fixture_failures, versions = _fixture_scenario(
                args.fixture, args.scenario
            )
            adapters.update(fixture_adapters)
            failures.update(fixture_failures)
        options = {
            "env": env,
            "adapters": adapters,
            "failures": failures,
            "executable_versions": versions,
        }
        result = (
            resolve_capability(registry, args.capability, **options)
            if args.capability else inspect_registry(registry, **options)
        )
        print(json.dumps(result, indent=2, sort_keys=True) if args.json else json.dumps(result))
        return 0
    except ProviderContractError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
