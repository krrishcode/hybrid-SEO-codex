# Phase 3: Specialist capability merge

Status: implementation complete locally on 2026-07-31.

Phase 3 selectively ports the strongest specialist analyzers from the locked
Claude SEO commit `09d37c7b66ed3ca9c6efbdb765a805a6c76a8f01` onto the Codex
execution base locked at `97c59bcdac3c9538bf0e3ae456c1e73aa387f85a`.
The authoritative machine-readable inventory is
`planning/phase3-capabilities.json`.

## Included capabilities

| Area | Capabilities | Codex integration |
|---|---|---|
| Content | quality signals, humanization suggestions, claim/citation gaps | Three advisory JSON runners, content and content-brief skills |
| Briefs | new-page and improve-page content briefs | Relevance gate, provider coverage states, JSON companion contract, TOML profile |
| Schema | modern JSON-LD generation, commerce validation, retirement guidance | Deterministic generators/validators and current reviewed references |
| Technical | Speculation Rules, bfcache, LCP subparts, IndexNow, parasite risk | Phase-1 guarded URLs and Phase-2 evidence wrapping |
| Agent/commerce | agent UX, UCP, IPTC AI labels, GBP deprecation lint | Current nested UCP support, guarded rendering, explicit mutation boundaries |
| Updates | dated local SEO update lookup | Queryable JSON instead of model-memory-only guidance |

## Hybrid improvements over the locked Claude implementation

- Current UCP discovery profiles under the nested `ucp` object are supported;
  legacy flat drafts remain readable only for migration audits.
- Every URL-consuming runner is checked for Phase-1 URL-safety integration.
- Google API keys used for LCP subparts travel in headers and error text is
  redacted.
- IndexNow keys enforce the official 8-128 ASCII letter/digit/hyphen grammar,
  not length alone.
- bfcache and agent-UX language is advisory and avoids unsupported ranking claims.
- Specialist JSON can be wrapped deterministically into the Phase-2 evidence
  contract with source commit and Codex path included in the hashed payload.
- Missing providers remain `not_measured` with an explicit reason and null
  payload; they are never converted to numeric zero.

## Evidence workflow

```bash
python scripts/content_quality.py draft.md --json > quality.json
python scripts/specialist_evidence.py \
  --capability content-quality \
  --target https://example.com/page \
  --input quality.json \
  --output quality-evidence.json
```

The wrapper is network-free. The analyzer result, locked source commit, original
source file, and Codex path participate in the evidence payload hash.

## Reviewed primary references

- Google AI optimization guide:
  https://developers.google.com/search/docs/fundamentals/ai-optimization-guide
- Google rich-result simplification announcement:
  https://developers.google.com/search/blog/2025/06/simplifying-search-results
- Google Product and merchant listing documentation:
  https://developers.google.com/search/docs/appearance/structured-data/product
- Google UCP guides:
  https://developers.google.com/merchant/ucp
- IndexNow documentation: https://www.indexnow.org/documentation
- IPTC AI-generated media guidance:
  https://iptc.org/news/iptc-publishes-metadata-guidance-for-ai-generated-synthetic-media/
- Google Merchant AI content guidance:
  https://support.google.com/merchants/answer/14743464
- web.dev bfcache and LCP guidance:
  https://web.dev/articles/bfcache and https://web.dev/articles/optimize-lcp

## Deliberate exclusions

Unlighthouse and vendor adapters remain Phase 5. The refuter and shared
multi-specialist orchestration remain Phase 4. A secondary-source-heavy
`llms.txt` evidence bundle was excluded until its primary claims and measurement
boundaries can be verified.

## Verification

Run:

```bash
python scripts/verify_phase3.py --json
python -m pytest -q
python scripts/verify_runners.py --json
```

The exit gate requires all 15 capability entries to have a Codex path, JSON
behavior, mapped tests, locked provenance, and an inclusion reason. No local
test may be skipped.
