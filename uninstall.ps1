# Codex SEO Uninstaller for Windows

$ErrorActionPreference = "Stop"

$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$skillsRoot = Join-Path $codexRoot "skills"
$agentDir = Join-Path $codexRoot "agents"

$skillNames = @(
    "seo",
    "seo-audit",
    "seo-backlinks",
    "seo-cluster",
    "seo-competitor-pages",
    "seo-content",
    "seo-content-brief",
    "seo-dataforseo",
    "seo-drift",
    "seo-ecommerce",
    "seo-flow",
    "seo-firecrawl",
    "seo-geo",
    "seo-google",
    "seo-hreflang",
    "seo-image-gen",
    "seo-images",
    "seo-local",
    "seo-maps",
    "seo-page",
    "seo-performance",
    "seo-plan",
    "seo-programmatic",
    "seo-refuter",
    "seo-schema",
    "seo-sitemap",
    "seo-sxo",
    "seo-technical",
    "seo-visual"
)

$agentNames = @(
    "seo-backlinks",
    "seo-cluster",
    "seo-competitor-pages",
    "seo-content",
    "seo-content-brief",
    "seo-dataforseo",
    "seo-drift",
    "seo-ecommerce",
    "seo-flow",
    "seo-firecrawl",
    "seo-geo",
    "seo-google",
    "seo-hreflang",
    "seo-image-gen",
    "seo-images",
    "seo-local",
    "seo-maps",
    "seo-performance",
    "seo-plan",
    "seo-programmatic",
    "seo-refuter",
    "seo-schema",
    "seo-sitemap",
    "seo-sxo",
    "seo-technical",
    "seo-visual"
)

Write-Host "[INFO] Uninstalling Codex SEO..." -ForegroundColor Yellow

$manager = Join-Path $skillsRoot "seo\scripts\install_manager.py"
$manifest = Join-Path $codexRoot ".codex-seo\install-manifest.json"
if ((Test-Path $manager) -and (Test-Path $manifest)) {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $python) {
        throw "Python 3 is required for a manifest-safe uninstall."
    }
    & $python.Source $manager uninstall --codex-root $codexRoot --json
    if ($LASTEXITCODE -ne 0) {
        throw "Manifest-safe uninstall failed."
    }
    Write-Host "[OK] Codex SEO uninstalled; user-owned files and rollback backups were preserved." -ForegroundColor Green
    exit 0
}

Write-Host "[WARN] Legacy install detected; removing only the historical fixed target list." -ForegroundColor Yellow
foreach ($skill in $skillNames) {
    $path = Join-Path $skillsRoot $skill
    if (Test-Path $path) {
        Remove-Item -Path $path -Recurse -Force
    }
}

foreach ($agent in $agentNames) {
    foreach ($extension in @(".toml", ".md")) {
        $path = Join-Path $agentDir "$agent$extension"
        if (Test-Path $path) {
            Remove-Item -Path $path -Force
        }
    }
}

Write-Host "[OK] Codex SEO uninstalled." -ForegroundColor Green
