# Ahrefs extension setup

Run `./extensions/ahrefs/install.sh` or `.\extensions\ahrefs\install.ps1`. The installer copies only the `seo-ahrefs` skill into the Codex skills directory. It never asks for or stores a token.

Keep `AHREFS_API_TOKEN` in the process environment or a secret manager, connect an API v3-compatible Ahrefs adapter, and confirm it to the registry for that session. A token without a runtime adapter is `partial`, not `ready`.

Ahrefs API v2 was deprecated on 2025-11-01. Use API v3/Connect documentation: https://docs.ahrefs.com/en/api/docs/introduction

Dry run: `python scripts/provider_extension.py install ahrefs --dry-run --json`

Remove: `./extensions/ahrefs/uninstall.sh` or `.\extensions\ahrefs\uninstall.ps1`
