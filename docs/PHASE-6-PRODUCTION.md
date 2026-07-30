# Phase 6 - Production Packaging

Phase 6 makes the hybrid suite installable, verifiable, bounded, and removable on
Windows, Linux, and macOS. It does not silently migrate credentials or cache data
from Claude SEO.

## Transactional installation

`scripts/install_manager.py` stages a reviewed local checkout before replacing any
managed target. Existing managed targets are moved to
`$CODEX_HOME/.codex-seo/backups/`, every installed file is hashed, and the
installation manifest is written atomically only after deployment succeeds.

The shell and PowerShell installers use this manager before bootstrapping the
Python environment. A failed bootstrap rolls back an existing install or removes
a failed fresh install. The uninstaller removes only manifest-owned targets and
preserves unrelated skills, agents, and rollback backups.

Commands for an already downloaded checkout:

```bash
python scripts/install_manager.py install --source . --codex-root /path/to/.codex --json
python scripts/install_manager.py verify --codex-root /path/to/.codex --json
python scripts/install_manager.py rollback --codex-root /path/to/.codex --json
python scripts/install_manager.py uninstall --codex-root /path/to/.codex --json
```

Migration from Claude SEO is detection-only. Paths may be reported, but
credentials, caches, settings, hooks, and provider state are never copied.

## Report parity

`scripts/report_artifacts.py` builds one immutable rendering model and writes:

- `report.json` - canonical machine-readable model;
- `report.html` - self-contained accessible browser/print view;
- `report.pdf` - deterministic, paginated A4 deliverable;
- `artifact-manifest.json` - SHA-256 and byte size for all three formats.

The verifier reopens the PDF, extracts text, checks required finding/report
tokens across formats, verifies all hashes, and requires at least two pages. The
manifest follows `contracts/report-artifact-manifest.schema.json`.

```bash
python scripts/report_artifacts.py audit.json --output-dir output/report --json
python scripts/report_artifacts.py --verify-only output/report --json
```

## Bounded defaults

`planning/performance-budgets.json` is the release-owned source of truth.

| Workflow | Default | Hard maximum |
|---|---:|---:|
| Headless audit crawl | 200 pages | 500 pages |
| Sitemap status checks | 100 URLs | 500 URLs |
| Unlighthouse crawl | 200 routes | 1,000 routes |
| Unlighthouse timeout | 600 seconds | 3,600 seconds |
| Report findings | 100 | 500 |

The headless audit exposes `--max-pages`; invalid values fail before any target
request begins. Missing measurements remain `not_measured`, never zero.

## Cross-platform release gate

CI runs on `ubuntu-latest`, `windows-latest`, and `macos-latest` with Python 3.11.
Each matrix member performs syntax/compile checks, the complete repository suite,
and `scripts/packaging_smoke.py`, which exercises:

1. clean local installation;
2. full manifest hash verification;
3. an installed provider-registry smoke command;
4. manifest-safe uninstall;
5. preservation of an unrelated user-owned skill.

Run the local Phase 6 gate with:

```bash
python scripts/verify_phase6.py --json
```
