---
name: seo-ahrefs
description: Use Ahrefs API v3 data for backlink, organic, keyword, SERP, audit, and Brand Radar analysis when an Ahrefs runtime adapter is actually available.
---

# Ahrefs provider

Use this optional skill only after `provider_registry.py` reports Ahrefs `ready` for the requested capability. Ahrefs API v2 was deprecated on 2025-11-01; do not use v2 endpoints or claims.

## Setup and routing

- Install the skill with `extensions/ahrefs/install.sh` or `install.ps1`.
- Keep `AHREFS_API_TOKEN` in the process environment or a secret manager. The installer never stores it.
- Confirm Ahrefs tools are visible in the current Codex session; a copied skill alone is only `partial` readiness.
- Route metrics/backlinks/organic/keywords/Brand Radar requests through the available API v3 adapter.
- For live SERPs, prefer the first `ready` provider in `planning/provider-capabilities.json`.

## Evidence rules

- Attach provider, endpoint/tool, capture time, target, units consumed, and response coverage to every evidence record.
- Never translate missing rows, exhausted units, or a failed request into zero.
- Do not compare Ahrefs proprietary ratings numerically with Moz metrics as if they shared a scale.
- For 50 or more targets, disclose estimated API-unit use before execution.
- Write reusable summaries to `.seo-cache/`; never cache tokens or authorization headers.

Official reference: https://docs.ahrefs.com/en/api/docs/introduction
