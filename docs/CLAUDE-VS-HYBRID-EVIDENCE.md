# Claude SEO vs Hybrid Codex SEO - Final Evidence Table

Comparison boundary: Claude SEO commit `09d37c7` and Codex SEO baseline commit
`97c59bc`, both locked in `upstream.lock.json`. This is a repository and
benchmark comparison, not a claim about future upstream versions or live search
ranking outcomes.

| Dimension | Claude SEO at locked commit | Hybrid Codex SEO after Phase 7 | Evidence-based result |
|---|---|---|---|
| Primary runtime | Claude plugin/runtime with Markdown subagents | Codex plugin paths with 26 TOML agents | Hybrid is Codex-native; Claude remains Claude-native |
| Skill inventory | 25 skill directories | 29 skill directories | Hybrid preserves Codex-only performance/visual/firecrawl and adds reviewed content-brief/refuter capability |
| Agent inventory | 18 Markdown profiles | 26 TOML profiles sharing the Phase-4 output contract | Hybrid has broader Codex delegation coverage |
| Extension families | 8 | 8 | Coverage is equal by family; Hybrid adds provider-neutral readiness and fallback state |
| SEO knowledge baseline | Claude SEO 2.2.4 source knowledge | 18 synchronized knowledge files across 8 critical domains, with Claude 2.2.4 as baseline and primary-source overrides | Knowledge is now parity-gated rather than selectively summarized |
| Acquisition safety | Mature URL/render/sitemap controls | Reviewed Claude controls adapted behind Codex-compatible raw-fetch defaults and evidence capture | Hybrid retains the security strengths without changing Codex interfaces |
| Evidence model | Strong specialist scripts and tests; no shared `contracts/` evidence schema in the locked tree | JSON Schema evidence, finding, specialist, refuter, audit and artifact contracts | Hybrid supplies a machine-verifiable cross-specialist boundary |
| Missing provider data | Capability-specific behavior | Explicit `not_measured`/`partial`/`failed`; missing never becomes zero | Hybrid has the stronger global invariant |
| Synthesis | Prompt/workflow-led unified reporting | Deterministic deduplication, contradiction preservation, independent refuter and coverage-aware score | Hybrid adds adversarial and replayable synthesis |
| Critical severity | Specialist/release tests | Two-independent-direct-source gate plus rejection trace | Hybrid makes Critical publication evidence-gated |
| Reports | Markdown/HTML/PDF tooling | One immutable model rendered to JSON/HTML/paginated PDF with SHA-256 parity | Hybrid provides deterministic cross-format parity |
| Installation | Mature Claude runtime/installers | Transactional Codex installer, backup, rollback, ownership manifest and safe uninstall | Hybrid is safer for Codex-managed state |
| Release integrity | SHA-256 release manifest; locked script recommends separate external GPG signing | SHA-256 per-file manifest with embedded Ed25519 public key/signature verification | Hybrid closes the manifest-signature verification loop in one command |
| Quality benchmark | Extensive tests, but no golden benchmark-suite path in the locked tree | Three offline golden controls, three runs each: precision 1.0, recall 1.0, FPR 0.0, expectation coverage 1.0, reproducibility 1.0 | Hybrid has executable measured thresholds; corpus scope remains limited and disclosed |
| Upstream maintenance | Source project | Weekly read-only lag check; changes require selective review and lock update | Hybrid monitors rather than auto-merging upstream |

## Knowledge synchronization boundary

`planning/knowledge-sync.json` records the source and transformed SHA-256 for
18 knowledge files covering content, GEO, technical, schema, local, hreflang,
programmatic, and e-commerce SEO. `scripts/sync_claude_knowledge.py --check`
fails on knowledge drift. Claude SEO remains the knowledge baseline; Hybrid
adds only Codex execution, cache, evidence, refutation, and reporting overlays.

The synchronization is not blind. Current primary documentation takes
precedence when it contradicts the locked Claude snapshot. For example, the
Google Search changelog says the Book Actions deprecation banner was removed
because a live Google Search feature still consumes it, so Hybrid preserves
Book Actions as supported instead of copying the stale deprecation statement.

## Measured benchmark boundary

The Phase-7 corpus covers:

1. a known e-commerce issue set with seven expected findings, one contradiction,
   one rejected unsupported Critical claim and one forbidden false-positive;
2. a clean measured control across all seven scoring categories;
3. a missing-data control that must produce no findings and no numeric health
   score.

The metrics prove deterministic behavior on this corpus. They do not estimate
precision or recall across the open web. Expanding the corpus is part of the
maintenance process.

## Conclusion

For Codex execution, Hybrid Codex SEO is the stronger product at these locked
inputs because it carries Claude SEO's reviewed 2.2.4 knowledge baseline into Codex
interfaces and adds shared evidence contracts, refutation, bounded execution,
transactional packaging, signed integrity and benchmark gates. Claude SEO
remains the upstream knowledge and maintenance reference; knowledge parity is
hash-gated, while future upstream changes still require primary-source review.
