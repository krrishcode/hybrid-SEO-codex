# Evidence and orchestration contracts

These JSON Schemas define the normalized boundary between acquisition,
specialist analysis and later orchestration.

- `evidence.schema.json` describes one immutable evidence record.
- `finding.schema.json` describes one evidence-gated structured finding.
- `contradiction.schema.json` keeps conflicts explicit and unresolved.
- `replay-bundle.schema.json` describes a deterministic offline replay result.
- `specialist-output.schema.json` is the shared Phase-4 TOML agent boundary.
- `refuter-decision.schema.json` records independent uphold/downgrade/reject/defer decisions.
- `audit-report.schema.json` describes the final traceable, coverage-aware report.
- `provider-status.schema.json` describes Phase-5 provider readiness without credentials.
- `AGENT-OUTPUT.md` gives the concise full-audit emission rules.

Runtime validation and identity rules live in `scripts/evidence_contracts.py`.
IDs use SHA-256 over UTF-8 canonical JSON: Unicode NFC, sorted object keys,
compact separators, finite normalized numbers and preserved array order.

Capture timestamps are metadata and do not participate in `evidence_id`.
Payload content, source, target, evidence type and measurement state do.
Missing or unavailable providers must emit `state: "not_measured"`; they must
never be converted to numeric zero or used to support an actionable finding.
Phase-5 readiness maps `ready`, `partial`, `unavailable`, and `failed` to
`measured`, `partial`, `not_measured`, and `failed` evidence states respectively.
