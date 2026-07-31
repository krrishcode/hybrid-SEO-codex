from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sync_claude_knowledge  # noqa: E402


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_locked_claude_knowledge_manifest_has_no_drift() -> None:
    result = sync_claude_knowledge.check_sync()
    assert result["status"] == "PASS", result["errors"]
    assert result["files"] == 18
    assert result["source"]["version"] == "2.2.4"
    assert result["source"]["commit"] == "09d37c7b66ed3ca9c6efbdb765a805a6c76a8f01"


def test_content_knowledge_uses_current_eeat_and_ai_guidance() -> None:
    content = read("skills/seo-content/SKILL.md")
    assert "Who / How / Why" in content
    assert "Trust is most important" in content
    assert "Trustworthiness | XX/30" in content
    assert "Trustworthiness | XX/25" not in content
    assert "low-quality, scaled, copied, or AI-generated main content patterns" in content
    assert "formally assess whether content appears AI-generated" not in content


def test_geo_knowledge_rejects_llms_txt_as_google_visibility_lever() -> None:
    geo = read("skills/seo-geo/SKILL.md")
    evidence = read("skills/seo-geo/references/llmstxt-evidence.md")
    guide = read("skills/seo-geo/references/google-ai-optimization-guide.md")
    assert "generative AI search is **still SEO**" in guide
    assert "AEO and GEO are rebranded labels" in guide
    assert "Google Search ignores it" in evidence
    assert "optional: ignored by Google Search" in geo
    assert "1. Create `/llms.txt` file\n" not in geo
    assert "assigns no citation-ranking weight" in geo


def test_technical_and_schema_knowledge_use_current_primary_rules() -> None:
    technical = read("skills/seo-technical/SKILL.md")
    schema = read("skills/seo-schema/SKILL.md")
    assert "first **2MB of HTML**" in technical
    assert "first **64MB of a PDF**" in technical
    assert "Lighthouse is a lab tool that never reported FID" in technical
    assert "User-triggered fetchers ignore robots.txt by design" in technical
    assert "FAQ rich results for ALL sites" in schema
    assert "Supported for Dataset Search only" in schema
    assert "Practice Problem" in schema and "removed 2026-01-06" in schema
    assert "Book Actions**: Still supported" in schema
    assert "Book Actions**: Deprecated/removed" not in schema


def test_hreflang_and_programmatic_rules_are_context_aware() -> None:
    hreflang = read("skills/seo-hreflang/SKILL.md")
    programmatic = read("skills/seo-programmatic/SKILL.md")
    assert "Recommended when a selector/fallback URL exists" in hreflang
    assert "optional ISO 15924 script subtag" in hreflang
    assert "country code alone is invalid" in hreflang
    assert "50,000 URLs or 50MB uncompressed" in hreflang
    assert "use self-canonical paginated pages when content differs" in programmatic
    assert "true duplicates or low-value filtered views" in programmatic
    assert "Noindex paginated results beyond page 1" not in programmatic


def test_ecommerce_rules_separate_required_and_recommended_properties() -> None:
    ecommerce = read("skills/seo-ecommerce/SKILL.md")
    assert "Confirmed Required Properties (Google Merchant)" in ecommerce
    assert "Confirmed required fields are `name`, `image`, and `offers`" in ecommerce
    assert "`description`, `brand`, `offers.seller` -- recommended context fields" in ecommerce
    assert "Merchant API" in ecommerce
    assert "NOT Merchant Center feed validation" in ecommerce


def test_synced_skills_remain_progressively_disclosed() -> None:
    manifest = json.loads((ROOT / "planning" / "knowledge-sync.json").read_text(encoding="utf-8"))
    skill_paths = [record["path"] for record in manifest["files"] if record["path"].endswith("SKILL.md")]
    assert len(skill_paths) == 8
    for relative in skill_paths:
        content = read(relative)
        assert len(content.splitlines()) <= 500, relative
        assert "Knowledge baseline:" in content
        assert "Hybrid execution overlay" in content
        assert "Shared Data Cache" in content
