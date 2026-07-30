---
name: seo-profound
description: Use Profound report APIs for authenticated AI-search visibility evidence, prompt coverage, citations, and time-series analysis when the runtime adapter is available.
---

# Profound provider

Profound is an optional AI-visibility source. Treat its metrics as provider-specific observations with explicit platform, prompt-set, geography, locale, and time-window context.

## Setup and routing

- Install with `extensions/profound/install.sh` or `install.ps1`.
- Keep `PROFOUND_API_KEY` in the environment or a secret manager.
- Confirm a Profound REST/MCP adapter in the current session before calling it.
- Run `python scripts/provider_registry.py --capability ai.visibility --json` and use its fallback order; never fabricate Profound data from a generic LLM response.

## Evidence rules

- Record report ID/type, platform surface, prompt sample, locale, date range, and capture time.
- Keep API-derived visibility distinct from manually observed consumer UI results.
- A missing report, unauthorized workspace, or unsupported platform is not a zero share-of-voice result.
- Cache normalized non-secret evidence only in `.seo-cache/`.

Official reference: https://docs.tryprofound.com/api-reference/reports/query-visibility
