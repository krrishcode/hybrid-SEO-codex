# Phase 1 — Secure Acquisition and Portability Foundation

Implementation status: complete locally. The three-OS CI matrix is configured; its first remote run is still required for the hard cross-platform exit gate.

## Scope delivered

### Canonical URL safety

`scripts/url_safety.py` is now the hardened network boundary for new acquisition code. It provides:

- HTTP(S)-only parsing and normalization
- Rejection of userinfo, encoded/backslash authority confusion and malformed ports
- Canonicalization and blocking of decimal, hexadecimal, octal and shortened IPv4 forms
- Metadata, private, loopback, link-local, reserved, multicast and unspecified address blocking
- Strict A-record validation
- DNS pinning between validation and connection
- Validation of redirect-target resolutions inside the pinned scope
- A fail-closed Playwright route handler for browser subresources

The module came from the Claude commit locked in `upstream.lock.json` and was adapted only for Codex branding and interfaces.

### Compatible raw fetch

`scripts/fetch_page.py` retains the Codex behavior that Phase 0 identified as canonical:

- Raw HTTP remains the default (`--render never`)
- `--json` still emits metadata without the page body
- `--output`, timeout, redirects, custom user agent and Googlebot options remain available

It now adds deterministic response decoding and uses the DNS-pinned safe session. Encoding order is BOM, HTTP charset, early HTML meta charset, then UTF-8 with replacement.

### SPA-aware rendering

`scripts/render_page.py` adds `never`, `auto` and `always` modes. `auto` renders only when raw HTML resembles a hydration shell. Browser navigation and subresources use the Phase-1 safety guard. Optional extraction dependencies degrade explicitly instead of silently fabricating content.

### Safe sitemap discovery

`scripts/sitemap_discovery.py` now provides bounded discovery across robots declarations and common fallback paths. It deduplicates candidates, records cross-host declarations, rejects unsafe targets, caps response sizes, disables DTD/entity/network processing and distinguishes URL sets, indexes, feeds and text sitemaps.

### Credential and Windows portability hardening

- OAuth token writes use `os.open` with an explicit `0o600` creation mode, best-effort descriptor chmod and guaranteed descriptor closure.
- POSIX systems continue to remediate token permissions on load.
- Windows readiness no longer treats POSIX bits as ACL evidence.
- Credential security tests run on Windows instead of skipping: they verify the private creation-mode request, safe persistence/overwrite/load behavior and descriptor closure without misrepresenting POSIX compatibility bits as Windows ACLs.
- DataForSEO PowerShell installer output is ASCII-safe and every PowerShell file parses successfully.
- WeasyPrint is loaded only for PDF output, so CLI help and non-PDF reports remain portable when native PDF libraries are absent.

### Cross-platform CI

`.github/workflows/runners-ci.yml` now defines Ubuntu, Windows and macOS jobs. Bash syntax gates run on Unix-like runners; Windows parses all PowerShell files. Compilation and CLI-help checks use the shell-neutral `scripts/verify_runners.py` entry point on every runner before tests execute.

## Interface and security invariants

1. New network acquisition code must use `url_safety.py`.
2. New browser code must install the safe route handler before navigation.
3. Raw fetch is the compatibility default; rendering must be explicit or heuristic `auto`.
4. Redirect chains must not bypass hostname/IP validation.
5. Response bytes must be decoded deterministically.
6. Sitemap payloads are bounded and parsed without DTDs or network access.
7. Windows ACL limitations must be disclosed, not represented as successful POSIX enforcement.
8. No Phase-2 evidence/finding contracts are introduced in this phase.

## Verification

Run:

```bash
python scripts/verify_phase1.py --json
python -m pytest -p no:cacheprovider \
  tests/test_url_safety.py \
  tests/test_fetch_page_decoding.py \
  tests/test_render_page.py \
  tests/test_sitemap_discovery.py \
  tests/test_demo_readiness.py \
  tests/test_phase0_contract.py \
  tests/test_phase1_contract.py
```

The manifest at `planning/phase1-manifest.json` records local results and keeps the remote three-OS run explicit rather than claiming it was executed locally.

Local Windows result: **160 passed, 0 skipped** in the focused Phase-1 suite and **214 passed, 0 skipped** in the complete repository suite. The Phase-1 verifier rejects committed pytest skip markers. All **56 CLI help checks** and **57 compile targets** passed. Live smoke verification blocked `127.0.0.1`, fetched `https://example.com` with HTTP 200, kept its auto-render path raw because it was not an SPA shell, and completed sitemap discovery without an execution error. PowerShell parsing passed locally; Bash syntax remains delegated to the configured Ubuntu/macOS CI jobs because Bash is unavailable on this Windows host.
