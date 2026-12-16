# Build sdist + wheel into dist/ for GitHub Releases / local share.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
python -m pip install -U build -q
Remove-Item -Recurse -Force dist, build -ErrorAction SilentlyContinue
Get-ChildItem -Filter "*.egg-info" -Directory | Remove-Item -Recurse -Force
python -m build
Get-ChildItem dist | Format-Table Name, Length
Write-Host "Portable artifacts in dist/ — pip install dist\dup_forkcast-*.whl"
