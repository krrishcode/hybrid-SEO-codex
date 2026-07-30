# Codex SEO Installer for Windows
# PowerShell installation script

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Codex SEO - Installer" -ForegroundColor Cyan
Write-Host "  Codex Skill Suite" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

function Resolve-Python {
    $pythonCmd = Get-Command -Name python -ErrorAction SilentlyContinue
    if ($null -ne $pythonCmd) {
        return @{ Exe = "python"; Args = @() }
    }

    $pyCmd = Get-Command -Name py -ErrorAction SilentlyContinue
    if ($null -ne $pyCmd) {
        return @{ Exe = "py"; Args = @("-3") }
    }

    return $null
}

function Invoke-External {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [Parameter(Mandatory = $true)][string[]]$Args,
        [switch]$Quiet
    )

    $stdoutPath = [System.IO.Path]::GetTempFileName()
    $stderrPath = [System.IO.Path]::GetTempFileName()
    try {
        $process = Start-Process `
            -FilePath $Exe `
            -ArgumentList $Args `
            -NoNewWindow `
            -Wait `
            -PassThru `
            -RedirectStandardOutput $stdoutPath `
            -RedirectStandardError $stderrPath

        $stdout = if (Test-Path $stdoutPath) { Get-Content -Path $stdoutPath -Raw } else { "" }
        $stderr = if (Test-Path $stderrPath) { Get-Content -Path $stderrPath -Raw } else { "" }
        $combined = @($stdout, $stderr) -join ""
        $output = if ([string]::IsNullOrWhiteSpace($combined)) { @() } else { $combined -split "`r?`n" }
        $exitCode = $process.ExitCode
    } finally {
        Remove-Item -Force $stdoutPath, $stderrPath -ErrorAction SilentlyContinue
    }

    if (-not $Quiet -and $null -ne $output -and $output.Count -gt 0) {
        $output | ForEach-Object { Write-Host $_ }
    }

    return @{ ExitCode = $exitCode; Output = $output }
}

function Test-Truthy {
    param([string]$Value)

    if ([string]::IsNullOrWhiteSpace($Value)) {
        return $false
    }

    return @("1", "true", "yes", "on") -contains $Value.Trim().ToLowerInvariant()
}

function Get-JsonObjectText {
    param([string[]]$Output)

    $text = ($Output -join "`n").Trim()
    if ([string]::IsNullOrWhiteSpace($text)) {
        return ""
    }

    $start = $text.IndexOf("{")
    $end = $text.LastIndexOf("}")
    if ($start -ge 0 -and $end -gt $start) {
        return $text.Substring($start, $end - $start + 1).Trim()
    }

    return $text
}

function ConvertFrom-JsonCompat {
    param(
        [Parameter(Mandatory = $true)][string]$Json,
        [Parameter(Mandatory = $true)][string]$ErrorMessage
    )

    try {
        return $Json | ConvertFrom-Json
    } catch {
        $nativeParserError = $_.Exception.Message
        if ($null -ne $script:python) {
            $summaryScript = @'
import json
import sys

payload = json.loads(sys.stdin.read())
verification = payload.get("verification") or {}
summary = {
    "ok": bool(payload.get("ok")),
    "full_ready": bool(payload.get("full_ready")),
    "python": payload.get("python") or "",
    "optional_failed_groups": payload.get("optional_failed_groups") or [],
    "verification": {"notes": verification.get("notes") or []},
    "error": payload.get("error") or "",
}
print(json.dumps(summary))
'@
            try {
                $summaryJson = $Json | & $script:python.Exe @($script:python.Args + @("-c", $summaryScript)) 2>$null
                if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($summaryJson)) {
                    return $summaryJson | ConvertFrom-Json
                }
            } catch {
                # Fall through to the detailed native parser error below.
            }
        }

        $preview = $Json
        if ($preview.Length -gt 1200) {
            $preview = $preview.Substring(0, 1200) + "`n...[truncated]"
        }
        Write-Host "[ERROR] $ErrorMessage" -ForegroundColor Red
        Write-Host "[ERROR] PowerShell JSON parser error: $nativeParserError" -ForegroundColor Red
        if (-not [string]::IsNullOrWhiteSpace($preview)) {
            Write-Host "[ERROR] Bootstrap output preview:" -ForegroundColor Red
            Write-Host $preview
        }
        throw $ErrorMessage
    }
}

