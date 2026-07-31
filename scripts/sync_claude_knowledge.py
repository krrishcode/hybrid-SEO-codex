#!/usr/bin/env python3
"""Synchronize reviewed Claude SEO knowledge into Hybrid Codex SEO skills.

The Claude snapshot supplies domain knowledge. Hybrid-only acquisition, cache,
evidence, refutation, and deterministic runner instructions are added as an
execution overlay. Explicit primary-source corrections override either project.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "upstream.lock.json"
MANIFEST_PATH = ROOT / "planning" / "knowledge-sync.json"
SYNCED_ON = "2026-07-31"

SKILL_PATHS = (
    "skills/seo-content/SKILL.md",
    "skills/seo-geo/SKILL.md",
    "skills/seo-technical/SKILL.md",
    "skills/seo-schema/SKILL.md",
    "skills/seo-local/SKILL.md",
    "skills/seo-hreflang/SKILL.md",
    "skills/seo-programmatic/SKILL.md",
    "skills/seo-ecommerce/SKILL.md",
)

REFERENCE_PATHS = (
    "skills/seo-geo/references/google-ai-optimization-guide.md",
    "skills/seo-geo/references/llmstxt-evidence.md",
    "skills/seo-technical/references/agent-friendly-pages.md",
    "skills/seo-schema/references/deprecated-types-2024-2026.md",
    "skills/seo-hreflang/references/content-parity.md",
    "skills/seo-hreflang/references/cultural-profiles.md",
    "skills/seo-hreflang/references/locale-formats.md",
    "skills/seo-hreflang/references/machine-translation-qa.md",
    "skills/seo-ecommerce/references/marketplace-endpoints.md",
    "skills/seo-ecommerce/references/ucp-universal-commerce-protocol.md",
)

SHARED_CACHE = textwrap.dedent(
    """
    ## Shared Data Cache

    **Step 0 -- Check shared data cache:**

    Before gathering, check `.seo-cache/` for reusable context from related SEO skills.
    Reference: `../seo/references/shared-data-cache.md` for schemas and dependency map.

    Check these cache files when present:
    - `.seo-cache/site-meta.json` for domain, business type, industry, and crawl context
    - `.seo-cache/audit-scores.json` for prior full-audit priorities
    - `.seo-cache/pages/{url-slug}/page-analysis.json` for page-level context when a URL is provided

    - If found: parse and use clearly valid fields (note "Using cached [X] from [date]")
    - If missing, corrupt, or irrelevant: continue with fresh evidence
    - If the user says "refresh" or "re-run": ignore cache reads and overwrite on write
    """
).strip()

WRITE_CACHE = textwrap.dedent(
    """
    ## Write to shared data cache

    After completing all work, write a concise JSON summary to `.seo-cache/` when the workflow produced durable findings.
    Use the schemas and naming rules in `../seo/references/shared-data-cache.md`; include at least `cache_type`, `analyzed_at`, source URL/domain, key findings, issues, recommendations, and tool limitations. Add `.seo-cache/` to `.gitignore` if it is missing.
    """
).strip()

OVERLAYS = {
    "skills/seo-content/SKILL.md": """
## Hybrid execution overlay

Use `scripts/content_quality.py`, `scripts/content_humanize.py`, and
`scripts/content_verify.py` with `--json`. These are advisory quality signals,
not AI-authorship or factual-truth verdicts. Acquire URLs through Phase-1 safety,
preserve Phase-2 evidence IDs, and pass disputed claims to the refuter.
""",
    "skills/seo-geo/SKILL.md": """
## Hybrid execution overlay

Use `scripts/agent_ux_check.py <url> --json` when browser-agent usability is in
scope. DOM and accessibility-tree results measure operability only; they do not
prove ranking or citation effects. Preserve contradictions between community
GEO claims and primary Google guidance, with the primary source taking priority.
""",
    "skills/seo-technical/SKILL.md": """
## Hybrid execution overlay

Run `preload_check.py`, `lcp_subparts.py`, `agent_ux_check.py`, and
`parasite_risk.py` with `--json` when relevant. `indexnow_submit.py` changes
external indexing state, so use it only when explicitly requested. Keep all URL
acquisition behind Phase-1 safety, normalize durable output with
`specialist_evidence.py`, and treat agent UX as measured operability rather than
a presumed ranking factor.
""",
    "skills/seo-schema/SKILL.md": """
## Hybrid execution overlay

