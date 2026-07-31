# Phase 7 - Benchmarks, Release and Maintenance

Status: implementation complete locally on 2026-07-31.

## Cross-platform release integrity

The signed release manifest uses `sha256-canonical-text-lf-v1`. UTF-8 text is
normalized to LF before its digest and byte count are calculated, so Windows,
macOS, and Linux checkouts verify the same payload. Files containing NUL bytes
or invalid UTF-8 remain binary and are verified byte-for-byte.

## Golden benchmark gate

`scripts/benchmark_suite.py` executes three network-free golden fixtures three
times each. Thresholds are stored in `planning/benchmark-suite.json`; a release
cannot lower them silently because the Phase-7 verifier checks the exact values.

Current result:

| Metric | Threshold | Result |
|---|---:|---:|
| Precision | 1.0 minimum | 1.0 |
| Recall | 1.0 minimum | 1.0 |
| False-positive rate | 0.0 maximum | 0.0 |
| Expectation coverage | 1.0 minimum | 1.0 |
| Reproducibility | 1.0 minimum | 1.0 |

These are corpus metrics, not an open-web accuracy estimate.

## Upstream maintenance

`scripts/upstream_lag.py` compares both locked commits with local refs offline or
with GitHub heads using read-only `git ls-remote`. Any changed commit requires
review; no automatic merge is allowed. The scheduled workflow runs every Monday.

```bash
python scripts/upstream_lag.py --refresh --fail-on-lag --json
```

When lag is detected:

1. inspect changed paths and release notes;
2. map each candidate to an owning capability and phase;
3. port selectively and preserve Codex interfaces;
4. rerun benchmarks, full tests and Phase 0-7 verifiers;
5. update `upstream.lock.json` only after review;
6. regenerate and sign the release manifest.

## Claude knowledge synchronization

Eight SEO knowledge domains use Claude SEO `2.2.4` at the locked commit as
their baseline. Hybrid-specific instructions are limited to Codex execution,
safe acquisition, caching, evidence, refutation, and output contracts. Current
primary-source documentation overrides either repository when they conflict.

```bash
python scripts/sync_claude_knowledge.py --check --json
```

Maintainers with the locked Claude Git object available can run `--apply`,
review the diff and primary sources, then rerun the complete release gates.
Automatic upstream merging remains prohibited.

## Signed release process

Phase 7 uses Ed25519. The private key must remain outside the repository. The
checked-in PEM contains only the public key; `planning/release-manifest.json`
contains the signature, public-key bytes, locked inputs, benchmark digest and
SHA-256 for every release file.

```bash
python scripts/release_integrity.py verify --json
python scripts/benchmark_suite.py --json
python scripts/sync_claude_knowledge.py --check --json
python scripts/verify_phase7.py --json
```

For a future release, create or retrieve the maintainer-controlled private key,
write the public key first, finish all release edits, then build/sign once:

```bash
python scripts/release_integrity.py build \
  --release-id hybrid-codex-seo-<version> \
  --created-on YYYY-MM-DD \
  --private-key /secure/path/release-private.pem \
  --public-key planning/release-public-key.pem \
  --output planning/release-manifest.json --json
```

## Rollback instructions

Installed runtime rollback:

```bash
python ~/.codex/skills/seo/scripts/install_manager.py rollback \
  --codex-root ~/.codex --json
```

If the install was fresh and has no backup:

```bash
python ~/.codex/skills/seo/scripts/install_manager.py uninstall \
  --codex-root ~/.codex --json
```

Release rollback:

1. stop distribution of the affected artifact;
2. verify the previous release manifest and signature;
3. reinstall the previous signed tag using the normal installer;
4. run installed integrity and provider-registry smoke checks;
5. document the incident in `planning/known-defects.json`;
6. issue a new signed release rather than rewriting an existing tag.

## Defect exit gate

`planning/known-defects.json` records every known defect carried through the
phases. Current open Critical defects: 0. Current open High defects: 0. No
Critical/High waivers are active.