function Remove-PathIfExists {
    param([string]$Path)

    if (Test-Path $Path) {
        Remove-Item -Path $Path -Recurse -Force
    }
}

$python = Resolve-Python
if ($null -eq $python) {
    Write-Host "[ERROR] Python 3 is required but was not found in PATH." -ForegroundColor Red
    exit 1
}

try {
    $pythonVersionOutput = (& $python.Exe @($python.Args + @("--version")) 2>&1 | Select-Object -Last 1).ToString().Trim()
} catch {
    Write-Host "[ERROR] Failed to determine Python version." -ForegroundColor Red
    exit 1
}

if ($pythonVersionOutput -notmatch "Python\s+(\d+)\.(\d+)") {
    Write-Host "[ERROR] Failed to parse Python version from: $pythonVersionOutput" -ForegroundColor Red
    exit 1
}

$pythonMajor = [int]$Matches[1]
$pythonMinor = [int]$Matches[2]
$pythonVersion = "$pythonMajor.$pythonMinor"
if ($pythonMajor -lt 3 -or ($pythonMajor -eq 3 -and $pythonMinor -lt 10)) {
    Write-Host "[ERROR] Python 3.10+ is required but $pythonVersion was found." -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Python $pythonVersion detected" -ForegroundColor Green

$gitCmd = Get-Command -Name git -ErrorAction SilentlyContinue
if ($null -eq $gitCmd) {
    Write-Host "[ERROR] Git is required but not installed." -ForegroundColor Red
    exit 1
}

$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$skillsRoot = Join-Path $codexRoot "skills"
$agentDir = Join-Path $codexRoot "agents"
$skillDir = Join-Path $skillsRoot "seo"
$repoUrl = if ($env:CODEX_SEO_REPO) { $env:CODEX_SEO_REPO } else { "https://github.com/AgriciDaniel/codex-seo" }
$repoRef = if ($env:CODEX_SEO_REF) { $env:CODEX_SEO_REF } else { "v1.9.6-codex.5" }
$skipPlaywrightBrowser = Test-Truthy $env:CODEX_SEO_SKIP_PLAYWRIGHT_BROWSER
$playwrightWithDeps = Test-Truthy $env:CODEX_SEO_PLAYWRIGHT_WITH_DEPS
$suiteSkillDirs = @(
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

New-Item -ItemType Directory -Force -Path $skillsRoot | Out-Null
New-Item -ItemType Directory -Force -Path $agentDir | Out-Null

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
$deployed = $false
$installComplete = $false
try {
    $checkoutDir = Join-Path $tempDir "codex-seo"

    Write-Host "[INFO] Downloading Codex SEO ($repoRef)..." -ForegroundColor Yellow
    $cloneResult = Invoke-External -Exe "git" -Args @("clone", "--depth", "1", "--branch", $repoRef, $repoUrl, $checkoutDir)
    if ($cloneResult.ExitCode -ne 0) {
        throw "Unable to download ref $repoRef. Confirm the branch/tag exists and your Git credentials can access $repoUrl."
    }

    $commitResult = Invoke-External -Exe "git" -Args @("-C", $checkoutDir, "rev-parse", "HEAD") -Quiet
    if ($commitResult.ExitCode -ne 0 -or $commitResult.Output.Count -eq 0) {
        throw "Unable to resolve the installed Codex SEO commit."
    }
    $installedCommit = $commitResult.Output[0].Trim()

    Write-Host "[INFO] Installing transactionally with file-integrity tracking..." -ForegroundColor Yellow
    $installManager = Join-Path $checkoutDir "scripts\install_manager.py"
    $installJsonPath = Join-Path $tempDir "install-result.json"
    if (-not (Test-Path $installManager)) {
        throw "Transactional install manager is missing from the selected release."
    }
    $installArgs = @()
    $installArgs += $python.Args
    $installArgs += @(
        $installManager,
        "install",
        "--source",
        $checkoutDir,
        "--codex-root",
        $codexRoot,
        "--json-output",
        $installJsonPath
    )
    $installResult = Invoke-External -Exe $python.Exe -Args $installArgs -Quiet
    if ($installResult.ExitCode -ne 0 -or -not (Test-Path $installJsonPath)) {
        throw "Transactional deployment failed; the previous install was restored."
    }
    $deployed = $true

    $bootstrapScript = Join-Path $skillDir "scripts\bootstrap_environment.py"
    if (-not (Test-Path $bootstrapScript)) {
        throw "Bootstrap script was not installed to $bootstrapScript."
    }

    Write-Host "[INFO] Bootstrapping Python runtime..." -ForegroundColor Yellow
    $bootstrapJsonPath = Join-Path $tempDir "bootstrap-result.json"
    $bootstrapArgs = @()
    $bootstrapArgs += $python.Args
    $bootstrapArgs += @(
        $bootstrapScript,
        "--venv",
        (Join-Path $skillDir ".venv"),
        "--json",
        "--json-output",
        $bootstrapJsonPath
    )
    if ($skipPlaywrightBrowser) {
        $bootstrapArgs += "--skip-playwright-browser"
    }
    if ($playwrightWithDeps) {
        $bootstrapArgs += "--with-deps"
    }

    $bootstrapResult = Invoke-External -Exe $python.Exe -Args $bootstrapArgs -Quiet
    $bootstrapJson = ""
    if (Test-Path $bootstrapJsonPath) {
        $bootstrapJson = Get-Content -Path $bootstrapJsonPath -Raw
    }
    if ([string]::IsNullOrWhiteSpace($bootstrapJson)) {
        $bootstrapJson = Get-JsonObjectText -Output $bootstrapResult.Output
    }
    if ([string]::IsNullOrWhiteSpace($bootstrapJson)) {
        throw "Bootstrap script did not produce JSON output."
    }

    $bootstrapPayload = ConvertFrom-JsonCompat -Json $bootstrapJson -ErrorMessage "Bootstrap script produced invalid JSON output."

    if ($bootstrapResult.ExitCode -ne 0 -or -not $bootstrapPayload.ok) {
        $verificationNotes = @()
        if ($null -ne $bootstrapPayload.verification -and $null -ne $bootstrapPayload.verification.notes) {
            $verificationNotes = @($bootstrapPayload.verification.notes)
        }
        if ($verificationNotes.Count -gt 0) {
            $verificationNotes | ForEach-Object { Write-Host "[ERROR] $_" -ForegroundColor Red }
        }
        throw "Codex SEO runtime bootstrap failed."
    }
    $installComplete = $true

    $optionalFailedGroups = @()
    if ($null -ne $bootstrapPayload.optional_failed_groups) {
        $optionalFailedGroups = @($bootstrapPayload.optional_failed_groups)
    }

    if (-not $bootstrapPayload.full_ready -or $optionalFailedGroups.Count -gt 0) {
        Write-Host "[WARN] Core SEO workflows are ready, but one or more extended capabilities are limited. Run the verifier below for details." -ForegroundColor Yellow
    }
    if ($optionalFailedGroups.Count -gt 0) {
        Write-Host "[WARN] Optional bootstrap groups failed: $($optionalFailedGroups -join ', ')" -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "[OK] Codex SEO installed successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Commit: $installedCommit"
    Write-Host "Installed to: $skillDir"
    Write-Host "Agents installed to: $agentDir"
    Write-Host "Python runtime: $($bootstrapPayload.python)"
    Write-Host ""
    Write-Host "Next steps:"
    Write-Host "  1. Restart Codex CLI if it is already running"
    Write-Host "  2. Verify the runtime: $($bootstrapPayload.python) $skillDir\scripts\verify_environment.py"
    Write-Host "  3. Ask Codex to use the SEO skill for an audit or content task"
    Write-Host ""
} catch {
    if ($deployed -and -not $installComplete) {
        Write-Host "[WARN] Installation did not complete; restoring the previous managed state." -ForegroundColor Yellow
        $installedManager = Join-Path $skillDir "scripts\install_manager.py"
        if (Test-Path $installedManager) {
            $rollbackArgs = @()
            $rollbackArgs += $python.Args
            $rollbackArgs += @($installedManager, "rollback", "--codex-root", $codexRoot, "--json")
            $rollbackResult = Invoke-External -Exe $python.Exe -Args $rollbackArgs -Quiet
            if ($rollbackResult.ExitCode -ne 0) {
                $uninstallArgs = @()
                $uninstallArgs += $python.Args
                $uninstallArgs += @($installedManager, "uninstall", "--codex-root", $codexRoot, "--json")
                Invoke-External -Exe $python.Exe -Args $uninstallArgs -Quiet | Out-Null
            }
        }
    }
    throw
} finally {
    if (Test-Path $tempDir) {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
