# Local verification for dup-forkcast
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "== pip install -e . =="
python -m pip install -e . -q

Write-Host "== unittest =="
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== dogfood rank --strict =="
python -m forkcast rank --strict --format text
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== selftest =="
python -m forkcast selftest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== demo =="
python -m forkcast --root examples/demo rank --dry-run --format text
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "OK: forkcast verify.ps1 green"