Use `scripts/schema_generate.py` for generated JSON-LD and
`scripts/schema_ecommerce_validate.py --json` for commerce markup. Read
`references/deprecated-types-2024-2026.md` before recommending a Google rich
result. Distinguish schema.org vocabulary validity from Google Search feature
eligibility and defer to current Google documentation when sources conflict.
""",
    "skills/seo-local/SKILL.md": """
## Hybrid execution overlay

Before recommending GBP features, run
`python scripts/gbp_deprecation_lint.py <artifact> --json`. Do not recommend
retired GBP chat. Wrap durable results with `specialist_evidence.py` and qualify
regional availability or third-party local-ranking statistics.
""",
    "skills/seo-hreflang/SKILL.md": """
## Hybrid execution overlay

For translated content, load `references/machine-translation-qa.md` and run
`scripts/content_quality.py --json` on accessible language copies. Treat
machine-translation indicators as review prompts, not automatic quality verdicts.
""",
    "skills/seo-programmatic/SKILL.md": """
## Hybrid execution overlay

Preserve evidence for template uniqueness, indexability, canonicals, facets, and
pagination separately. Apply `noindex` or canonical consolidation only to true
duplicates or low-value filtered combinations, never to every paginated URL by
default. Missing crawl/index data is `not_measured`, not zero.
""",
    "skills/seo-ecommerce/SKILL.md": """
## Hybrid execution overlay

Use `scripts/schema_ecommerce_validate.py --json`, `scripts/ucp_check.py --json`,
and `scripts/iptc_ai_label.py --json` where relevant. UCP is an emerging commerce
interoperability opportunity, not a ranking factor or mandatory audit failure.
Wrap saved results with `specialist_evidence.py` and distinguish product snippets,
merchant listings, Merchant Center feeds, and Merchant API requirements.
""",
}

REFERENCE_APPENDICES = {
    "skills/seo-technical/references/agent-friendly-pages.md": """
## Hybrid executable audit

Run `python scripts/agent_ux_check.py https://example.com --json`. The guarded
renderer reports DOM and accessibility-tree coverage separately. If rendering or
the tree is unavailable, record that portion as `not_measured`; never award a
perfect score from missing data.
""",
    "skills/seo-ecommerce/references/ucp-universal-commerce-protocol.md": """
## Hybrid executable audit

