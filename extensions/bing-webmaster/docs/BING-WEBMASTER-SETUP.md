# Bing Webmaster extension setup

Run `./extensions/bing-webmaster/install.sh` or `.\extensions\bing-webmaster\install.ps1`. Installation copies workflow instructions only and does not handle secrets.

Configure either `BING_WEBMASTER_API_KEY` for the bundled legacy wrapper or `BING_WEBMASTER_ACCESS_TOKEN` for an OAuth-capable runtime adapter. OAuth 2.0 is Microsoft's recommended method. IndexNow submissions additionally require a user-controlled `INDEXNOW_KEY` and explicit submission intent.

Official access docs: https://learn.microsoft.com/en-us/bingwebmaster/getting-access

Readiness: `python scripts/provider_registry.py --capability search.performance --json`

Remove: `./extensions/bing-webmaster/uninstall.sh` or `.\extensions\bing-webmaster\uninstall.ps1`
