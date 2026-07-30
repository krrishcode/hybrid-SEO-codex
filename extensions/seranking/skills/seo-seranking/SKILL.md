---
name: seo-seranking
description: Use the current SE Ranking Data and Project APIs for SERPs, keywords, backlinks, audits, competitors, and AI Search data through an authenticated runtime adapter.
---

# SE Ranking provider

SE Ranking uses one API key across Data and Project APIs, but endpoint availability and credits depend on the account. Do not claim cross-platform AI visibility fields unless the selected endpoint actually returns them.

## Setup and routing

- Install with `extensions/seranking/install.sh` or `install.ps1`.
- Keep `SERANKING_API_KEY` in the environment or a secret manager.
- Prefer the `Authorization: Token ...` header over query-string authentication.
- Confirm the external REST/MCP adapter is present; the extension ships workflow instructions, not a hidden network client.
- Resolve vendor order with `python scripts/provider_registry.py --capability serp.live --json` and `planning/provider-capabilities.json`.

## Evidence rules

- Record endpoint, database/location/language, capture time, credit cost, and sample size.
- Label sampled AI visibility as sampled; do not imply it reproduces every consumer UI surface.
- Missing plan access, insufficient credits, and empty responses are distinct states.
- Cache normalized non-secret evidence only in `.seo-cache/`.

Official reference: https://seranking.com/api/data/getting-started/