Run `python scripts/ucp_check.py https://store.example.com --json`, adding
`--probe-endpoints` only when network probes are in scope. Preserve the profile
version, source URL, Phase-1 acquisition limitations, and Phase-2 evidence ID.
""",
}


def sha256_text(value: str) -> str:
    canonical = value.replace("\r\n", "\n").replace("\r", "\n").rstrip() + "\n"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def source_text(commit: str, relative: str) -> str:
    result = subprocess.run(
        ["git", "show", f"{commit}:{relative}"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Claude source unavailable for {relative}; fetch commit {commit}: "
            f"{result.stderr.strip()}"
        )
    return result.stdout.replace("\r\n", "\n").replace("\r", "\n")


def insert_after_title(content: str, addition: str) -> str:
    lines = content.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("# "):
            block = addition.strip().splitlines()
            return "\n".join(lines[: index + 1] + [""] + block + [""] + lines[index + 1 :]) + "\n"
    raise RuntimeError("SKILL.md has no H1 title")


def transform(relative: str, source: str, commit: str, version: str) -> str:
    content = source.replace("user-invocable: true", "user-invokable: true")
    content = content.replace("claude-seo run ", "python scripts/")
    content = content.replace("Every claude-seo audit", "Every Hybrid Codex SEO audit")
    content = content.replace("How claude-seo treats", "How Hybrid Codex SEO treats")
    content = content.replace("claude-seo's scores", "Hybrid Codex SEO's scores")
    content = content.replace("claude-seo reports", "Hybrid Codex SEO reports")
    content = content.replace("claude-seo report", "Hybrid Codex SEO report")
    content = content.replace("claude-seo produces", "Hybrid Codex SEO produces")
    content = content.replace("claude-seo defers", "Hybrid Codex SEO defers")
    content = content.replace("What claude-seo audits", "What Hybrid Codex SEO audits")

    if relative in SKILL_PATHS:
        provenance = textwrap.dedent(
            f"""
            > **Knowledge baseline:** Claude SEO `{version}` at `{commit[:12]}`.
            > Current primary-source documentation overrides this snapshot when a
            > contradiction is found. The Hybrid sections control execution,
            > evidence, caching, and reporting; they do not weaken the knowledge rules.
            """
        ).strip()
        overlay = textwrap.dedent(OVERLAYS[relative]).strip()
        content = insert_after_title(content, f"{provenance}\n\n{overlay}\n\n{SHARED_CACHE}")
        content = content.rstrip() + "\n\n" + WRITE_CACHE + "\n"

    # Primary-source correction to the reviewed Claude snapshot. Google's
    # 2025-11-05 changelog removed the Book Actions deprecation banner because
    # a Google Search feature still consumes the feed.
    if relative == "skills/seo-schema/SKILL.md":
        content = content.replace(
            "- **Book Actions**: Deprecated/removed from Google rich results; do not recommend it for SERP features.",
            "- **Book Actions**: Still supported through Google's feed-based Book Actions feature. Do not flag as deprecated; verify provider eligibility and the current feed specification.",
        )

    appendix = REFERENCE_APPENDICES.get(relative)
    if appendix:
        content = content.rstrip() + "\n\n" + textwrap.dedent(appendix).strip() + "\n"
    return content.rstrip() + "\n"


def load_lock() -> tuple[str, str]:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    claude = lock["repositories"]["claude"]
    return claude["commit"], claude["version"]


def build_records(
    commit: str, version: str, *, write: bool
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    records: list[dict[str, Any]] = []
    rendered: dict[str, str] = {}
    for relative in (*SKILL_PATHS, *REFERENCE_PATHS):
        raw = source_text(commit, relative)
        local = transform(relative, raw, commit, version)
        rendered[relative] = local
        path = ROOT / relative
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(local, encoding="utf-8", newline="\n")
        records.append(
            {
                "path": relative,
                "source_sha256": sha256_text(raw),
                "local_sha256": sha256_text(local),
                "mode": "claude-knowledge-with-hybrid-execution-overlay"
                if relative in SKILL_PATHS
                else "claude-reference-with-codex-command-adaptation",
            }
        )
    return records, rendered


def rendered_sync() -> tuple[dict[str, Any], dict[str, str]]:
    commit, version = load_lock()
    records, rendered = build_records(commit, version, write=False)
    manifest = {
        "schema_version": "1.0",
        "synced_on": SYNCED_ON,
        "source": {
            "repository": "https://github.com/AgriciDaniel/claude-seo.git",
            "commit": commit,
            "version": version,
        },
        "policy": {
            "knowledge_baseline": "claude-seo",
            "execution_engine": "hybrid-codex-seo",
            "primary_source_override": True,
            "automatic_upstream_merge": False,
        },
        "domains": [Path(path).parent.name for path in SKILL_PATHS],
        "files": records,
    }
    return manifest, rendered


def apply_sync() -> dict[str, Any]:
    manifest, rendered = rendered_sync()
    for relative, local in rendered.items():
        path = ROOT / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(local, encoding="utf-8", newline="\n")
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return {
        "status": "PASS",
        "mode": "apply",
        "files": len(rendered),
        "source": manifest["source"],
    }


def check_sync() -> dict[str, Any]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    errors: list[str] = []
    for record in manifest.get("files", []):
        path = ROOT / record["path"]
        if not path.is_file():
            errors.append(f"missing synced knowledge file: {record['path']}")
            continue
        actual = sha256_text(path.read_text(encoding="utf-8"))
        if actual != record["local_sha256"]:
            errors.append(f"knowledge drift: {record['path']}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "mode": "check",
        "files": len(manifest.get("files", [])),
        "source": manifest.get("source"),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--apply", action="store_true", help="synchronize from the locked Claude commit")
    action.add_argument("--check", action="store_true", help="verify checked-in synchronized knowledge hashes")
    action.add_argument("--render", action="store_true", help="emit generated files without writing")
    parser.add_argument(
        "--path",
        choices=(*SKILL_PATHS, *REFERENCE_PATHS),
        help="with --render, emit only one generated file",
    )
    parser.add_argument("--json", action="store_true", help="emit structured JSON")
    args = parser.parse_args()
    try:
        if args.apply:
            result = apply_sync()
        elif args.render:
            manifest, rendered = rendered_sync()
            if args.path:
                rendered = {args.path: rendered[args.path]}
            result = {
                "status": "PASS",
                "mode": "render",
                "manifest": manifest,
                "rendered": rendered,
            }
        else:
            result = check_sync()
    except (OSError, KeyError, json.JSONDecodeError, RuntimeError) as exc:
        result = {"status": "FAIL", "errors": [str(exc)]}
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else result["status"])
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
