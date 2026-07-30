# Profound extension setup

Run `./extensions/profound/install.sh` or `.\extensions\profound\install.ps1`. Installation copies the `seo-profound` workflow and never reads or writes credentials.

Keep `PROFOUND_API_KEY` in the environment or a secret manager and connect a Profound REST/MCP adapter. Every result must preserve platform surface, prompt sample, locale, date range, and report provenance.

Official API reference: https://docs.tryprofound.com/api-reference/reports/query-visibility

Readiness: `python scripts/provider_registry.py --capability ai.visibility --json`

Remove: `./extensions/profound/uninstall.sh` or `.\extensions\profound\uninstall.ps1`
