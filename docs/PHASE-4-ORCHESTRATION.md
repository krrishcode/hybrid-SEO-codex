# Phase 4: Orchestration and adversarial synthesis

Status: implementation complete locally on 2026-07-31.

Phase 4 converts contract-bound specialist outputs into one deterministic,
traceable report. It adds no provider adapters and performs no network access.

## Pipeline

```text
TOML specialists
  -> specialist-output.schema.json
  -> evidence normalization and exact deduplication
  -> contradiction detection
  -> independent seo-refuter decisions
  -> root-cause action grouping
  -> coverage-aware health score
  -> audit-report.schema.json
```

## Shared specialist boundary

All 26 TOML agents declare `PHASE4_SHARED_CONTRACT_V1`. During full audits they
must emit:

- Phase-2-compatible evidence with local keys and measurement states;
- findings with evidence keys, confidence, severity, assertion, and root cause;
- numeric category scores backed by evidence keys;
- explicit limitations.

The schema rejects scores without evidence. Missing providers remain
`not_measured`; they are never represented as zero.

## Evidence-aware routing

`planning/phase4-routes.json` maps context conditions and evidence types to
specialists. A route is:

- `selected` when its condition applies and usable evidence exists;
- `deferred` when applicable evidence is not measured;
- `skipped` when its business/feature condition does not apply.

The `seo-refuter` route is always selected after synthesis.

## Independent refuter

`scripts/seo_refuter.py` produces one deterministic decision per finding or
rejected candidate:

- `uphold`: evidence and confidence gates pass;
- `downgrade`: only partial evidence supports a Medium/Low finding;
- `reject`: the contract or severity gate fails;
- `defer`: evidence is not measured or a contradiction is unresolved.

Critical findings require confidence at least 0.90 and two independent measured
direct sources. The fixture deliberately includes an unsupported Critical
candidate; it is rejected and retained in the audit trace rather than published
as a finding.

## Root-cause synthesis

Phase 2 exact-deduplication merges identical rule/category/target/assertion
candidates. Phase 4 then groups distinct upheld findings by target and stable
root cause. One finding becomes the primary action; related action IDs remain in
`suppressed_action_finding_ids` so traceability is not lost.

Contradictory assertions are never silently merged. They stay in the report with
`status: unresolved`, and the refuter defers every attached finding.

## Coverage-aware scoring

Category weights remain:

| Category | Weight |
|---|---:|
| Technical | 22 |
| Content | 23 |
| On-page | 20 |
| Schema | 10 |
| Performance | 10 |
| GEO | 10 |
| Images | 5 |

Measured categories receive full coverage weight; partial-only categories
receive half. Missing and contested categories receive no weight but are not
assigned a numeric zero. Below 60% weighted coverage the health score is null.
Between 60% and 99% it is `provisional`; only 100% is `final`.

## Fixture result

`tests/fixtures/phase4/multi-specialist-audit.json` produces:

- 8 normalized evidence records;
- 7 published findings;
- 1 rejected unsupported Critical candidate;
- 1 unresolved contradiction;
- 8 refuter decisions;
- 5 root-cause groups and 4 primary actions;
- provisional health score 81.85 at 68% weighted measurement coverage.

## Commands

```bash
python scripts/seo_orchestrate.py tests/fixtures/phase4/multi-specialist-audit.json --json
python scripts/verify_phase4.py --json
python -m pytest -q
```

Phase 5 provider adapters, readiness ordering, credentials, and Unlighthouse are
deliberately excluded.
