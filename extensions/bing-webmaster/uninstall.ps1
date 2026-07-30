$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Runner = Join-Path $ScriptDir "..\..\scripts\provider_extension.py"
$Python = Get-Command python -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command py -ErrorAction Stop }
& $Python.Source $Runner uninstall bing-webmaster @args
exit $LASTEXITCODE
