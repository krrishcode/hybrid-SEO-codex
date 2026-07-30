---
name: seo-unlighthouse
description: Run bounded site-wide local Lighthouse audits with Unlighthouse and preserve lab-data provenance separately from CrUX field data.
---

# Unlighthouse provider

Use `scripts/unlighthouse_run.py` for bounded multi-page lab audits. Current Unlighthouse requirements are Node.js 22.18+ and Chrome/Chromium availability.

## Setup and routing

- Install the skill with `extensions/unlighthouse/install.sh` or `install.ps1`.
- Check readiness with `python scripts/provider_registry.py --capability performance.lab-sitewide --json`.
- Run `python scripts/unlighthouse_run.py https://example.com --max-routes 50 --json`.
- Keep the default route cap and timeout unless the user authorizes a larger scan.

## Evidence rules

- Validate the target through Phase-1 URL safety before starting `npx`.
- Report package version, device, route cap, completed routes, failures, and output path.
- Label scores as local Lighthouse lab results; do not present them as CrUX field data.
- Redact cookies, authorization headers, query secrets, stdout, and stderr.
- Store reusable normalized summaries in `.seo-cache/`; raw reports remain opt-in artifacts.

Official reference: https://unlighthouse.dev/guide/getting-started/installation
