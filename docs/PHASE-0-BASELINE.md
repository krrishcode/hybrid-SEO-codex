# Phase 0 Baseline and Design Freeze

Status: complete on 2026-07-30.

## Clean reset performed

The previous experimental hybrid working tree was intentionally removed at the user's request. The repository was reset to Codex commit `97c59bcdac3c9538bf0e3ae456c1e73aa387f85a`, and its untracked hybrid files, generated output and caches were deleted. Phase 0 then started from that clean base.

## Locked sources

| Source | Version | Commit | Role |
|---|---:|---|---|
| Codex SEO | `1.9.6+codex.5` | `97c59bcdac3c9538bf0e3ae456c1e73aa387f85a` | Canonical execution, packaging and agent base |
| Claude SEO | `2.2.4` | `09d37c7b66ed3ca9c6efbdb765a805a6c76a8f01` | Selective capability and knowledge source |

The exact machine-readable lock is `upstream.lock.json`.

## Baseline inventory

| Surface | Codex baseline | Claude baseline | Phase decision |
|---|---:|---:|---|
| Skill directories | 27 | 25 | Preserve Codex skill surface; review Claude content brief |
| Agent profiles | 24 TOML | 18 Markdown | TOML remains canonical |
| Extension families | 3 | 8 | Provider breadth deferred to Phase 5 |
| Root Python scripts | 50 | 53 | Port per capability, never by directory merge |
| Test files | 11 | 35 | Retain both useful test surfaces after adaptation |

Codex-only skills at the locked commits: `seo-firecrawl`, `seo-performance`, `seo-visual`.

Claude-only skill: `seo-content-brief`.

Claude-only extensions: Ahrefs, Bing Webmaster, Profound, SE Ranking and Unlighthouse.

## Source ownership

| Concern | Canonical owner |
|---|---|
| `.codex-plugin/plugin.json`, installation and Codex paths | Codex SEO |
| TOML agents and Codex delegation | Codex SEO |
| Deterministic wrappers, artifacts and shared cache | Codex SEO |
| Hardened URL safety, rendering and sitemap acquisition candidates | Claude SEO, ported only in Phase 1 |
| Advanced content, schema and technical analyzers | Claude SEO candidates, reviewed in Phase 3 |
| Evidence/finding/refuter contracts | New Hybrid layer, designed in Phases 2 and 4 |
| Provider fallback policy | New Hybrid layer, implemented in Phase 5 |

Claude's `runtime.py`, release signing, installers and `.claude` configuration are not canonical for the hybrid. They may inform design, but cannot be copied into the Codex runtime unchanged.

## Capability comparison and routing decision

| Area | Codex strength | Claude strength | Scheduled phase |
|---|---|---|---:|
| Packaging | Codex-native plugin and TOML agents | Mature Claude runtime | 6 |
| Deterministic automation | Headless wrappers and reports | More specialist CLI utilities | 2–4 |
| URL security | Basic public URL validation | Strong URL safety, redirect and render controls | 1 |
| Rendering | Visual/headless audit workflows | Raw-to-SPA render fallback | 1 |
| Content | E-E-A-T analyzer | Quality, humanization, claim verification, content brief | 3 |
| Technical | Core technical and performance analyzers | LCP subparts, preload, IndexNow, parasite risk | 3 |
| Schema/commerce | Existing schema workflow | Modern generators, commerce validation, UCP/IPTC | 3 |
| Synthesis | Unified report generation | Broader prompts/references | 4 |
| Providers | Google, DataForSEO, Firecrawl, image generation | Five additional provider extensions | 5 |
| Release QA | Codex contract tests | Larger portability/release test surface | 6–7 |

## Baseline test evidence

The untouched Codex baseline was executed on Windows with all requirement groups and pytest cache disabled.

Result: **54 passed, 2 failed**.

Known failures:

- `tests/test_demo_readiness.py::test_settings_check_is_sanitized`
- `tests/test_demo_readiness.py::test_build_report_without_live_checks`

Both failures arose because a POSIX `0600` permission-bit expectation was applied on Windows. Before Phase 1 began, the readiness check was made platform-aware: POSIX continues to enforce group/other mode restrictions, while Windows reports its ACL model and does not pretend POSIX bits are authoritative.

Phase-0 verification itself passed. Before the portability fix, the focused contract suite reported **3 passed**, and the full post-Phase-0 suite reported **57 passed, 2 failed** with exactly the two recorded baseline failures. The follow-up result after the fix is recorded in `planning/phase0-manifest.json`.

Pre-Phase-1 defect resolution result: **8 focused tests passed** and the complete suite reported **62 passed, 0 failed**. Phase 1 can therefore begin from a green baseline.

## Risk register

| Risk | Consequence | Control |
|---|---|---|
| Blind upstream merge | Codex interfaces and paths regress | Selective imports from locked commits only |
| Stale SEO policy text | Confident but wrong recommendations | Phase-2 claim provenance and freshness rules |
| Analyzer refetch drift | Specialists judge different page states | Phase-2 collect-once evidence |
| Missing provider interpreted as zero | False findings and scores | Explicit `not_measured` contract |
| Severity inflation | Untrustworthy audits | Phase-4 refuter and Critical gates |
| Windows/POSIX divergence | Installer and CI failures | Three-OS gates beginning in Phase 1 |
| Credential leakage | Security incident | Sanitized readiness and external secret storage |
| Feature-count chasing | Large but unreliable product | Per-capability tests and phase exit gates |

## Phase 0 exit checklist

- [x] Prior experimental hybrid implementation removed
- [x] Codex baseline restored and verified clean before Phase-0 writes
- [x] Both upstream commits locked
- [x] Baseline counts captured
- [x] Baseline test defects recorded
- [x] Source ownership decided
- [x] Phase 1–7 entry/exit sequence documented
- [x] Dependency-free verifier added
- [x] No feature capability ported during Phase 0

Run `python scripts/verify_phase0.py --json` for the executable gate.
