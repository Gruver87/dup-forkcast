# Local verification gate for dup-forkcast 0.4.6
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "== pip install -e . =="
python -m pip install -e . -q

Write-Host "== unittest =="
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== mcp --selftest =="
python -m forkcast mcp --selftest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== doctor =="
python -m forkcast doctor
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== dogfood rank --strict =="
python -m forkcast rank --strict --format text
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== pack =="
python -m forkcast pack --out .forkcast/verify-bundle.zip
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== selftest =="
python -m forkcast selftest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== demo =="
python -m forkcast --root examples/demo rank --dry-run --format text
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "OK: forkcast verify.ps1 green — dashboard: forkcast serve"
