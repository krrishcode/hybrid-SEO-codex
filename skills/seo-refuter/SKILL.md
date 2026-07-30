---
name: seo-refuter
description: Independently challenge SEO audit findings against normalized evidence, reject unsupported severity, defer contradictions, and deduplicate actions by root cause. Use for full-audit quality control, adversarial review, disputed findings, evidence validation, contradiction review, or before publishing a health score.
---

# SEO Refuter

Review findings after specialist analysis. Do not gather new evidence, call
providers, or repair a weak claim by inference.

## Inputs

Read the Phase-4 audit artifact or a JSON object containing normalized Phase-2
`findings`, `evidence`, and optional `rejected_candidates`. Treat `.seo-cache`
artifacts as reusable context only when their evidence IDs and payload hashes are
present in the input.

## Decision workflow

1. Verify every referenced evidence ID exists.
2. Reapply Phase-2 severity and confidence gates.
3. Reject unsupported findings; Critical requires confidence >= 0.90 and two
   independent measured direct sources.
4. Defer findings attached to unresolved contradictions or `not_measured` data.
5. Downgrade Medium/Low findings supported only by partial evidence.
6. Uphold findings that satisfy the contract without contradiction.
7. Keep opposing assertions explicit. Never choose a winner without new evidence.
8. Group upheld/downgraded actions by stable root cause and retain one primary
   action while preserving all related finding IDs.

## Commands

```bash
python scripts/seo_refuter.py pre-refuter.json --json
python scripts/seo_orchestrate.py multi-specialist.json --json
```

Use `seo_refuter.py` for a standalone decision pass. Use `seo_orchestrate.py`
for routing, synthesis, root-cause grouping, and coverage-aware scoring.

## Output rules

- Emit `uphold`, `downgrade`, `reject`, or `defer` for every subject.
- Include original/final severity, evidence IDs, deterministic decision ID, and
  at least one reason.
- Never turn missing measurement into a score of zero.
- Mark the health score `provisional` below full weighted coverage and suppress
  it entirely below the configured minimum coverage.
- Preserve limitations, provider coverage, rejected candidates, contradictions,
  and suppressed action IDs in the final traceable report.

Contract reference: `contracts/AGENT-OUTPUT.md` and
`contracts/refuter-decision.schema.json` at the plugin root.
