from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import provider_registry  # noqa: E402

REGISTRY = provider_registry.load_registry()
FIXTURE = ROOT / "tests" / "fixtures" / "phase5" / "provider-states.json"


def _scenario(name: str) -> tuple[dict[str, str], set[str], dict[str, str], dict[str, str]]:
    return provider_registry._fixture_scenario(FIXTURE, name)


def test_registry_has_every_phase5_provider_and_unique_fallbacks() -> None:
    providers = {item["id"] for item in REGISTRY["providers"]}
    assert {
        "google", "dataforseo", "firecrawl", "gemini-image", "ahrefs",
        "bing-webmaster", "seranking", "profound", "unlighthouse", "moz",
        "commoncrawl",
    } <= providers
    for order in REGISTRY["fallback_order"].values():
        assert len(order) == len(set(order))
        assert set(order) <= providers


def test_ready_unavailable_partial_failed_contract_and_mapping() -> None:
    env, adapters, failures, versions = _scenario("mixed")
    result = provider_registry.inspect_registry(
        REGISTRY, env=env, adapters=adapters, failures=failures,
        executable_versions=versions,
    )
    by_id = {item["provider"]: item for item in result["states"]}
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    expected = fixture["scenarios"]["mixed"]["expect"]
    for provider, state in expected.items():
        assert by_id[provider]["state"] == state
        assert by_id[provider]["evidence_state"] == provider_registry.EVIDENCE_STATE_MAP[state]
    assert set(result["summary"]) == provider_registry.READINESS_STATES


def test_no_credential_value_appears_in_status_or_failure_logs() -> None:
    env, adapters, failures, versions = _scenario("mixed")
    result = provider_registry.inspect_registry(
        REGISTRY, env=env, adapters=adapters, failures=failures,
        executable_versions=versions,
    )
    artifact = json.dumps(result, sort_keys=True)
    for value in env.values():
        assert value not in artifact
    assert "[REDACTED]" in artifact
    assert result["secrets_emitted"] is False


def test_deterministic_fallback_prefers_ready_then_partial() -> None:
    env, adapters, failures, versions = _scenario("backlink_fallback")
    first = provider_registry.resolve_capability(
        REGISTRY, "backlinks.metrics", env=env, adapters=adapters,
        failures=failures, executable_versions=versions,
    )
    second = provider_registry.resolve_capability(
        REGISTRY, "backlinks.metrics", env=env, adapters=adapters,
        failures=failures, executable_versions=versions,
    )
    assert first == second
    assert first["selected_provider"] == "commoncrawl"
    assert first["selected_state"] == "ready"
    assert first["missing_is_zero"] is False


def test_unknown_capability_fails_closed() -> None:
    try:
        provider_registry.resolve_capability(REGISTRY, "unknown.capability", env={})
    except provider_registry.ProviderContractError as exc:
        assert "unknown capability" in str(exc)
    else:
        raise AssertionError("unknown capability must fail closed")


def test_google_credentials_are_capability_specific() -> None:
    options = {"env": {"GOOGLE_API_KEY": "google-api-secret"}, "adapters": set(), "failures": {}}
    field = provider_registry.resolve_capability(REGISTRY, "performance.field", **options)
    search = provider_registry.resolve_capability(REGISTRY, "search.performance", **options)
    assert field["selected_provider"] == "google"
    assert field["selected_state"] == "ready"
    assert search["selected_provider"] == "google"
    assert search["selected_state"] == "partial"
    assert "GOOGLE_APPLICATION_CREDENTIALS" in search["candidates"][0]["missing_credentials"]


def test_confirmed_runtime_mcp_is_ready_without_reloading_its_secret() -> None:
    result = provider_registry.resolve_capability(
        REGISTRY, "crawl.rendered", env={}, adapters={"firecrawl"}, failures={}
    )
    assert result["selected_provider"] == "firecrawl"
    assert result["selected_state"] == "ready"
    assert result["candidates"][0]["missing_credentials"] == []
