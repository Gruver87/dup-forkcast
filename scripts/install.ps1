# Forkcast one-liner installer for Windows.
# Usage:
#   irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex
#   .\scripts\install.ps1 -WithNative
#   .\scripts\install.ps1 -FromRelease
param(
  [switch]$WithNative,
  [switch]$FromRelease,
  [string]$Version = "latest",
  [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$Repo = "Gruver87/dup-forkcast"

function Assert-Python {
  & $Python -c "import sys; assert sys.version_info >= (3,10), sys.version" 2>$null
  if ($LASTEXITCODE -ne 0) {
    throw "Need Python 3.10+ on PATH (got missing/old). Install from https://python.org and re-run."
  }
  & $Python -c "import sys; print(sys.version.split()[0])"
}

Write-Host "== Forkcast install (Windows) =="
$pyv = Assert-Python
Write-Host "python $pyv"

& $Python -m pip install --upgrade pip setuptools wheel -q

$installed = $false
if ($FromRelease) {
  Write-Host "Fetching GitHub release asset ($Version)…"
  $rel = if ($Version -eq "latest") {
    Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest"
  } else {
    Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/tags/$Version"
  }
  $asset = $rel.assets | Where-Object { $_.name -match '^dup_forkcast-.*-py3-none-any\.whl$' } | Select-Object -First 1
  if (-not $asset) {
    $asset = $rel.assets | Where-Object { $_.name -match '^dup_forkcast-.*\.whl$' } | Select-Object -First 1
  }
  if ($asset) {
    $tmp = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $tmp
    & $Python -m pip install --upgrade $tmp
    $installed = $true
    Write-Host "installed wheel $($asset.name)"
  } else {
    Write-Host "No wheel on release; falling back to git."
  }
}

if (-not $installed) {
  # Prefer PyPI name when published; else install from GitHub source.
  & $Python -m pip install --upgrade "dup-forkcast" 2>$null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "PyPI miss — installing from GitHub…"
    & $Python -m pip install --upgrade "git+https://github.com/$Repo.git"
  }
}

if ($WithNative) {
  Write-Host "Optional Rust accel…"
  & $Python -m pip install --upgrade "forkcast-native" 2>$null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "PyPI miss for forkcast-native — building from source (needs Rust)…"
    $tmpdir = Join-Path $env:TEMP ("forkcast-src-" + [guid]::NewGuid().ToString("n"))
    git clone --depth 1 "https://github.com/$Repo.git" $tmpdir
    Push-Location (Join-Path $tmpdir "native")
    try {
      & $Python -m pip install -U maturin -q
      maturin build --release
      $wheel = Get-ChildItem -Recurse -Filter "forkcast_native-*.whl" |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
      if ($wheel) { & $Python -m pip install --force-reinstall $wheel.FullName }
    } finally {
      Pop-Location
      Remove-Item -Recurse -Force $tmpdir -ErrorAction SilentlyContinue
    }
  }
}

& $Python -m forkcast --version
& $Python -m forkcast doctor --format text 2>$null | Select-Object -First 8
Write-Host ""
Write-Host "OK. Try:"
Write-Host "  forkcast init"
Write-Host "  forkcast serve"
Write-Host "  forkcast --repo owner/repo rank"
Write-Host "Resemblance scores ≠ audit PASS."
