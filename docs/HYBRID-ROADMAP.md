# Hybrid Codex SEO Roadmap: Phase 0 to Phase 7

This roadmap is sequential. A phase may start only after the preceding phase's verifier and tests pass. Every upstream import must come from the commits locked in `upstream.lock.json`; there is no wholesale repository merge.

## Phase 0 — Baseline and design freeze

Goal: create a reproducible starting point before any capability is ported.

Deliverables:

- Exact Codex and Claude commit locks
- Baseline inventories and test result
- Source-ownership decisions
- Capability-gap and risk registers
- Phase 1–7 entry and exit gates
- Dependency-free Phase-0 verifier

Exit gate: `python scripts/verify_phase0.py --json` and `python -m pytest tests/test_phase0_contract.py` pass. No feature-phase files are present.

## Phase 1 — Secure acquisition and portability foundation

Goal: make every later analyzer consume safe, portable page acquisition.

Scope:

- URL normalization and SSRF/private-network protection
- DNS and redirect revalidation
- Raw fetch compatibility and decoding
- SPA-aware render fallback
- Sitemap discovery safety
- Regression coverage for POSIX modes and Windows ACL-aware readiness

Exit gate: security, redirect, decoding, render and sitemap tests pass on Windows, Linux and macOS. Existing JSON CLI contracts remain compatible.

## Phase 2 — Evidence and finding contracts

Goal: establish collect-once, replayable evidence before adding more specialists.

Scope:

- Normalized evidence schema and SHA-256 identity
- Structured finding schema
- Severity, confidence and evidence-type gates
- Deterministic deduplication and contradiction representation
- Missing providers represented as `not_measured`

Exit gate: a captured fixture can be replayed without network access and yields the same normalized analyzer input and finding IDs.

## Phase 3 — Specialist capability merge

Goal: selectively port Claude's strongest analysis features onto Phase-2 contracts.

Scope:

- Content quality, humanization suggestions and claim verification
- Content-brief workflow
- Modern schema generation and commerce validation
- Preload/bfcache, LCP subparts, IndexNow and parasite-risk checks
- Agent UX, UCP, IPTC AI labeling and deprecation linting
- Reviewed current reference material

Exit gate: each imported capability has Codex paths, JSON output, unit tests, provenance and a documented reason for inclusion. No analyzer bypasses Phase-1 URL safety.

## Phase 4 — Orchestration and adversarial synthesis

Goal: make Codex coordination stronger than either upstream implementation alone.

Scope:

- Shared contract across TOML agents
- Evidence-aware specialist routing
- Independent refuter decision pass
- Root-cause deduplication and contradiction resolution
- Measurement-coverage-aware health scoring

Exit gate: a multi-specialist fixture produces one traceable report; unsupported Critical findings are rejected and unresolved conflicts remain explicit.

## Phase 5 — Provider adapter layer

Goal: add vendor breadth without coupling audit logic to a single provider.

Scope:

- Google, DataForSEO, Firecrawl and image generation
- Ahrefs, Bing Webmaster, SE Ranking, Profound and Unlighthouse
- Moz and Common Crawl fallbacks
- Capability registry, readiness and deterministic fallback order
- Credential-safe optional installation

Exit gate: contract tests cover ready, unavailable, partial and failed provider states. No credential value appears in artifacts or logs.

## Phase 6 — Packaging, reporting and cross-platform production

Goal: produce installable, supportable Codex-native releases.

Scope:

- Codex installers/uninstallers and migration behavior
- Windows/Linux/macOS CI
- HTML/PDF/JSON report parity
- Performance budgets and bounded crawl defaults
- Consistency, portability and release-integrity checks

Exit gate: clean-machine install, smoke audit, uninstall and artifact verification pass on all supported operating systems.

## Phase 7 — Benchmarks, release and maintenance

Goal: prove quality and establish an ongoing release process.

Scope:

- Golden benchmark sites and offline fixtures
- False-positive, reproducibility and coverage metrics
- Claude/Codex upstream-lag monitoring
- Signed release manifest, changelog and rollback instructions
- Final Claude SEO versus Hybrid Codex SEO evidence table

Exit gate: benchmark thresholds pass, all known Critical/High defects are resolved or explicitly waived, and the release is reproducible from locked inputs.

## Rules applying to every phase

1. Read first, write second, verify third.
2. Do not skip phases or pull later-phase features forward.
3. Preserve Codex TOML agents, JSON/headless interfaces and Codex config paths.
4. Port only reviewed files from the locked Claude commit.
5. Never interpret missing API data as zero.
6. Record known defects instead of hiding them with weakened tests.
7. A phase ends with a verifier, tests, changed-file inventory and rollback point.
