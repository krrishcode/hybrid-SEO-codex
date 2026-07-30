# Unlighthouse extension setup

Current reviewed package: `unlighthouse@0.18.0`. It requires Node.js 22.18+ and Chrome/Chromium.

Run `./extensions/unlighthouse/install.sh` or `.\extensions\unlighthouse\install.ps1` to copy the optional skill. The installer performs no download and stores no credentials. `npx` downloads the pinned package on the first authorized audit run.

Readiness: `python scripts/provider_registry.py --capability performance.lab-sitewide --json`

Run: `python scripts/unlighthouse_run.py https://example.com --max-routes 50 --json`

The wrapper enforces URL safety, route and timeout bounds, pinned package provenance, and secret-like query redaction. Results are lab data, not CrUX field data.

Official docs: https://unlighthouse.dev/guide/getting-started/installation
