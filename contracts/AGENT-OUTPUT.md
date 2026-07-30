# Phase-4 shared specialist contract

All TOML SEO specialists use `specialist-output.schema.json` during full-audit
delegation. Human-readable answers remain allowed for narrow user requests.

Contract rules:

1. Emit `schema_version: "1.0"`, specialist state, target, categories, evidence,
   finding candidates, category scores, and limitations.
2. Give every evidence item a local key and a Phase-2 evidence type/state/source.
3. Give every finding an evidence-key list and stable kebab/dot `root_cause`.
4. Never emit High/Critical findings from unavailable providers. Critical needs
   two independent measured direct sources and confidence at least 0.90.
5. Attach evidence keys to every numeric category score. Missing measurements
   remain absent or `not_measured`; never substitute zero.
6. Do not resolve contradictions inside a specialist. Phase-4 synthesis keeps
   opposing assertions explicit for the independent refuter.

The orchestrator namespaces local evidence keys by specialist, normalizes them
through Phase 2, and validates the final report against `audit-report.schema.json`.
