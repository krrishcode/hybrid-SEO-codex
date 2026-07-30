# Phase 5 — Provider adapter layer

Phase 5 separates audit logic from vendor availability. `planning/provider-capabilities.json` owns capability-specific ordering; `scripts/provider_registry.py` performs a network-free readiness probe and never returns credential values.

## Readiness contract

| Provider state | Phase-2 evidence state | Meaning |
|---|---|---|
| `ready` | `measured` | Adapter and one complete credential set are locally confirmed, an authenticated runtime tool is explicitly confirmed, or the provider is public/no-auth. |
| `partial` | `partial` | Only the adapter or credentials are confirmed, or a runtime requirement is incomplete. Calls must carry a coverage caveat. |
| `unavailable` | `not_measured` | No usable adapter/credential combination is confirmed. Missing is not zero. |
| `failed` | `failed` | An explicit runtime/health failure occurred. Failure text is redacted before output. |

MCP and external REST adapters require an explicit current-session confirmation. The presence of an extension skill does not make a provider ready.

## Selection

`python scripts/provider_registry.py --capability backlinks.metrics --json`

Selection is deterministic: first `ready` provider in the locked capability order, otherwise first `partial`, otherwise no selection. Each metric retains vendor-specific provenance; proprietary ratings are not treated as interchangeable scales.

## Providers

- Core/current: Google, DataForSEO, Firecrawl, Gemini image generation.
- Optional reviewed ports: Ahrefs API v3, Bing Webmaster, SE Ranking, Profound, Unlighthouse.
- Backlink fallbacks: Moz and Common Crawl Web Graph.

Current official requirements verified on 2026-07-31 include Ahrefs API v2 deprecation, DataForSEO Basic authentication, Bing OAuth 2.0/API-key access, SE Ranking `Authorization: Token`, Firecrawl Bearer authentication, and Unlighthouse `0.18.0` with Node.js 22.18+.

## Credential safety

Optional installers delegate to `scripts/provider_extension.py`. They copy a skill only and never prompt for, accept, print, or persist secret values. Credentials remain in the process environment or a secret manager. Status artifacts include only credential names that are missing.

Unlighthouse is URL-safe, route/timeout bounded, package-pinned, and redacts secret-like query values from returned targets and process tails. Bing request exceptions cannot serialize its query API key.

## Verification

```bash
python scripts/verify_phase5.py --json
python -m pytest tests/test_phase5_providers.py tests/test_phase5_adapters.py tests/test_phase5_contract.py
```
