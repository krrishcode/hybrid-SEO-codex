# Command Reference

Codex SEO works best from natural-language prompts, but command-style prompts are supported.

## Common Workflows

| Prompt | Purpose |
|---|---|
| `/seo audit <url>` | Full SEO audit with specialist routing |
| `/seo page <url>` | Deep single-page analysis |
| `/seo technical <url>` | Crawlability, indexability, CWV, JavaScript, security |
| `/seo content <url>` | E-E-A-T, helpfulness, readability, AI citation readiness |
| `/seo content-brief <keyword or url>` | Evidence-aware content brief or improvement outline |
| `/seo orchestrate <fixture.json>` | Evidence-aware synthesis, refutation, and health scoring |
| `/seo schema <url>` | Structured data detection, validation, generation |
| `/seo images <url>` | Alt text, image weight, metadata, SERP image opportunities |
| `/seo sitemap <url>` | XML sitemap discovery, coverage, generation guidance |
| `/seo geo <url>` | AI search/GEO readiness, crawler access, citability |
| `/seo performance <url>` | Core Web Vitals and Lighthouse-oriented performance |
| `/seo visual <url>` | Screenshot, mobile, above-the-fold, CTA visibility |
| `/seo plan <business-type>` | Strategic SEO roadmap |
| `/seo programmatic <url>` | Programmatic SEO risk and scale planning |
| `/seo competitor-pages <url>` | Comparison/alternative page opportunities |
| `/seo hreflang <url>` | International SEO and content parity |
| `/seo local <url>` | Local SEO, NAP, GBP signals, citations, reviews |
| `/seo maps <command>` | Maps/geo-grid intelligence when integrations exist |
| `/seo google setup` | Google API credential setup guidance |
| `/seo backlinks <url>` | Backlink profile summary and data-source detection |
| `/seo cluster <keyword>` | SERP-based topic clustering |
| `/seo sxo <url>` | Search Experience Optimization |
| `/seo drift baseline <url>` | Capture SEO baseline |
| `/seo drift compare <url>` | Compare against baseline |
| `/seo ecommerce <url>` | Product/e-commerce SEO |
| `/seo flow <stage>` | FLOW framework prompt workflow |
| `/seo dataforseo <command>` | Live DataForSEO data when MCP is configured |
| `/seo firecrawl <command>` | Site crawling when Firecrawl MCP is configured |
| `/seo image-gen <use-case>` | SEO image asset generation when MCP is configured |
| `/seo providers [capability]` | Provider readiness and deterministic fallback selection |
| `/seo ahrefs <command>` | Ahrefs API v3 evidence when its runtime adapter is ready |
| `/seo bing <command>` | Bing Webmaster verified-site data and IndexNow |
| `/seo seranking <command>` | SE Ranking REST/MCP evidence when ready |
| `/seo profound <command>` | Profound AI-visibility report evidence when ready |
| `/seo unlighthouse <url>` | Bounded site-wide Lighthouse lab audit |

## Headless Examples

```bash
python scripts/run_skill_workflow.py --skill seo-technical https://example.com --json
python scripts/run_skill_workflow.py --skill seo-google https://example.com --json
python scripts/run_api_smoke_suite.py https://example.com --skill seo-drift --json
python scripts/provider_registry.py --capability backlinks.metrics --json
python scripts/unlighthouse_run.py https://example.com --max-routes 50 --json
python scripts/run_headless_audit.py https://example.com --max-pages 200 --json
python scripts/report_artifacts.py audit.json --output-dir output/audit --json
python scripts/report_artifacts.py --verify-only output/audit --json
```

Wrappers write artifacts to `output/` and cache summaries to `.seo-cache/`.
Production crawl/report limits are defined in
`planning/performance-budgets.json`; requests above a hard maximum fail instead
of silently expanding work.
