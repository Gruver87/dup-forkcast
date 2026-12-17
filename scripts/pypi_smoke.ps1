# Clean-room smoke against a published (or pending) PyPI version.
# Usage: .\scripts\pypi_smoke.ps1 [-Version 0.4.5] [-Retries 12]
param(
    [string]$Version = "",
    [int]$Retries = 12,
    [int]$SleepSec = 15
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not $Version) {
    $toml = Get-Content pyproject.toml -Raw
    if ($toml -match 'version\s*=\s*"([^"]+)"') { $Version = $Matches[1] }
    else { throw "Cannot read version from pyproject.toml" }
}

$venv = Join-Path $env:TEMP "forkcast-pypi-smoke-$Version"
if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
python -m venv $venv
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) { $py = Join-Path $venv "bin/python" }

& $py -m pip install -U pip | Out-Null

$ok = $false
for ($i = 1; $i -le $Retries; $i++) {
    Write-Host "== try $i/$Retries: pip install dup-forkcast==$Version =="
    & $py -m pip install "dup-forkcast==$Version" 2>&1 | Out-Host
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    Start-Sleep -Seconds $SleepSec
}
if (-not $ok) { throw "pip install dup-forkcast==$Version failed after $Retries tries" }

& $py -m forkcast --version
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m forkcast verify --determinism --fixtures
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m forkcast mcp --selftest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "OK: PyPI smoke dup-forkcast==$Version"
Write-Host "Scores = resemblance — not audit PASS."
