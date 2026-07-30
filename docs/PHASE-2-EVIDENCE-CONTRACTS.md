# Phase 2 — Evidence and Finding Contracts

Implementation status: complete locally after the Phase-2 verifier and zero-skip
test gates pass. Remote Ubuntu, Windows and macOS CI remains a release gate until
the branch is pushed and the configured workflow executes.

## Purpose

Phase 2 separates acquisition from interpretation. Phase-1 tools may access the
network and capture raw material. Phase-2 tools only consume saved payloads and
produce deterministic, replayable analyzer inputs and findings.

## Normalized evidence

Every record has an `ev_<sha256>` identity derived from canonical JSON over its
type, measurement state, source, normalized target and payload digest. Object
key order, equivalent Unicode composition and integral float representation do
not change identity. Capture timestamps remain metadata and do not change an
evidence ID.

Supported states are:

- `measured`: complete captured payload
- `partial`: captured payload with declared limitations
- `failed`: attempted measurement with an explicit failure reason
- `not_measured`: unavailable provider or capability with an explicit reason

`not_measured` requires a null payload. It can never be converted into zero
clicks, zero backlinks, a passing score or another fabricated measurement.

## Structured findings and gates

Findings contain stable IDs, rule/category identifiers, normalized targets,
typed assertions, severity, numeric confidence, evidence IDs and status.
Severity fails closed when its support is insufficient:

| Severity | Minimum support |
|---|---|
| Critical | Confidence 0.90 and two independent measured direct sources |
| High | Confidence 0.75 and one measured direct source |
| Medium | Confidence 0.50 and measured or partial evidence |
| Low | Confidence 0.25 and measured or partial evidence |
| Info | Coverage/non-actionable evidence, including `not_measured` |

Provider-status evidence alone cannot support an actionable issue.

## Deduplication and contradictions

Duplicate candidates share a fingerprint derived from rule, category, target
and assertion. Their evidence IDs merge in sorted order, while severity and
confidence are revalidated after merging.

Opposing values for the same target, assertion subject and predicate are not
silently resolved. They produce a deterministic `contradiction_<sha256>` record,
mark involved findings as `contradicted`, and remain `unresolved`. Resolution is
reserved for the Phase-4 independent refuter pass.

## Offline replay

The fixture at `tests/fixtures/phase2/captured-homepage.json` includes raw HTTP,
rendered DOM and an unavailable Search Console provider. Replaying it twice
produces identical normalized analyzer input, finding IDs, contradiction IDs
and bundle ID without importing a network client or opening a socket.

```bash
python scripts/replay_evidence.py tests/fixtures/phase2/captured-homepage.json --json
python scripts/verify_phase2.py --json
```

## Phase boundary

Phase 2 does not add specialist capabilities, refuter logic, provider adapters,
health scoring or report orchestration. Those remain owned by Phases 3–6.

## Local verification result

- Phase-2 verifier: **PASS**
- Focused Phase-0/1/2 contracts: **31 passed, 0 skipped**
- Complete repository suite: **235 passed, 0 skipped**
- Draft 2020-12 schema and replay-bundle validation: **PASS**
- Runner help checks: **60/60 passed**
- Compile targets: **61/61 passed**
- Offline replay: identical analyzer-input hash, finding IDs and bundle ID

The configured remote Ubuntu/Windows/macOS matrix remains pending until the
branch is pushed. Local Phase-2 implementation does not represent that remote
release gate as completed.
