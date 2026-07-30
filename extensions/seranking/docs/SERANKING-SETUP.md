# SE Ranking extension setup

Run `./extensions/seranking/install.sh` or `.\extensions\seranking\install.ps1`. The installer copies the skill but never prompts for or stores `SERANKING_API_KEY`.

Keep the key in the environment or a secret manager and connect a REST/MCP adapter in the current Codex session. The Data and Project APIs share one key; endpoint access and credits still depend on the account. Prefer the `Authorization: Token ...` header.

Official docs: https://seranking.com/api/data/getting-started/

Readiness: `python scripts/provider_registry.py --capability serp.live --json`

Remove: `./extensions/seranking/uninstall.sh` or `.\extensions\seranking\uninstall.ps1`
