---
name: seo-bing
description: Use Bing Webmaster Tools and IndexNow for verified-site search performance, inbound-link data, and supported URL submission workflows.
---

# Bing Webmaster provider

Use Bing data only for properties the authenticated account can access. Bing supports OAuth 2.0 (recommended) and API keys; the local legacy wrapper supports API-key calls, while a runtime adapter may supply OAuth access.

## Setup and routing

- Install with `extensions/bing-webmaster/install.sh` or `install.ps1`.
- Configure `BING_WEBMASTER_API_KEY` or `BING_WEBMASTER_ACCESS_TOKEN` outside the repository.
- Run `python scripts/provider_registry.py --capability search.performance --json` before selection.
- Use `scripts/bing_webmaster.py` for verified-site inbound-link operations.
- Use `scripts/indexnow_submit.py` only when the user authorizes submission and controls the host/key.

## Evidence rules

- A property access failure is `failed` or `not_measured`, never zero traffic or links.
- Bing verified-site link data is not an arbitrary competitor backlink index.
- Keep API keys, bearer tokens, IndexNow keys, and authorization URLs out of artifacts and logs.
- Cache only normalized metrics and provenance in `.seo-cache/`.

Official references: https://learn.microsoft.com/en-us/bingwebmaster/getting-access and https://learn.microsoft.com/en-us/bingwebmaster/oauth2
